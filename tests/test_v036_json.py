"""brain no usa orjson para hablar con Chroma (PYSEC-2026-4403/4404/4405/4406, sin versión corregida)."""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import orjson
import pytest

from brain_mcp import chroma_store

TEXTS = ["Ñandú, emoji 🧠 y \"comillas\"\n\tcon \\ barras", "\u2028 control \x00\x1f fin", "[[[]]]" * 500]


def fake_embed(texts, task="document"):
    return [[float(len(t) % 7 + 1), float(i + 1), 0.5] for i, t in enumerate(texts)]


def test_same_json_as_orjson():
    data = {"ids": ["a"], "documents": TEXTS, "n": None, "ok": True,
            "embeddings": [np.array([0.1, 0.25], dtype=np.float32), [np.float32(0.5), np.int64(3)]]}
    ours = json.loads(chroma_store._dumps(data))
    theirs = json.loads(orjson.dumps(data, option=orjson.OPT_SERIALIZE_NUMPY))
    assert ours["embeddings"][0] == pytest.approx(theirs["embeddings"][0])
    ours["embeddings"], theirs["embeddings"] = ours["embeddings"][1], theirs["embeddings"][1]
    assert ours == theirs
    with pytest.raises(TypeError):
        chroma_store._dumps({"x": object()})


def test_no_client_module_keeps_orjson():
    """Si una versión nueva de chromadb lo importa en otro módulo del cliente, esto avisa."""
    api = [m for n, m in sys.modules.items() if n.startswith("chromadb") and not n.startswith("chromadb.server")]
    left = [f"{m.__name__}.{k}" for m in api for k, v in list(vars(m).items())
            if v is orjson or v is orjson.loads or v is orjson.dumps]
    assert left == []


@pytest.fixture
def chroma(tmp_path, monkeypatch):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    exe = Path(sys.executable).with_name("chroma.exe" if sys.platform == "win32" else "chroma")
    proc = subprocess.Popen([str(exe), "run", "--path", str(tmp_path / "db"), "--host", "127.0.0.1",
                             "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    monkeypatch.setattr(chroma_store, "CHROMA_PORT", port)
    monkeypatch.setattr(chroma_store, "_collections", {})
    monkeypatch.setattr(chroma_store, "embed", fake_embed)
    try:
        for _ in range(120):
            try:
                socket.create_connection(("127.0.0.1", port), 0.5).close()
                break
            except OSError:
                time.sleep(0.25)
        yield
    finally:
        proc.terminate()
        proc.wait(10)


def test_real_chroma_without_orjson(chroma, monkeypatch):
    """Guardar, buscar, leer y borrar contra un Chroma de verdad, con orjson prohibido."""
    def forbidden(*a, **k):
        raise AssertionError("se usó orjson")

    monkeypatch.setattr(orjson, "dumps", forbidden)
    monkeypatch.setattr(orjson, "loads", forbidden)
    ids = [f"d{i}" for i in range(len(TEXTS))]
    chroma_store.upsert(ids, TEXTS, [{"path": "ñ.md", "n": i, "f": 0.5, "ok": True} for i in range(len(TEXTS))])
    hits = chroma_store.query("algo", top_k=5)
    assert {h["id"]: h["text"] for h in hits} == dict(zip(ids, TEXTS))
    assert hits[0]["metadata"]["path"] == "ñ.md"
    got = chroma_store.call(lambda c: c.get(where={"n": 1}, include=["documents", "metadatas"]), "sources")
    assert got["documents"] == [TEXTS[1]]
    chroma_store.delete(["d0"])
    assert chroma_store.call(lambda c: c.count()) == 2
    # un error del server también se lee sin orjson
    with pytest.raises(Exception) as e:
        chroma_store.call(lambda c: c.upsert(ids=["x"], embeddings=[[1.0]], documents=["y"]))
    assert "dimension" in str(e.value).lower()


def test_chat_history_without_orjson(chroma, monkeypatch):
    """El historial del chat: guardar, listar, leer, renombrar, recordar y borrar."""
    from brain_mcp import chat

    def forbidden(*a, **k):
        raise AssertionError("se usó orjson")

    monkeypatch.setattr(orjson, "dumps", forbidden)
    monkeypatch.setattr(orjson, "loads", forbidden)
    monkeypatch.setattr(chat, "embed", fake_embed)
    messages = [{"role": "user", "content": TEXTS[0], "tools": [{"name": "búsqueda", "ok": True}]},
                {"role": "assistant", "content": TEXTS[2]}]
    chat._save("c1", "Título ñ", "m", chat._now(), messages, 0)
    assert [c["title"] for c in chat.list_chats()] == ["Título ñ"]
    got = chat.get_chat("c1")["messages"]
    assert [m["content"] for m in got] == [TEXTS[0], TEXTS[2]]
    assert got[0]["tools"] == [{"name": "búsqueda", "ok": True}]
    assert chat.rename_chat("c1", "Otro 🧠") == "Otro 🧠"
    assert chat._related_past("algo", "c2")
    chat.delete_chat("c1")
    assert chat.list_chats() == []
