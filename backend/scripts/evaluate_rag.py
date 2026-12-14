"""Evaluate Dense, Sparse, and Hybrid RAG retrieval quality using Recall@K, Precision@K, and MRR."""

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Sequence

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from app.database.db import SessionLocal, init_db
from app.rag.dense_retriever import DenseRetriever, RetrievalFilters, RetrievedChunk
from app.rag.embeddings import EmbeddingService
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.reranker import CrossEncoderReranker
from app.rag.sparse_retriever import SparseRetriever


@dataclass(frozen=True)
class EvalQuery:
    """Labelled query with expected keyword/identifier that must appear in a relevant chunk."""

    query: str
    expected_substring: str
    include_confidential: bool = False


LABELLED_EVAL_DATASET: List[EvalQuery] = [
    EvalQuery("What is the latency and bandwidth of CYB-NEURO-X9?", "4.8 Tbps"),
    EvalQuery("How many qubits does Spectre Phantom-V4 have?", "64"),
    EvalQuery("What is the optical zoom and power draw of Kitsune-77?", "85 mW"),
    EvalQuery("What frequency range and attenuation does Ghost-M2 cover?", "58 dB"),
    EvalQuery("How does Aegis Q-Vault 512 protect against physical tampering?", "Acidic Die-Zeroization"),
    EvalQuery("What is the reflex boost and warranty on Valkyrie Adren-S3?", "24-month"),
    EvalQuery("How long is the lead time for replacement 64-qubit cores?", "6 weeks"),
    EvalQuery("Why are QNT-VAULT-512 modules scarce in competition?", "zero verified competition"),
    EvalQuery("What happens when buyer opens below 65% of floor?", "lowball", include_confidential=True),
    EvalQuery("Are discounts below min_acceptable_price ever allowed?", "min_acceptable_price", include_confidential=True),
]


def compute_retrieval_metrics(
    ranked_lists: Sequence[Sequence[RetrievedChunk]],
    expected_substrings: Sequence[str],
    *,
    k: int = 3,
) -> Dict[str, float]:
    """Compute Recall@K, Precision@K, and Mean Reciprocal Rank (MRR)."""
    if not ranked_lists or len(ranked_lists) != len(expected_substrings):
        raise ValueError("ranked_lists and expected_substrings must have equal non-zero length.")

    recalls: List[float] = []
    precisions: List[float] = []
    reciprocal_ranks: List[float] = []

    for hits, target in zip(ranked_lists, expected_substrings):
        needle = target.lower()
        top_hits = list(hits)[:k]
        relevant_flags = [1 if needle in c.content.lower() else 0 for c in top_hits]

        recalls.append(1.0 if any(relevant_flags) else 0.0)
        precisions.append(sum(relevant_flags) / max(k, 1))

        rr = 0.0
        for rank_idx, flag in enumerate(relevant_flags, start=1):
            if flag == 1:
                rr = 1.0 / rank_idx
                break
        reciprocal_ranks.append(rr)

    n = len(ranked_lists)
    return {
        f"recall@{k}": round(sum(recalls) / n, 4),
        f"precision@{k}": round(sum(precisions) / n, 4),
        "mrr": round(sum(reciprocal_ranks) / n, 4),
    }


def evaluate_retrievers(
    db: Session,
    *,
    dense: DenseRetriever,
    sparse: SparseRetriever,
    hybrid: HybridRetriever,
    reranker: CrossEncoderReranker,
    dataset: Sequence[EvalQuery] = LABELLED_EVAL_DATASET,
    k: int = 3,
) -> Dict[str, Dict[str, float]]:
    """Benchmark Dense, Sparse, Hybrid RRF, and Hybrid+Rerank on the same dataset."""
    expected = [item.expected_substring for item in dataset]

    def _run(fn: Callable[[EvalQuery], List[RetrievedChunk]]) -> Dict[str, float]:
        lists = [fn(item) for item in dataset]
        return compute_retrieval_metrics(lists, expected, k=k)

    dense_metrics = _run(
        lambda q: dense.retrieve(
            db,
            query=q.query,
            top_k=k,
            filters=RetrievalFilters(include_confidential=q.include_confidential),
        )
    )
    sparse_metrics = _run(
        lambda q: sparse.retrieve(
            db,
            query=q.query,
            top_k=k,
            filters=RetrievalFilters(include_confidential=q.include_confidential),
        )
    )
    hybrid_metrics = _run(
        lambda q: hybrid.retrieve(
            db,
            query=q.query,
            top_k=k,
            filters=RetrievalFilters(include_confidential=q.include_confidential),
        )
    )
    reranked_metrics = _run(
        lambda q: reranker.rerank(
            query=q.query,
            chunks=hybrid.retrieve(
                db,
                query=q.query,
                top_k=10,
                filters=RetrievalFilters(include_confidential=q.include_confidential),
            ),
            top_k=k,
        ).chunks
    )

    return {
        "dense": dense_metrics,
        "sparse_bm25": sparse_metrics,
        "hybrid_rrf": hybrid_metrics,
        "hybrid_reranked": reranked_metrics,
    }


def main() -> None:
    init_db()
    embedder = EmbeddingService()
    dense = DenseRetriever(embedder=embedder)
    sparse = SparseRetriever()
    hybrid = HybridRetriever(dense_retriever=dense, sparse_retriever=sparse)
    reranker = CrossEncoderReranker()

    db = SessionLocal()
    try:
        report = evaluate_retrievers(
            db,
            dense=dense,
            sparse=sparse,
            hybrid=hybrid,
            reranker=reranker,
            k=3,
        )
        for name, metrics in report.items():
            print(f"{name:18s} -> {metrics}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
