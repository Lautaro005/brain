"""Acceso remoto: el server MCP de brain por URL, publicado con un túnel.

Así brain deja de ser solo local: agentes que corren en la nube (Manus, Claude.ai, ChatGPT…) o en otra
máquina se conectan con una URL. Dos procesos, los dos manejados por el dashboard (services.py):

- `server.py --http`: el mismo server MCP, por streamable HTTP, escuchando SOLO en 127.0.0.1:8770.
- el túnel, que publica ese puerto en internet. Cuatro servicios (`mode`):
  - "tailscale": Tailscale Funnel. URL fija https://<compu>.<tailnet>.ts.net, gratis, con la app de Tailscale.
  - "ngrok": ngrok con el dominio gratis de la cuenta (https://<algo>.ngrok-free.app), fijo.
  - "quick": túnel rápido de Cloudflare, sin cuenta: URL *.trycloudflare.com que cambia cada vez que se prende.
  - "named": túnel con nombre de la cuenta de Cloudflare del usuario (token del túnel + hostname propio), fijo.

Seguridad: la URL pública lleva un token secreto (`https://…/<token>/mcp`); sin él, todo da 404. También
se acepta `Authorization: Bearer <token>` en `/mcp`. El token se puede regenerar (la URL vieja deja de
andar en el acto, sin reiniciar nada) y hay un modo de solo lectura. Config en data/remote.json (600).
"""
import hashlib
import hmac
import json
import os
import platform
import re
import secrets
import shutil
import stat
import tarfile
import tempfile
from pathlib import Path

from . import locks

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CONFIG = DATA / "remote.json"
BIN = DATA / "bin"
PORT = int(os.environ.get("BRAIN_REMOTE_PORT", "8770"))
MCP_PATH = "/mcp"
DEFAULTS = {"token": "", "enabled": False, "read_only": False, "mode": "quick", "hostname": "", "tunnel_token": "",
            "keep_awake": True, "ngrok_token": "", "ngrok_domain": ""}
MODES = ("tailscale", "ngrok", "quick", "named")
STABLE = {"tailscale": True, "ngrok": True, "quick": False, "named": True}  # ¿la URL sobrevive a un reinicio?
CF_RELEASES = "https://github.com/cloudflare/cloudflared/releases"
CF_API = "https://api.github.com/repos/cloudflare/cloudflared/releases/latest"
QUICK_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
TS_URL = re.compile(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)*\.ts\.net\b")
TS_ACTION = re.compile(r"https://login\.tailscale\.com/[^\s\"'<>]+")
NGROK_URL = re.compile(r"\burl=(https://[^\s\"]+)")
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
# salidas de los túneles que no se arreglan reintentando: el watchdog no los reabre hasta que el usuario haga algo
FATAL = {
    "ngrok": ("ERR_NGROK_4018", "ERR_NGROK_105", "ERR_NGROK_107", "ERR_NGROK_108", "ERR_NGROK_120", "ERR_NGROK_313",
              "ERR_NGROK_320", "ERR_NGROK_15013", "authentication failed"),
    "tailscale": ("Access denied", "access denied", "NeedsLogin", "Logged out", "not logged in", "failed to connect to local Tailscale",
                  "is Tailscale running", "tailscaled not running"),
}


class RemoteError(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code, self.detail = code, detail


# ---------- config ----------

_CACHE: dict = {"key": None, "value": None}


def load() -> dict:
    """Se lee en cada pedido del server --http (token y solo lectura al día sin reiniciar): se cachea por
    mtime y tamaño del archivo, así no se parsea el JSON varias veces por cada mensaje MCP."""
    try:
        st = CONFIG.stat()
        key = (str(CONFIG), st.st_ino, st.st_mtime_ns, st.st_size)  # _save usa os.replace: cada escritura es otro inodo
    except OSError:
        key = None
    if key is not None and _CACHE["key"] == key:
        return dict(_CACHE["value"])
    try:
        data = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        data = {}
    cfg = {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}
    _CACHE.update(key=key, value=cfg)
    return dict(cfg)


def _save(cfg: dict) -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2))
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONFIG)
    return cfg


