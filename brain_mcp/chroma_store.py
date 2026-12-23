"""Vector store con ChromaDB en modo server (HttpClient).

Un solo server de Chroma (./chroma_server.sh) compartido por todos los procesos de server.py
(Claude Code, Claude Desktop, …), así no compiten por el lock del SQLite de chroma_db/.
"""
import json
import logging
import os
import types

import chromadb
import chromadb.api.async_fastapi
import chromadb.api.base_http_client
import chromadb.api.fastapi
import httpx
from chromadb import Documents, EmbeddingFunction, Embeddings

from .embeddings import embed

log = logging.getLogger(__name__)

CHROMA_HOST = "127.0.0.1"
CHROMA_PORT = int(os.environ.get("BRAIN_CHROMA_PORT", "8055"))
COLLECTION = "sources"


def _json_default(o):
    """Los números y arrays de numpy de los embeddings."""
    if hasattr(o, "tolist"):
        return o.tolist()
    raise TypeError(f"Type is not JSON serializable: {type(o).__name__}")


def _dumps(obj, default=None, option=None) -> bytes:
    return json.dumps(obj, default=default or _json_default, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


# El cliente HTTP de chromadb arma y lee sus mensajes con orjson, que tiene fallas de memoria sin versión
# corregida (PYSEC-2026-4403/4404/4405/4406) y por ahí pasa texto de páginas web. Se le da el json de Python con
# los mismos nombres. El server (`chroma run`) es Rust y no usa orjson. Cuando orjson publique el arreglo:
# actualizar uv.lock y sacar este bloque.
_safe_json = types.SimpleNamespace(dumps=_dumps, loads=json.loads, JSONDecodeError=json.JSONDecodeError,
                                   OPT_SERIALIZE_NUMPY=0)
chromadb.api.fastapi.orjson = _safe_json
chromadb.api.async_fastapi.orjson = _safe_json
chromadb.api.base_http_client.json = _safe_json  # ahí se importa como `import orjson as json`


class ChromaUnavailable(RuntimeError):
    pass


class OllamaEmbeddingFunction(EmbeddingFunction[Documents]):
    """Embebe documentos con prefijo search_document. Las queries se embeben aparte."""

    def __init__(self) -> None:
        pass

    def __call__(self, input: Documents) -> Embeddings:
        return embed(list(input), task="document")

    @staticmethod
    def name() -> str:
        return "ollama-nomic-embed-text"

    def get_config(self) -> dict:
        return {}

    @staticmethod
    def build_from_config(config: dict) -> "OllamaEmbeddingFunction":
        return OllamaEmbeddingFunction()


_collections: dict = {}


def _unavailable(e: Exception) -> ChromaUnavailable:
    _collections.clear()  # reconectar en la próxima llamada, por si el server vuelve
    return ChromaUnavailable(
        f"El server de Chroma no está corriendo (./chroma_server.sh) en {CHROMA_HOST}:{CHROMA_PORT}."
    )


def _is_connection_error(e: Exception) -> bool:
    return isinstance(e, httpx.TransportError) or (
        isinstance(e, ValueError) and "Could not connect" in str(e)
    )


def get_collection(name: str = COLLECTION):
    """"sources" guarda lo scrapeado y lo capturado de conexiones; "chats" el historial del chat."""
    if name not in _collections:
        try:
            client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
            _collections[name] = client.get_or_create_collection(
                name,
                embedding_function=OllamaEmbeddingFunction(),
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as e:
            if _is_connection_error(e):
                raise _unavailable(e) from e
            raise
    return _collections[name]


def call(fn, name: str = COLLECTION):
    """Corre una operación contra Chroma traduciendo errores de conexión a ChromaUnavailable."""
    try:
        return fn(get_collection(name))
    except ChromaUnavailable:
        raise
    except Exception as e:
        if _is_connection_error(e):
            raise _unavailable(e) from e
        raise


def upsert(ids: list[str], documents: list[str], metadatas: list[dict]) -> None:
    # embeddings calculados acá (no dentro de la llamada HTTP) para que un Ollama caído
    # siga saliendo como OllamaUnavailable y no se confunda con Chroma
    embeddings = embed(documents, task="document")
    call(lambda c: c.upsert(ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas))


def delete(ids: list[str]) -> None:
    if ids:
        call(lambda c: c.delete(ids=ids))


def query(text: str, top_k: int = 5) -> list[dict]:
    count = call(lambda c: c.count())
    if count == 0:
        return []
    q_emb = embed([text], task="query")
    res = call(lambda c: c.query(query_embeddings=q_emb, n_results=min(top_k, count)))
    out = []
    for i, doc_id in enumerate(res["ids"][0]):
        out.append(
            {
                "id": doc_id,
                "text": res["documents"][0][i],
                "metadata": res["metadatas"][0][i],
                "distance": res["distances"][0][i],
            }
        )
    return out
