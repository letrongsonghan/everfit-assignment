"""Knowledge-base ingestion and chunking (Feature 1).

Strategy: header-aware splitting with ``MarkdownHeaderTextSplitter`` so each chunk
carries its document + section in metadata (that metadata *is* the source attribution
returned by ``/ask``). A secondary character splitter caps any oversized section. We
iterate files explicitly so we can stamp the filename onto every chunk.
"""
from __future__ import annotations

import logging
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

logger = logging.getLogger(__name__)

HEADERS_TO_SPLIT_ON = [("#", "title"), ("##", "section"), ("###", "subsection")]
MAX_CHUNK_CHARS = 1000
CHUNK_OVERLAP = 100


def load_chunks(kb_dir: Path) -> list[Document]:
    """Load every ``*.md`` doc under ``kb_dir`` into header-aware, source-tagged chunks."""
    kb_dir = Path(kb_dir)
    files = sorted(kb_dir.glob("*.md"))
    if not files:
        raise FileNotFoundError(f"No markdown documents found in {kb_dir}")

    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=HEADERS_TO_SPLIT_ON, strip_headers=False
    )
    char_splitter = RecursiveCharacterTextSplitter(
        chunk_size=MAX_CHUNK_CHARS, chunk_overlap=CHUNK_OVERLAP
    )

    chunks: list[Document] = []
    for path in files:
        sections = header_splitter.split_text(path.read_text(encoding="utf-8"))
        for section in sections:
            section.metadata["source"] = path.name
        for chunk in char_splitter.split_documents(sections):
            chunk.metadata.setdefault("source", path.name)
            chunks.append(chunk)

    logger.info("ingested %d chunks from %d documents", len(chunks), len(files))
    return chunks