def _update(**changes) -> dict:
    with locks.locked(DATA / ".remote.lock"):
        cfg = load()
        cfg.update(changes)
        if not cfg["token"]:
            cfg["token"] = secrets.token_urlsafe(24)
        return _save(cfg)


def token() -> str:
    cfg = load()
    return cfg["token"] or _update()["token"]


def regenerate() -> str:
    return _update(token=secrets.token_urlsafe(24))["token"]


def set_enabled(on: bool) -> dict:
    return _update(enabled=bool(on))


def configure(body: dict) -> dict:
    """Ajustes del acceso remoto: read_only, keep_awake, mode (tailscale|ngrok|quick|named), hostname y tunnel_token
    (Cloudflare con nombre), ngrok_token y ngrok_domain. Un token vacío conserva el guardado."""
    changes = {}
    if "read_only" in body:
        changes["read_only"] = bool(body["read_only"])
    if "keep_awake" in body:
        changes["keep_awake"] = bool(body["keep_awake"])
    if "mode" in body:
        if body["mode"] not in MODES:
            raise RemoteError("bad_mode")
        changes["mode"] = body["mode"]
    for key, err in (("hostname", "bad_hostname"), ("ngrok_domain", "bad_ngrok_domain")):
        if key in body:
            host = re.sub(r"^https?://", "", str(body[key] or "").strip().lower()).strip("/")
            if host and not HOSTNAME.match(host):
                raise RemoteError(err, host)
            changes[key] = host
    if str(body.get("ngrok_token") or "").strip():
        # ngrok muestra "ngrok config add-authtoken <token>": aceptamos el comando entero
        t = str(body["ngrok_token"]).strip().split()[-1]
        if not re.fullmatch(r"[A-Za-z0-9_\-]{20,}", t):
            raise RemoteError("bad_ngrok_token")
        changes["ngrok_token"] = t
    if str(body.get("tunnel_token") or "").strip():
        t = str(body["tunnel_token"]).strip()
        # el comando que muestra Cloudflare es "cloudflared service install <token>": aceptamos el comando entero
        t = t.split()[-1]
        if not re.fullmatch(r"[A-Za-z0-9_\-=+/.]{20,}", t):
            raise RemoteError("bad_tunnel_token")
        changes["tunnel_token"] = t
    cfg = {**load(), **changes}
    if cfg["mode"] == "named" and not (cfg["hostname"] and cfg["tunnel_token"]):
        raise RemoteError("named_incomplete")
    return _update(**changes)


def public(base_url: str | None) -> dict:
    """Lo que ve el dashboard (local): ajustes sin el token del túnel, y la URL completa para copiar."""
    cfg = load()
    tok = cfg["token"] or token()
    return {
        "enabled": cfg["enabled"], "read_only": cfg["read_only"], "mode": cfg["mode"], "hostname": cfg["hostname"],
        "keep_awake": cfg["keep_awake"], "stable": STABLE.get(cfg["mode"], False),
        "has_tunnel_token": bool(cfg["tunnel_token"]), "port": PORT,
        "ngrok_domain": cfg["ngrok_domain"], "has_ngrok_token": bool(cfg["ngrok_token"]),
        "base_url": base_url, "url": f"{base_url.rstrip('/')}/{tok}{MCP_PATH}" if base_url else None,
        "token": tok, "local_url": f"http://127.0.0.1:{PORT}/{tok}{MCP_PATH}",
        "cloudflared": cloudflared_path(),
        "tools": {"tailscale": tailscale_path(), "ngrok": ngrok_path(), "cloudflared": cloudflared_path()},
        "tailscale_url": tailscale_url() if cfg["mode"] == "tailscale" else None,
    }


def tool_path(mode: str | None = None) -> str | None:
    """El ejecutable que abre el túnel del servicio elegido (o None si no está instalado)."""
    mode = mode or load()["mode"]
    return {"tailscale": tailscale_path, "ngrok": ngrok_path}.get(mode, cloudflared_path)()


