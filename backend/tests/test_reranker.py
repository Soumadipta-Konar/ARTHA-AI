"""Tests for Cross-Encoder reranking and graceful RRF fallback."""

from app.rag.dense_retriever import RetrievedChunk
from app.rag.reranker import CrossEncoderReranker


def _sample_chunks():
    return [
        RetrievedChunk(
            chunk_id="c1",
            document_id="d1",
            doc_key="faq.md",
            title="FAQ",
            content="General shipping and diagnostics notes.",
            rrf_score=0.032,
        ),
        RetrievedChunk(
            chunk_id="c2",
            document_id="d1",
            doc_key="faq.md",
            title="FAQ",
            content="Mirage Ghost-M2 covers 0.1 - 110 GHz with 58 dB attenuation.",
            rrf_score=0.025,
        ),
        RetrievedChunk(
            chunk_id="c3",
            document_id="d2",
            doc_key="market.md",
            title="Market",
            content="Spot prices drift upward during high demand.",
            rrf_score=0.020,
        ),
    ]


def test_reranker_reorders_by_cross_encoder_score() -> None:
    """Verify CrossEncoderReranker promotes highest-scored chunk and limits top_k."""
    chunks = _sample_chunks()
    reranker = CrossEncoderReranker(
        score_fn=lambda pairs: [0.10, 0.95, 0.25],
    )
    result = reranker.rerank(
        query="What is the attenuation of Ghost-M2?",
        chunks=chunks,
        top_k=2,
    )
    assert result.fallback_used is False
    assert len(result.chunks) == 2
    assert result.chunks[0].chunk_id == "c2"
    assert result.chunks[0].rerank_score == 0.95


def test_reranker_graceful_fallback_on_error_or_disabled() -> None:
    """Verify reranker falls back cleanly to RRF ordering when unavailable or failing."""
    chunks = _sample_chunks()

    def _broken_scorer(_pairs):
        raise RuntimeError("Cross-encoder weights missing")

    failing_reranker = CrossEncoderReranker(score_fn=_broken_scorer)
    fallback_res = failing_reranker.rerank(query="Ghost-M2", chunks=chunks, top_k=2)
    assert fallback_res.fallback_used is True
    assert fallback_res.error is not None
    assert [c.chunk_id for c in fallback_res.chunks] == ["c1", "c2"]

    disabled_reranker = CrossEncoderReranker(enabled=False)
    disabled_res = disabled_reranker.rerank(query="Ghost-M2", chunks=chunks, top_k=2)
    assert disabled_res.fallback_used is True
    assert [c.chunk_id for c in disabled_res.chunks] == ["c1", "c2"]
