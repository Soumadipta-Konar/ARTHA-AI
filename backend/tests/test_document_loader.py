"""Tests for multi-format document loading, chunking, and incremental ingestion."""

from pathlib import Path
from typing import List
import zlib

import numpy as np
from pypdf import PdfWriter
from sqlalchemy.orm import Session

from app.rag.document_loader import DocumentLoader
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore


class DeterministicTestEmbedder:
    """Fast deterministic 384-dim hashed-ngram embedder for unit tests."""

    model_name = "test-hashed-384"
    dimension = 384

    def _encode_one(self, text: str) -> List[float]:
        vec = np.zeros(self.dimension, dtype=np.float64)
        tokens = text.lower().split()
        for tok in tokens:
            idx = zlib.crc32(tok.encode("utf-8")) % self.dimension
            vec[idx] += 1.0
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return [float(x) for x in vec]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._encode_one(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._encode_one(text)


def test_load_markdown_txt_json_and_pdf(tmp_path: Path) -> None:
    """Verify DocumentLoader parses .md, .txt, .json, and .pdf with normalized metadata."""
    md_file = tmp_path / "policy.md"
    md_file.write_text(
        "---\ndoc_type: policy\nis_confidential: true\ntitle: Floor Rules\n---\n\n# Header\n\nKeep   margins   safe.",
        encoding="utf-8",
    )

    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("Plain   notes\r\n\r\n\r\nabout   escrow.", encoding="utf-8")

    json_file = tmp_path / "items.json"
    json_file.write_text(
        '[{"product_id": "SKU-1", "name": "Test Gear", "market_price": 500, "description": "Stealth unit"}]',
        encoding="utf-8",
    )

    pdf_file = tmp_path / "manual.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with pdf_file.open("wb") as f:
        writer.write(f)

    loader = DocumentLoader()
    docs = loader.load_directory(tmp_path)
    keys = {d.doc_key: d for d in docs}

    assert set(keys.keys()) == {"policy.md", "notes.txt", "items.json", "manual.pdf"}
    assert keys["policy.md"].doc_type == "policy"
    assert keys["policy.md"].metadata["is_confidential"] is True
    assert "Keep margins safe." in keys["policy.md"].content
    assert "Plain notes\n\nabout escrow." == keys["notes.txt"].content
    assert "Test Gear (SKU-1)" in keys["items.json"].content
    assert keys["manual.pdf"].doc_type == "pdf"


def test_text_splitter_preserves_metadata_and_deduplicates() -> None:
    """Verify heading-aware chunking preserves section & SKU metadata without duplicates."""
    loader = DocumentLoader()
    splitter = TextSplitter(chunk_size=180, chunk_overlap=30)

    kb_faq = Path(__file__).resolve().parents[1] / "data" / "knowledge_base" / "product_faq.md"
    doc = loader.load_file(kb_faq)
    chunks = splitter.split_document(doc)

    assert len(chunks) >= 6
    hashes = [c.chunk_hash for c in chunks]
    assert len(hashes) == len(set(hashes))
    assert any(c.metadata.get("product_id") == "CYB-NEURO-X9" for c in chunks)


def test_incremental_ingestion_skips_unchanged_and_updates_changed(
    db_session: Session, tmp_path: Path
) -> None:
    """Verify VectorStore skips unchanged documents and updates modified ones cleanly."""
    doc_path = tmp_path / "faq.md"
    doc_path.write_text("# Spec\nCYB-NEURO-X9 bandwidth is 4.8 Tbps.", encoding="utf-8")

    loader = DocumentLoader()
    splitter = TextSplitter(chunk_size=300, chunk_overlap=40)
    embedder = DeterministicTestEmbedder()
    store = VectorStore()

    summary1 = store.ingest_documents(
        db_session,
        documents=loader.load_directory(tmp_path),
        splitter=splitter,
        embedder=embedder,
    )
    assert summary1.docs_processed == 1
    assert summary1.chunks_added >= 1

    # Second run unchanged -> skipped
    summary2 = store.ingest_documents(
        db_session,
        documents=loader.load_directory(tmp_path),
        splitter=splitter,
        embedder=embedder,
    )
    assert summary2.docs_processed == 0
    assert summary2.docs_skipped == 1
    assert summary2.chunks_added == 0

    # Modify file -> re-processed without leaving stale chunks
    doc_path.write_text("# Spec\nCYB-NEURO-X9 latency is 0.4 ms.", encoding="utf-8")
    summary3 = store.ingest_documents(
        db_session,
        documents=loader.load_directory(tmp_path),
        splitter=splitter,
        embedder=embedder,
    )
    assert summary3.docs_processed == 1
    assert store.count_chunks(db_session) == summary3.chunks_added