def missing_code(mode: str | None = None) -> str:
    mode = mode or load()["mode"]
    return {"tailscale": "no_tailscale", "ngrok": "no_ngrok"}.get(mode, "no_cloudflared")


# ---------- server MCP por HTTP (lo corre server.py --http) ----------

def is_remote_process() -> bool:
    return os.environ.get("BRAIN_REMOTE") == "1"


def read_only() -> bool:
    return is_remote_process() and load()["read_only"]


def protect(app):
    """Envuelve la app ASGI del SDK: sin el token, 404. /<token>/mcp se reescribe a /mcp."""
    from starlette.responses import PlainTextResponse

    def target(path: str) -> str | None:
        """La ruta interna (/mcp) si el pedido trae el token en la ruta, si no None. Una barra final (`/mcp/`) se
        saca: Starlette la contestaría con un 307 hacia http://127.0.0.1:8770/mcp, o sea a una dirección local y
        sin el token, que un cliente remoto no puede seguir (pasa cuando el conector normaliza la URL)."""
        tok = load()["token"].encode()
        seg, _, rest = path.lstrip("/").partition("/")
        if tok and hmac.compare_digest(seg.encode(), tok):
            inner = ("/" + rest).rstrip("/") or "/"
            return inner if inner.startswith(MCP_PATH) else None
        return None

    async def wrapped(scope, receive, send):
        if scope["type"] == "lifespan":
            return await app(scope, receive, send)
        if scope["type"] != "http":
            return
        tok = load()["token"].encode()
        path = scope.get("path", "")
        new = target(path)
        if new is None:
            auth = dict(scope.get("headers") or []).get(b"authorization", b"")
            bare = path.rstrip("/") or "/"
            if bare.startswith(MCP_PATH) and tok and auth[:7].lower() == b"bearer " and hmac.compare_digest(auth[7:].strip(), tok):
                new = bare
        if new is None:
            await PlainTextResponse("not found", status_code=404)(scope, receive, send)
            return
        if scope.get("method") in ("GET", "DELETE"):
            # el GET abre un stream SSE de larga duración y el DELETE cierra una sesión: no hay ni lo uno ni lo otro
            # (los túneles rápidos de Cloudflare no soportan SSE). 405 es lo que la especificación MCP pide en ese caso.
            await PlainTextResponse("method not allowed", status_code=405, headers={"Allow": "POST"})(scope, receive, send)
            return
        return await app({**scope, "path": new, "raw_path": new.encode()}, receive, send)

    return wrapped


def selftest(url: str, timeout: float = 15) -> dict:
    """Prueba la URL pública como la prueba un conector de la nube: un `initialize` y un `tools/list` por POST, a
    través del túnel. Devuelve {ok, status, tools, ms, code, detail}; `code` dice dónde se corta (dns, connect,
    timeout, tunnel_down, bad_token, http, bad_body)."""
    import time

    import requests

    t0 = time.time()
    hdr = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "brain-selftest", "version": "1"}}}

    def post(body):
        return requests.post(url, json=body, headers=hdr, timeout=timeout, allow_redirects=False)

    def fail(code, detail="", status=None):
        return {"ok": False, "code": code, "detail": str(detail)[:200], "status": status, "ms": int((time.time() - t0) * 1000)}

    try:
        r = post(init)
        if r.status_code in (301, 302, 307, 308):
            return fail("redirect", r.headers.get("location", ""), r.status_code)
        if r.status_code == 404:
            return fail("bad_token", "", 404)
        if r.status_code in (502, 503, 530) or r.status_code >= 1000:
            return fail("tunnel_down", r.text[:120], r.status_code)
        if r.status_code != 200:
            return fail("http", r.text[:120], r.status_code)
        try:
            result = r.json()["result"]
        except (ValueError, KeyError, TypeError):
            return fail("bad_body", r.text[:120], 200)
        r2 = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = len(r2.json()["result"]["tools"]) if r2.status_code == 200 else 0
        return {"ok": r2.status_code == 200 and tools > 0, "status": 200, "tools": tools, "ms": int((time.time() - t0) * 1000),
                "server": (result.get("serverInfo") or {}).get("name", ""), "code": "" if tools else "http", "detail": ""}
    except requests.exceptions.SSLError as e:
        return fail("tls", e)
    except requests.exceptions.ConnectTimeout as e:
        return fail("timeout", e)
    except requests.exceptions.ReadTimeout as e:
        return fail("timeout", e)
    except requests.exceptions.ConnectionError as e:
        return fail("dns" if "Name or service" in str(e) or "getaddrinfo" in str(e) or "nodename" in str(e) else "connect", e)
    except requests.RequestException as e:
        return fail("connect", e)


