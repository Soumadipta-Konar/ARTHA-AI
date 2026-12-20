"""Tests for Reciprocal Rank Fusion (RRF) and HybridRetriever."""

from pathlib import Path

from sqlalchemy.orm import Session

from app.rag.dense_retriever import DenseRetriever, RetrievalFilters, RetrievedChunk
from app.rag.document_loader import DocumentLoader
from app.rag.fusion import reciprocal_rank_fusion
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.sparse_retriever import SparseRetriever
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore
from tests.test_document_loader import DeterministicTestEmbedder


def test_rrf_formula_and_deduplication() -> None:
    """Verify exact RRF formula 1/(k + rank) and deduplication across lists."""
    c1 = RetrievedChunk(
        chunk_id="c1", document_id="d1", doc_key="a.md", title="A", content="Alpha", dense_rank=1, dense_score=0.9
    )
    c2 = RetrievedChunk(
        chunk_id="c2", document_id="d1", doc_key="a.md", title="A", content="Beta", dense_rank=2, dense_score=0.8
    )
    c1_sparse = RetrievedChunk(
        chunk_id="c1", document_id="d1", doc_key="a.md", title="A", content="Alpha", sparse_rank=2, sparse_score=4.2
    )
    c3_sparse = RetrievedChunk(
        chunk_id="c3", document_id="d2", doc_key="b.md", title="B", content="Gamma", sparse_rank=1, sparse_score=5.1
    )

    fused = reciprocal_rank_fusion(
        dense_results=[c1, c2],
        sparse_results=[c3_sparse, c1_sparse],
        k=60,
    )
    assert len(fused) == 3
    assert fused[0].chunk_id == "c1"
    expected_c1 = round(1.0 / 61.0 + 1.0 / 62.0, 8)
    assert fused[0].rrf_score == expected_c1
    assert fused[0].dense_rank == 1
    assert fused[0].sparse_rank == 2


def test_hybrid_retriever_combines_dense_and_sparse(db_session: Session) -> None:
    """Verify HybridRetriever produces deduplicated RRF-scored chunks from both retrievers."""
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    embedder = DeterministicTestEmbedder()
    VectorStore().ingest_documents(
        db_session,
        documents=DocumentLoader().load_directory(kb_dir),
        splitter=TextSplitter(chunk_size=500, chunk_overlap=60),
        embedder=embedder,
    )

    hybrid = HybridRetriever(
        dense_retriever=DenseRetriever(embedder=embedder),
        sparse_retriever=SparseRetriever(),
        rrf_k=60,
    )
    hits = hybrid.retrieve(
        db_session,
        query="Spectre Phantom-V4 64 qubits 128 GB",
        top_k=4,
        filters=RetrievalFilters(include_confidential=False),
    )
    assert len(hits) == 4
    assert all(h.rrf_score is not None and h.rrf_score > 0 for h in hits)
    assert len({h.chunk_id for h in hits}) == len(hits)
    assert any("DECK-PHANTOM-V4" in h.content for h in hits)
