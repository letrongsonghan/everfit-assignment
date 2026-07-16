"""Hermetic tests for KB ingestion/chunking (no network or API key)."""
from pathlib import Path

from app.retrieval.ingest import load_chunks

KB_DIR = Path("knowledge-base")


def test_chunks_carry_source_and_content():
    chunks = load_chunks(KB_DIR)
    assert len(chunks) >= 20  # ~20 docs, several sections each
    for chunk in chunks:
        assert chunk.metadata.get("source", "").endswith(".md")
        assert chunk.page_content.strip()


def test_chunks_carry_section_metadata_for_attribution():
    chunks = load_chunks(KB_DIR)
    # Header-aware splitting must preserve section headers for source attribution.
    assert any(c.metadata.get("section") for c in chunks)


def test_every_source_document_is_represented():
    chunks = load_chunks(KB_DIR)
    sources = {c.metadata["source"] for c in chunks}
    expected = {p.name for p in KB_DIR.glob("*.md")}
    assert sources == expected