def serve(mcp, port: int = PORT) -> None:
    import anyio
    import uvicorn
    from mcp.server.transport_security import TransportSecuritySettings

    token()  # que exista antes del primer pedido
    # el Host llega con el dominio público del túnel: la protección contra DNS rebinding del SDK lo
    # rechazaría. Acá la protección es el token (una página web no lo conoce) y escuchar solo en 127.0.0.1.
    # sin sesiones (`stateless_http`) y con respuestas JSON: cada pedido es independiente y no hay ningún stream SSE.
    # Los túneles rápidos de Cloudflare (*.trycloudflare.com) no soportan Server-Sent Events: con sesiones, el cliente
    # abre el GET de eventos justo después de `initialize` y se queda colgado (el conector de la nube decía «Couldn't
    # reach» aunque el POST andaba). Sin sesiones el GET da 405 enseguida, que los clientes MCP toleran.
    app = mcp.streamable_http_app(
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    # access_log apagado: las líneas de acceso llevarían el token de la URL a los logs
    config = uvicorn.Config(protect(app), host="127.0.0.1", port=port, log_level="warning", access_log=False)
    anyio.run(uvicorn.Server(config).serve)


# ---------- cloudflared ----------

def _asset() -> str:
    sysname, mach = platform.system(), platform.machine().lower()
    arm = mach in ("arm64", "aarch64")
    if sysname == "Darwin":
        return f"cloudflared-darwin-{'arm64' if arm else 'amd64'}.tgz"
    if sysname == "Windows":
        return "cloudflared-windows-amd64.exe"  # en Windows ARM corre emulado
    if sysname == "Linux":
        return f"cloudflared-linux-{'arm64' if arm else ('arm' if mach.startswith('arm') else 'amd64')}"
    raise RemoteError("unsupported_os", sysname)


def _local_bin() -> Path:
    return BIN / ("cloudflared.exe" if os.name == "nt" else "cloudflared")


def cloudflared_path() -> str | None:
    """El cloudflared del sistema (brew, winget, apt…) o el que bajó brain a data/bin/."""
    found = shutil.which("cloudflared")
    if found:
        return found
    p = _local_bin()
    return str(p) if p.exists() else None


def _expected_sha256(asset: str) -> str | None:
    """Cloudflare publica el SHA256 de cada archivo en la descripción del release."""
    import requests

    pat = re.compile(re.escape(asset) + r":\s*([0-9a-f]{64})")
    for url, get in ((CF_API, lambda r: r.json().get("body") or ""), (f"{CF_RELEASES}/latest", lambda r: r.text)):
        try:
            r = requests.get(url, timeout=15, headers={"Accept": "application/vnd.github+json"} if "api." in url else {})
            if r.status_code == 200:
                m = pat.search(get(r))
                if m:
                    return m.group(1)
        except (requests.RequestException, ValueError):
            continue
    return None


def install_cloudflared() -> dict:
    """Baja cloudflared del release oficial de GitHub a data/bin/ y verifica el SHA256 publicado."""
    import requests

    asset = _asset()
    expected = _expected_sha256(asset)
    if not expected:
        raise RemoteError("no_checksum", f"{CF_RELEASES}/latest")
    BIN.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    fd, name = tempfile.mkstemp(dir=BIN, prefix=".cloudflared-")
    tmp_path = Path(name)
    try:  # el archivo a medio bajar se borra siempre (falle la descarga, el checksum o lo que sea)
        with os.fdopen(fd, "wb") as tmp:
            try:
                with requests.get(f"{CF_RELEASES}/latest/download/{asset}", stream=True, timeout=60) as r:
                    if r.status_code != 200:
                        raise RemoteError("download", f"HTTP {r.status_code}")
                    for chunk in r.iter_content(1 << 20):
                        h.update(chunk)
                        tmp.write(chunk)
            except requests.RequestException as e:
                raise RemoteError("download", str(e)) from e
        dest = _local_bin()
        if asset.endswith(".tgz"):
            # macOS: Cloudflare publica, con el nombre del .tgz, el SHA256 del binario que trae adentro (no el
            # del .tgz). Se acepta cualquiera de los dos, y el binario se verifica antes de instalarlo.
            try:
                tf = tarfile.open(tmp_path)
            except tarfile.TarError as e:
                raise RemoteError("checksum", asset) from e
            with tf:
                member = next((m for m in tf.getmembers() if m.isfile() and Path(m.name).name == "cloudflared"), None)
                if member is None:
                    raise RemoteError("download", "el .tgz no trae cloudflared")
                inner = hashlib.sha256()
                part = dest.with_name(dest.name + ".part")
                try:
                    with tf.extractfile(member) as src, open(part, "wb") as out:
                        for chunk in iter(lambda: src.read(1 << 20), b""):
                            inner.update(chunk)
                            out.write(chunk)
                    if expected not in (h.hexdigest(), inner.hexdigest()):
                        raise RemoteError("checksum", asset)
                    os.replace(part, dest)
                finally:
                    part.unlink(missing_ok=True)
        else:
            if h.hexdigest() != expected:
                raise RemoteError("checksum", asset)
            os.replace(tmp_path, dest)
        if os.name != "nt":
            dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    finally:
        tmp_path.unlink(missing_ok=True)
    return {"path": str(dest), "sha256": expected}


def tunnel_command() -> tuple[list[str], dict]:
    """(comando, env) para el proceso del túnel. Los tokens van por env, nunca en la línea de comando."""
    cfg = load()
    mode = cfg["mode"]
    exe = tool_path(mode)
    if not exe:
        raise RemoteError(missing_code(mode))
    target = f"http://127.0.0.1:{PORT}"
    if mode == "tailscale":
        # en primer plano: el Funnel vive lo que vive el proceso (al apagar brain deja de estar en internet)
        return [exe, "funnel", target], {}
    if mode == "ngrok":
        cmd = [exe, "http", target, "--log", "stdout", "--log-format", "logfmt"]
        if cfg["ngrok_domain"]:
            cmd += ["--url", f"https://{cfg['ngrok_domain']}"]
        return cmd, ({"NGROK_AUTHTOKEN": cfg["ngrok_token"]} if cfg["ngrok_token"] else {})
    base = [exe, "tunnel", "--no-autoupdate"]
    if mode == "named":
        if not (cfg["tunnel_token"] and cfg["hostname"]):
            raise RemoteError("named_incomplete")
        return base + ["run"], {"TUNNEL_TOKEN": cfg["tunnel_token"]}
    return base + ["--url", target], {}


def url_in(line: str, mode: str | None = None) -> str | None:
    """La URL pública si esta línea de salida del túnel la trae."""
    mode = mode or load()["mode"]
    if mode == "tailscale":
        m = TS_URL.search(line)
        return m.group(0) if m else None
    if mode == "ngrok":
        m = NGROK_URL.search(line)
        return m.group(1).rstrip("/") if m and ("started tunnel" in line or "obj=tunnels" in line) else None
    if mode == "quick":
        m = QUICK_URL.search(line)
        return m.group(0) if m and "api.trycloudflare.com" not in m.group(0) else None
    return None


def tunnel_url(log_lines) -> str | None:
    """URL pública del túnel: la fija (named) o la que imprime el túnel (quick, tailscale, ngrok)."""
    cfg = load()
    if cfg["mode"] == "named":
        ready = any("Registered tunnel connection" in line for line in log_lines)
        return f"https://{cfg['hostname']}" if ready and cfg["hostname"] else None
    for line in reversed(list(log_lines)):
        url = url_in(line, cfg["mode"])
        if url:
            return url
    return None


def is_fatal(line: str, mode: str | None = None) -> bool:
    mode = mode or load()["mode"]
    return any(w in line for w in FATAL.get(mode, ()))


# ---------- Tailscale Funnel ----------
# brain no instala Tailscale: es una app del sistema con su servicio (tailscaled) y su login. Solo la detecta y
# corre `tailscale funnel` con la sesión que ya tiene el usuario.

def tailscale_path() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    for p in ("/Applications/Tailscale.app/Contents/MacOS/Tailscale",
              os.path.expandvars(r"%ProgramFiles%\Tailscale\tailscale.exe")):
        if os.path.isfile(p):
            return p
    return None


_TS_CACHE: dict = {"at": 0.0, "url": None}


def tailscale_url(max_age: float = 60) -> str | None:
    """La URL fija que va a tener el Funnel (https://<compu>.<tailnet>.ts.net), de `tailscale status --json`.
    Se puede mostrar antes de prenderlo; se cachea un minuto (el dashboard pregunta seguido)."""
    import subprocess
    import time

    if time.time() - _TS_CACHE["at"] < max_age:
        return _TS_CACHE["url"]
    url = None
    exe = tailscale_path()
    if exe:
        try:
            out = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=4)
            name = (json.loads(out.stdout or "{}").get("Self") or {}).get("DNSName") or ""
            name = name.rstrip(".").lower()
            if name.endswith(".ts.net"):
                url = f"https://{name}"
        except (OSError, ValueError, subprocess.SubprocessError):
            url = None
    _TS_CACHE.update(at=time.time(), url=url)
    return url


