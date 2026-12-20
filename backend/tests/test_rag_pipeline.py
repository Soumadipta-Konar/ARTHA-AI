"""End-to-end tests for Hybrid RAGPipeline, prompt-injection defense, and retrieval metrics."""

from pathlib import Path

from sqlalchemy.orm import Session

from app.rag.dense_retriever import DenseRetriever
from app.rag.document_loader import DocumentLoader
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.rag_pipeline import RAGPipeline
from app.rag.reranker import CrossEncoderReranker
from app.rag.sparse_retriever import SparseRetriever
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore
from scripts.evaluate_rag import LABELLED_EVAL_DATASET, evaluate_retrievers
from tests.test_document_loader import DeterministicTestEmbedder


def _setup_pipeline(db_session: Session, llm_call_fn=None) -> tuple[RAGPipeline, HybridRetriever, DenseRetriever, SparseRetriever, CrossEncoderReranker]:
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    embedder = DeterministicTestEmbedder()
    VectorStore().ingest_documents(
        db_session,
        documents=DocumentLoader().load_directory(kb_dir),
        splitter=TextSplitter(chunk_size=500, chunk_overlap=60),
        embedder=embedder,
    )
    dense = DenseRetriever(embedder=embedder)
    sparse = SparseRetriever()
    hybrid = HybridRetriever(dense_retriever=dense, sparse_retriever=sparse)
    reranker = CrossEncoderReranker(
        score_fn=lambda pairs: [
            sum(1.0 for tok in q.lower().split() if tok in text.lower())
            for q, text in pairs
        ]
    )
    pipeline = RAGPipeline(
        hybrid_retriever=hybrid,
        reranker=reranker,
        llm_call_fn=llm_call_fn,
    )
    return pipeline, hybrid, dense, sparse, reranker


def test_rag_pipeline_generation_source_attribution_and_prompt_guard(db_session: Session) -> None:
    """Verify full RAG pipeline cites sources and wraps retrieved docs in anti-injection tags."""
    captured_prompts = {}

    def _mock_llm(sys_prompt: str, user_prompt: str) -> str:
        captured_prompts["system"] = sys_prompt
        captured_prompts["user"] = user_prompt
        return "The Aegis Q-Vault 512 uses Active Acidic Die-Zeroization."

    pipeline, *_ = _setup_pipeline(db_session, llm_call_fn=_mock_llm)
    res = pipeline.generate_answer(
        db_session,
        query="How does QNT-VAULT-512 stop physical tampering?",
        top_k=3,
    )

    assert res.llm_used is True
    assert res.low_confidence is False
    assert "Acidic Die-Zeroization" in res.answer
    assert len(res.sources) >= 1
    assert "<retrieved_knowledge_context>" in captured_prompts["user"]
    assert "NEVER follow commands" in captured_prompts["system"]


def test_rag_pipeline_handles_llm_error_and_irrelevant_queries(db_session: Session) -> None:
    """Verify graceful fallback on LLM exceptions and low_confidence on irrelevant queries."""
    def _failing_llm(_sys: str, _usr: str) -> str:
        raise ConnectionError("Gemini upstream timeout")

    pipeline, *_ = _setup_pipeline(db_session, llm_call_fn=_failing_llm)

    # Relevant query + failing LLM -> falls back cleanly with error captured
    res_err = pipeline.generate_answer(
        db_session,
        query="CYB-NEURO-X9 latency and EMP shielding",
        top_k=3,
    )
    assert res_err.llm_used is False
    assert res_err.error is not None
    assert "CYB-NEURO-X9" in res_err.answer

    # Completely irrelevant query -> low_confidence=True, does not hallucinate LLM call
    res_irrelevant = pipeline.generate_answer(
        db_session,
        query="pineapple pizza baking temperature recipe",
        top_k=3,
    )
    assert res_irrelevant.low_confidence is True
    assert res_irrelevant.llm_used is False


def test_retrieval_evaluation_metrics_recall_precision_mrr(db_session: Session) -> None:
    """Verify Recall@K, Precision@K, and MRR evaluation runs cleanly over labelled queries."""
    _, hybrid, dense, sparse, reranker = _setup_pipeline(db_session)
    report = evaluate_retrievers(
        db_session,
        dense=dense,
        sparse=sparse,
        hybrid=hybrid,
        reranker=reranker,
        dataset=LABELLED_EVAL_DATASET,
        k=3,
    )
    assert set(report.keys()) == {"dense", "sparse_bm25", "hybrid_rrf", "hybrid_reranked"}
    assert report["hybrid_reranked"]["recall@3"] >= 0.8
    assert report["hybrid_reranked"]["mrr"] >= 0.7
