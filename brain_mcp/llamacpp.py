"""llama.cpp (`llama-server`) como proveedor de chat: API OpenAI-compatible local.

Es la misma app «llama.cpp» de la familia WorkStudio (puerto 9931) o cualquier `llama-server` (8080 por
defecto, también en modo router). Config en data/llamacpp.json (600): `url` (vacía = buscar sola en
127.0.0.1:9931 y :8080), `enabled` y una `api_key` opcional (`llama-server --api-key`), que nunca se
devuelve por la API. Solo se aceptan direcciones locales, como LM Studio.
"""
import json
import os
import re
import time
from urllib.parse import urlparse

import requests

from . import history, locks

DATA = history.DATA
CONFIG = DATA / "llamacpp.json"
DEFAULT_PORTS = (9931, 8080)  # la app llama.cpp de WorkStudio · llama-server suelto
DEFAULT_CTX = 8192

_CACHE: dict = {"key": None, "value": None}
_FOUND: dict = {"at": 0.0, "url": None}
_CTX: dict = {}
FOUND_TTL = 30.0


class LlamaCppError(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code, self.detail = code, detail


def load() -> dict:
    try:
        st = CONFIG.stat()
        key = (str(CONFIG), st.st_ino, st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key is not None and _CACHE["key"] == key:
        return dict(_CACHE["value"])
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    url = str(data.get("url") or "").strip().rstrip("/")
    if url.endswith("/v1"):
        url = url[:-3]
    cfg = {"url": url, "enabled": bool(data.get("enabled", True)), "api_key": str(data.get("api_key") or "")}
    _CACHE.update(key=key, value=cfg)
    return dict(cfg)


def _save(cfg: dict) -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    with locks.locked(DATA / ".llamacpp.lock"):
        tmp = CONFIG.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, CONFIG)
    _CACHE["key"] = None
    _FOUND.update(at=0.0, url=None)
    _CTX.clear()
    return cfg


def _valid_url(url: str) -> str:
    """'' = automático. Si no, http(s) a una dirección local, sin usuario ni contraseña."""
    u = (url or "").strip().rstrip("/")
    if u.endswith("/v1"):
        u = u[:-3]
    if not u:
        return ""
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.netloc or p.username or p.password:
        raise LlamaCppError("bad_url")
    if p.path not in ("", "/") or p.query or p.fragment:
        raise LlamaCppError("bad_url")
    host = (p.hostname or "").lower()
    if host not in ("127.0.0.1", "localhost", "::1") and not host.endswith(".local"):
        raise LlamaCppError("bad_url_host")
    return u


def save(body: dict) -> dict:
    cur = load()
    url = _valid_url(str(body.get("url") or ""))
    enabled = bool(body.get("enabled", True))
    key = cur["api_key"]
    if "api_key" in body:  # "" borra la clave; sin el campo se conserva
        key = str(body.get("api_key") or "").strip()
        if len(key) > 512 or any(c in key for c in "\r\n"):
            raise LlamaCppError("bad_key")
    return _save({"url": url, "enabled": enabled, "api_key": key})


def headers() -> dict:
    key = load()["api_key"]
    return {"Authorization": f"Bearer {key}"} if key else {}


def _alive(url: str, timeout: float = 1.0) -> bool:
    try:
        r = requests.get(f"{url}/health", timeout=timeout, headers=headers())
        # 503 = server arriba cargando un modelo; 200 = listo. En modo router /health da 200 sin modelo.
        return r.status_code in (200, 503)
    except requests.RequestException:
        return False


def base_url() -> str | None:
    """URL del server a usar, o None si está apagado o (en automático) no hay ninguno escuchando."""
    cfg = load()
    if not cfg["enabled"]:
        return None
    if cfg["url"]:
        return cfg["url"]
    now = time.monotonic()
    if now - _FOUND["at"] < FOUND_TTL:
        return _FOUND["url"]
    found = next((u for u in (f"http://127.0.0.1:{p}" for p in DEFAULT_PORTS) if _alive(u, 0.6)), None)
    _FOUND.update(at=now, url=found)
    return found


def public() -> dict:
    cfg = load()
    return {"url": cfg["url"], "enabled": cfg["enabled"], "has_key": bool(cfg["api_key"]),
            "auto": not cfg["url"], "default_ports": list(DEFAULT_PORTS)}


def status() -> dict:
    url = base_url()
    return {"healthy": bool(url) and _alive(url, 1.5), "active_url": url}


def healthy() -> bool:
    return status()["healthy"]


def ctx_max(model_id: str) -> int:
    """Contexto del modelo: `n_ctx` de /props (por modelo en modo router); si no, DEFAULT_CTX."""
    if model_id in _CTX:
        return _CTX[model_id]
    url = base_url()
    n = 0
    if url:
        for params in ({"model": model_id}, {}):
            try:
                r = requests.get(f"{url}/props", params=params, timeout=2, headers=headers())
                if r.status_code == 200:
                    d = r.json() or {}
                    n = int((d.get("default_generation_settings") or {}).get("n_ctx") or d.get("n_ctx") or 0)
                    if n:
                        break
            except (requests.RequestException, ValueError, TypeError):
                pass
    _CTX[model_id] = n if n > 0 else DEFAULT_CTX
    return _CTX[model_id]


def list_models() -> list[dict]:
    url = base_url()
    if not url:
        return []
    try:
        r = requests.get(f"{url}/v1/models", timeout=5, headers=headers())
        if r.status_code == 401:
            raise LlamaCppError("llamacpp_auth")
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as e:
        raise LlamaCppError("llamacpp_down", str(e)) from e
    except ValueError as e:
        raise LlamaCppError("llamacpp_down", "respuesta inválida") from e
    out = []
    for m in data.get("data") or data.get("models") or []:
        mid = str(m.get("id") or m.get("model") or m.get("name") or "").strip()
        if not mid or re.search(r"embed|rerank", mid, re.I):
            continue
        out.append({"id": mid, "ctx_max": ctx_max(mid)})
    return out