# ---------- una sola URL de Tailscale para la familia ----------
# brain, Spaces y AI WorkStudio publican en el puerto 443 de Funnel (la URL sin puerto: los puertos 8443 y 10000
# daban URLs que las IAs de la nube muchas veces no alcanzaban), y Tailscale da una sola por compu. La app que la
# toma escribe ~/.workstudio-family/funnel.json ({"owner": "<app>", "at": <ms>}); el watchdog de cada app mira ese
# archivo y, si otra la tomó después, apaga su acceso por URL y lo avisa en la tarjeta. Así tomarla en una app la
# suelta en la otra sin que las apps se hablen. Spaces y WorkStudio tienen el mismo código (remote.rs): mantener
# el archivo, los nombres y los puertos iguales.

ME = "brain"
FAMILY_CLAIM = Path.home() / ".workstudio-family" / "funnel.json"
TAKEOVER_WAIT = 20  # segundos que espera a que la otra app suelte la URL
# cuándo la tomó brain (0 = no la tiene), quién se la sacó (y apagó el acceso) y quién la tiene si brain no pudo tomarla
_FUNNEL: dict = {"at": 0, "displaced_by": None, "taken_by": None}


def app_of_port(port: int) -> str | None:
    """La app de la familia que escucha en ese puerto local (el de su server MCP por URL)."""
    if port == PORT:
        return ME
    if port == 47991:
        return "spaces"
    if port == 47890:
        return "openblocks"
    if port == 47790:
        return "lumina"
    if 8771 <= port <= 8801:
        return "workstudio"
    return "brain" if port == 8770 else None


