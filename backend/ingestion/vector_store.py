"""
Qdrant wrapper for upsert and similarity search.
Two collections: `contracts` and `regulations`.
"""
from __future__ import annotations

import uuid
from typing import Any

from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from config import get_settings
from ingestion.embedder import get_embeddings


_VECTOR_SIZE = 384   # all-MiniLM-L6-v2 output dimension; update if using a different model


def _get_client() -> QdrantClient:
    return QdrantClient(url=get_settings().qdrant_url)


def _ensure_collection(client: QdrantClient, name: str) -> None:
    existing = {c.name for c in client.get_collections().collections}
    if name not in existing:
        client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=_VECTOR_SIZE, distance=Distance.COSINE),
        )


def get_vector_store(collection: str) -> QdrantVectorStore:
    client = _get_client()
    _ensure_collection(client, collection)
    return QdrantVectorStore(
        client=client,
        collection_name=collection,
        embedding=get_embeddings(),
    )


def upsert_chunks(
    collection: str,
    texts: list[str],
    metadatas: list[dict[str, Any]],
) -> None:
    """Embed and upsert a list of text chunks into Qdrant."""
    store = get_vector_store(collection)
    ids = [str(uuid.uuid4()) for _ in texts]
    store.add_texts(texts=texts, metadatas=metadatas, ids=ids)


def similarity_search(
    collection: str,
    query: str,
    k: int = 5,
    filter_: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return top-k similar chunks as dicts {text, metadata, score}."""
    store = get_vector_store(collection)
    kwargs: dict[str, Any] = {"k": k}
    if filter_:
        kwargs["filter"] = filter_

    results = store.similarity_search_with_score(query, **kwargs)
    return [
        {"text": doc.page_content, "metadata": doc.metadata, "score": score}
        for doc, score in results
    ]
