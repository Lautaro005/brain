"""v0.03.5: llama.cpp como proveedor del chat (la app llama.cpp de WorkStudio o llama-server) y headers de
seguridad en todas las respuestas del dashboard."""
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class FakeLlama(BaseHTTPRequestHandler):
    """Un llama-server mínimo: /health, /props, /v1/models y /v1/chat/completions en streaming."""
    key = ""
    seen: list = []

    def log_message(self, *a):
        pass

    def _auth(self) -> bool:
        if self.key and self.headers.get("Authorization") != f"Bearer {self.key}":
            b = b'{"error":"invalid api key"}'
            self.send_response(401)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return False
        return True

    def _json(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/health":
            return self._json({"status": "ok"})
        if not self._auth():
            return
        if self.path.startswith("/props"):
            return self._json({"default_generation_settings": {"n_ctx": 4096}})
        if self.path == "/v1/models":
            return self._json({"data": [{"id": "gemma-3-4b"}, {"id": "nomic-embed"}]})
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        # Leer el cuerpo antes de contestar: si el server cierra con datos sin leer, macOS manda un RST
        # y el cliente ve «Connection reset by peer» en vez del 401 (test inestable en el CI de macOS).
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if not self._auth():
            return
        body = json.loads(raw)
        FakeLlama.seen.append(body)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for piece in ("Hola", " mundo"):
            self.wfile.write(f'data: {json.dumps({"choices": [{"delta": {"content": piece}}]})}\n\n'.encode())
        self.wfile.write(f'data: {json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]})}\n\n'.encode())
        self.wfile.write(b"data: [DONE]\n\n")


@pytest.fixture
def llama():
    FakeLlama.key, FakeLlama.seen = "", []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeLlama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()


def test_url_validation_and_key_never_returned():
    from brain_mcp import llamacpp

    for bad, code in (("ftp://127.0.0.1:1", "bad_url"), ("https://evil.example", "bad_url_host"),
                      ("http://user:pw@127.0.0.1:9931", "bad_url"), ("http://127.0.0.1:9931/x", "bad_url")):
        with pytest.raises(llamacpp.LlamaCppError) as e:
            llamacpp.save({"url": bad})
        assert e.value.code == code
    llamacpp.save({"url": "http://127.0.0.1:9931/v1", "api_key": "s3cret"})
    pub = llamacpp.public()
    assert pub["url"] == "http://127.0.0.1:9931" and pub["has_key"] and "s3cret" not in json.dumps(pub)
    llamacpp.save({"url": ""})  # sin api_key: se conserva
    assert llamacpp.load()["api_key"] == "s3cret" and llamacpp.public()["auto"]
    llamacpp.save({"api_key": ""})
    assert not llamacpp.public()["has_key"]
    assert oct(llamacpp.CONFIG.stat().st_mode)[-3:] == "600" or __import__("os").name == "nt"


def test_auto_detect_and_models(llama, monkeypatch):
    from brain_mcp import llamacpp, llm_providers

    monkeypatch.setattr(llamacpp, "DEFAULT_PORTS", (1, llama))  # el primero no responde
    assert llamacpp.base_url() == f"http://127.0.0.1:{llama}"
    assert llamacpp.healthy()
    assert llamacpp.list_models() == [{"id": "gemma-3-4b", "ctx_max": 4096}]  # sin embeddings
    monkeypatch.setattr(llm_providers, "ollama_healthy", lambda: False)
    names = [m["name"] for m in llm_providers.list_chat_models()]
    assert names == ["llamacpp:gemma-3-4b"]
    assert llm_providers.parse_ref("llamacpp:gemma-3-4b") == ("llamacpp", "gemma-3-4b")
    assert llm_providers.display_label("llamacpp", "gemma") == "llama.cpp · gemma"
    assert llm_providers.model_max("llamacpp", "gemma-3-4b") == 4096


def test_off_means_no_models(llama, monkeypatch):
    from brain_mcp import llamacpp

    monkeypatch.setattr(llamacpp, "DEFAULT_PORTS", (llama,))
    llamacpp.save({"enabled": False})
    assert llamacpp.base_url() is None and llamacpp.list_models() == []


def test_stream_chat_with_key(llama):
    from brain_mcp import chat, llamacpp, llm_providers

    FakeLlama.key = "k1"
    llamacpp.save({"url": f"http://127.0.0.1:{llama}"})
    with pytest.raises(llamacpp.LlamaCppError) as e:
        llamacpp.list_models()
    assert e.value.code == "llamacpp_auth"
    with pytest.raises(chat.ChatError) as e:
        list(llm_providers.stream_chat("llamacpp:gemma-3-4b", [{"role": "user", "content": "hola"}], None))
    assert e.value.code == "llamacpp_auth"
    llamacpp.save({"url": f"http://127.0.0.1:{llama}", "api_key": "k1"})
    out = list(llm_providers.stream_chat("llamacpp:gemma-3-4b", [{"role": "user", "content": "hola"}], None, 4096))
    text = "".join((c.get("message") or {}).get("content", "") for c in out)
    assert text == "Hola mundo" and out[-1]["done"]
    assert FakeLlama.seen[-1]["model"] == "gemma-3-4b"
    with pytest.raises(chat.ChatError) as e:
        chat.pull("llamacpp:gemma-3-4b")
    assert e.value.code == "llamacpp_no_pull"


def test_dashboard_api_and_security_headers(llama, monkeypatch):
    import dashboard
    from brain_mcp import llamacpp

    monkeypatch.setattr(llamacpp, "DEFAULT_PORTS", (llama,))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler)
    port = srv.server_address[1]
    dashboard.ALLOWED_HOSTS.update({f"127.0.0.1:{port}"})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    try:
        req = urllib.request.Request(base + "/api/llamacpp", data=json.dumps({"api_key": "zz"}).encode(),
                                     headers={"X-Brain": "1", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read())
        assert d["ok"] and d["has_key"] and d["healthy"] and "zz" not in json.dumps(d)
        for path in ("/", "/api/llamacpp", "/api/stats"):
            with urllib.request.urlopen(base + path, timeout=10) as r:
                h = r.headers
                assert h["X-Content-Type-Options"] == "nosniff"
                assert h["X-Frame-Options"] == "SAMEORIGIN"
                assert h["Referrer-Policy"] == "no-referrer"
                assert "frame-ancestors 'self'" in h["Content-Security-Policy"]
                assert "Python" not in (h["Server"] or "")
                assert h.get_all("X-Content-Type-Options") == ["nosniff"]
    finally:
        srv.shutdown()
