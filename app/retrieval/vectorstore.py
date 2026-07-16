"""FAISS vector store: build-or-load on first use, persisted to disk.

The index is built lazily (first retrieval) and cached, then persisted so later process
starts load from disk without re-embedding. Keeping this out of app startup means the
app boots — and hermetic tests run — with no API key.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document

from app.config import get_settings
from app.llm import get_embeddings
from app.retrieval.ingest import load_chunks

logger = logging.getLogger(__name__)


def _index_exists(index_dir: Path) -> bool:
    return (index_dir / "index.faiss").exists() and (index_dir / "index.pkl").exists()


def build_index(kb_dir: Path, index_dir: Path) -> FAISS:
    chunks = load_chunks(kb_dir)
    store = FAISS.from_documents(chunks, get_embeddings())
    index_dir.mkdir(parents=True, exist_ok=True)
    store.save_local(str(index_dir))
    logger.info("built FAISS index (%d chunks) -> %s", len(chunks), index_dir)
    return store


def load_index(index_dir: Path) -> FAISS:
    # allow_dangerous_deserialization: the index is produced and trusted by this app.
    return FAISS.load_local(
        str(index_dir), get_embeddings(), allow_dangerous_deserialization=True
    )


@lru_cache
def get_vectorstore() -> FAISS:
    settings = get_settings()
    index_dir = Path(settings.faiss_index_dir)
    if _index_exists(index_dir):
        logger.info("loading FAISS index from %s", index_dir)
        return load_index(index_dir)
    logger.info("no index at %s; building from %s", index_dir, settings.knowledge_base_dir)
    return build_index(Path(settings.knowledge_base_dir), index_dir)


def search(query: str, k: int = 4) -> list[tuple[Document, float]]:
    """Return the top-k (chunk, distance) pairs. Lower distance = closer."""
    return get_vectorstore().similarity_search_with_relevance_scores(query, k=k)


def is_warmed() -> bool:
    """Whether the vector store is already loaded in memory (does not trigger a build)."""
    return get_vectorstore.cache_info().currsize > 0