def _walk(v, key: str):
    if isinstance(v, dict):
        for k, x in v.items():
            if k == key:
                yield x
            else:
                yield from _walk(x, key)


def funnel_holder(status: dict, claim: dict | None = None) -> str | None:
    """Quién publica en el puerto 443 de Funnel según `tailscale serve status --json` (en primer o segundo
    plano): None = libre; si no, la app (por el puerto al que apunta), el dueño del archivo o "other"."""
    ports = {int(p) for tcp in _walk(status, "TCP") if isinstance(tcp, dict) for p in tcp if str(p).isdigit()}
    if 443 not in ports:
        return None
    for web in _walk(status, "Web"):
        for host, conf in (web.items() if isinstance(web, dict) else ()):
            if not str(host).endswith(":443") or not isinstance(conf, dict):
                continue
            for h in (conf.get("Handlers") or {}).values():
                m = re.search(r":(\d+)(?:/|$)", str((h or {}).get("Proxy") or "").split("://")[-1])
                app = app_of_port(int(m.group(1))) if m else None
                if app:
                    return app
    return (claim or {}).get("owner") or "other"


def _serve_status() -> dict:
    """`tailscale serve status --json` ({} sin Tailscale o si falla)."""
    import subprocess

    exe = tailscale_path()
    if not exe:
        return {}
    try:
        out = subprocess.run([exe, "serve", "status", "--json"], capture_output=True, text=True, timeout=5)
        status = json.loads(out.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    return status if isinstance(status, dict) else {}


def tailscale_holder() -> str | None:
    return funnel_holder(_serve_status(), read_claim())


def read_claim() -> dict | None:
    try:
        c = json.loads(FAMILY_CLAIM.read_text(encoding="utf-8"))
        return c if isinstance(c, dict) else None
    except (OSError, ValueError):
        return None


def write_claim() -> int:
    """Marca la URL de Tailscale como de brain; devuelve el momento (ms)."""
    import time

    at = int(time.time() * 1000)
    try:
        FAMILY_CLAIM.parent.mkdir(parents=True, exist_ok=True)
        tmp = FAMILY_CLAIM.with_suffix(".brain-tmp")
        tmp.write_text(json.dumps({"owner": ME, "at": at}), encoding="utf-8")
        os.replace(tmp, FAMILY_CLAIM)
    except OSError:
        pass
    _FUNNEL.update(at=at, displaced_by=None, taken_by=None)
    return at


def release_claim() -> None:
    """Al apagar el acceso por URL: devuelve la marca (si es de brain) para que nadie crea que sigue tomada."""
    _FUNNEL.update(at=0, taken_by=None)
    if (read_claim() or {}).get("owner") == ME:
        try:
            FAMILY_CLAIM.unlink()
        except OSError:
            pass


def displaced_by(claim: dict | None, mine: int) -> str | None:
    """Otra app tomó la URL después que brain (mine = cuándo la tomó brain; 0 = no la tenía)."""
    owner = (claim or {}).get("owner") or ""
    at = (claim or {}).get("at") or 0
    return owner if mine and owner and owner != ME and isinstance(at, (int, float)) and at > mine else None


def take_funnel(wait: float = TAKEOVER_WAIT) -> None:
    """Toma la URL de la app que la tiene: escribe la marca y espera a que la suelte (su watchdog la ve)."""
    import time

    other = tailscale_holder()
    if not other or other == ME:
        return
    write_claim()
    until = time.time() + wait
    while time.time() < until:
        time.sleep(1)
        if tailscale_holder() in (None, ME):
            return
    raise RemoteError("funnel_kept", other)  # una versión vieja de esa app no conoce la marca: se apaga a mano


def funnel_state() -> dict:
    return {"displaced_by": _FUNNEL["displaced_by"], "funnel_taken": _FUNNEL["taken_by"]}


def mark_displaced(app: str) -> None:
    _FUNNEL.update(at=0, displaced_by=app, taken_by=None)


def mark_taken(app: str | None) -> None:
    _FUNNEL["taken_by"] = app


def holds_funnel() -> int:
    return _FUNNEL["at"]


# ---------- ngrok ----------
# ngrok no publica checksums de sus descargas, así que brain no lo baja (la misma regla que con cloudflared: sin
# checksum no se instala). Se usa el que instaló el usuario (brew, winget, snap…) o uno puesto en data/bin/.

def ngrok_path() -> str | None:
    found = shutil.which("ngrok")
    if found:
        return found
    p = BIN / ("ngrok.exe" if os.name == "nt" else "ngrok")
    return str(p) if p.exists() else None
