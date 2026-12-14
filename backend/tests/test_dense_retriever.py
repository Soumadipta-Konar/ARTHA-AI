"""Tests for dense semantic retrieval and metadata filtering."""

from pathlib import Path

from sqlalchemy.orm import Session

from app.rag.dense_retriever import DenseRetriever, RetrievalFilters
from app.rag.document_loader import DocumentLoader
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore
from tests.test_document_loader import DeterministicTestEmbedder


def test_dense_retriever_ranking_and_filters(db_session: Session) -> None:
    """Verify dense retriever ranks matching chunks highest and filters confidential docs."""
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    loader = DocumentLoader()
    splitter = TextSplitter(chunk_size=500, chunk_overlap=60)
    embedder = DeterministicTestEmbedder()
    store = VectorStore()

    store.ingest_documents(
        db_session,
        documents=loader.load_directory(kb_dir),
        splitter=splitter,
        embedder=embedder,
    )

    retriever = DenseRetriever(embedder=embedder)

    hits = retriever.retrieve(
        db_session,
        query="Kuroshio NeuroLink bandwidth latency Optical Synaptic Bus",
        top_k=3,
        filters=RetrievalFilters(include_confidential=False),
    )
    assert len(hits) == 3
    assert hits[0].dense_rank == 1
    assert all(not h.metadata.get("is_confidential", False) for h in hits)
    assert any("CYB-NEURO-X9" in h.content for h in hits)

    # Filtering by product_id restricts hits to that SKU
    sku_hits = retriever.retrieve(
        db_session,
        query="tamper protection hardware keys",
        top_k=5,
        filters=RetrievalFilters(product_id="QNT-VAULT-512"),
    )
    assert len(sku_hits) >= 1
    assert all("QNT-VAULT-512" in h.content for h in sku_hits)

    # Confidential policy docs only retrieved when explicitly allowed
    policy_hits = retriever.retrieve(
        db_session,
        query="min_acceptable_price floor margins concession",
        top_k=5,
        filters=RetrievalFilters(doc_type="policy", include_confidential=True),
    )
    assert len(policy_hits) >= 1
    assert all(h.metadata.get("doc_type") == "policy" for h in policy_hits)
