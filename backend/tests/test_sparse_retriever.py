"""Tests for sparse BM25 lexical retrieval and exact SKU/spec matching."""

from pathlib import Path

from sqlalchemy.orm import Session

from app.rag.dense_retriever import RetrievalFilters
from app.rag.document_loader import DocumentLoader
from app.rag.sparse_retriever import SparseRetriever
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore
from tests.test_document_loader import DeterministicTestEmbedder


def test_sparse_retriever_exact_sku_and_numeric_specs(db_session: Session) -> None:
    """Verify SparseRetriever locates exact SKUs and specs independently of embeddings."""
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    store = VectorStore()
    store.ingest_documents(
        db_session,
        documents=DocumentLoader().load_directory(kb_dir),
        splitter=TextSplitter(chunk_size=500, chunk_overlap=60),
        embedder=DeterministicTestEmbedder(),
    )

    sparse = SparseRetriever()

    hits = sparse.retrieve(
        db_session,
        query="CYB-NEURO-X9 4.8 Tbps 0.4 ms",
        top_k=3,
        filters=RetrievalFilters(include_confidential=False),
    )
    assert len(hits) >= 1
    assert hits[0].sparse_rank == 1
    assert hits[0].sparse_score is not None and hits[0].sparse_score > 0
    assert "CYB-NEURO-X9" in hits[0].content

    vault_hits = sparse.retrieve(
        db_session,
        query="QNT-VAULT-512 512-bit",
        top_k=3,
        filters=RetrievalFilters(doc_type="faq"),
    )
    assert len(vault_hits) >= 1
    assert all(h.metadata.get("doc_type") == "faq" for h in vault_hits)
    assert "QNT-VAULT-512" in vault_hits[0].content
