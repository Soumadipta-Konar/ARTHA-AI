"""Evaluate Dense, Sparse, Hybrid+Rerank, and Hybrid GraphRAG retrieval quality and latency."""

from dataclasses import dataclass
import json
from pathlib import Path
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import BACKEND_DIR as CFG_BACKEND_DIR
from app.database.db import SessionLocal, init_db
from app.graph.client import Neo4jGraphClient
from app.graph.ingestion import GraphIngestionPipeline
from app.rag.dense_retriever import DenseRetriever, RetrievalFilters, RetrievedChunk
from app.rag.embeddings import EmbeddingService
from app.rag.graph_rag import HybridGraphRAGRetriever, link_query_entities
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.rag_pipeline import RAGPipeline
from app.rag.reranker import CrossEncoderReranker
from app.rag.sparse_retriever import SparseRetriever


@dataclass(frozen=True)
class EvalQuery:
    """Labelled query with expected keyword/identifier that must appear in a relevant chunk."""

    query: str
    expected_substring: str
    include_confidential: bool = False
    is_multi_hop: bool = False
    target_sku: Optional[str] = None
    allowed_skus: tuple[str, ...] = ()
    expect_abstain: bool = False


LABELLED_EVAL_DATASET: List[EvalQuery] = [
    EvalQuery("What is the latency and bandwidth of CYB-NEURO-X9?", "4.8 Tbps", target_sku="CYB-NEURO-X9"),
    EvalQuery("How many qubits does Spectre Phantom-V4 have?", "64", target_sku="DECK-PHANTOM-V4"),
    EvalQuery("What is the optical zoom and power draw of Kitsune-77?", "85 mW", target_sku="OPT-KITSUNE-77"),
    EvalQuery("What frequency range and attenuation does Ghost-M2 cover?", "58 dB", target_sku="STL-GHOST-M2"),
    EvalQuery("How does Aegis Q-Vault 512 protect against physical tampering?", "Acidic Die-Zeroization", target_sku="QNT-VAULT-512"),
    EvalQuery("What is the reflex boost and warranty on Valkyrie Adren-S3?", "24-month", target_sku="BIO-ADREN-S3"),
    EvalQuery("How long is the lead time for replacement 64-qubit cores?", "6 weeks", is_multi_hop=True, target_sku="DECK-PHANTOM-V4"),
    EvalQuery("Why are QNT-VAULT-512 modules scarce in competition?", "zero verified competition", target_sku="QNT-VAULT-512"),
    EvalQuery("What happens when buyer opens below 65% of floor?", "lowball", include_confidential=True),
    EvalQuery("Are discounts below min_acceptable_price ever allowed?", "min_acceptable_price", include_confidential=True),
]

EXTENDED_GRAPHRAG_EVAL_DATASET: List[EvalQuery] = [
    *LABELLED_EVAL_DATASET[:8],
    EvalQuery(
        query="Which cyberdeck pairs directly with CYB-NEURO-X9 and what is the lead time for its replacement 64-qubit cores?",
        expected_substring="6 weeks",
        is_multi_hop=True,
        target_sku="CYB-NEURO-X9",
        allowed_skus=("CYB-NEURO-X9", "DECK-PHANTOM-V4"),
    ),
    EvalQuery(
        query="What hardware warranty covers CYB-NEURO-X9 including cold-swap replacement and exclusions?",
        expected_substring="14-day cold-swap",
        is_multi_hop=True,
        target_sku="CYB-NEURO-X9",
        allowed_skus=("CYB-NEURO-X9", "BIO-ADREN-S3"),
    ),
    EvalQuery(
        query="Which stealth transponder faces 10% to 15% rival broker discounts?",
        expected_substring="STL-GHOST-M2",
        is_multi_hop=True,
        target_sku="STL-GHOST-M2",
    ),
    EvalQuery(
        query="Compare CYB-NEURO-X9 synaptic jitter improvement against civilian bridges.",
        expected_substring="62%",
        is_multi_hop=False,
        target_sku="CYB-NEURO-X9",
    ),
    EvalQuery(
        query="Does CYB-NEURO-X9 include Bluetooth 5.3 underwater scuba certification?",
        expected_substring="",
        expect_abstain=True,
        target_sku="CYB-NEURO-X9",
    ),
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

    return {
        "dense": _run(
            lambda q: dense.retrieve(
                db, query=q.query, top_k=k, filters=RetrievalFilters(include_confidential=q.include_confidential)
            )
        ),
        "sparse_bm25": _run(
            lambda q: sparse.retrieve(
                db, query=q.query, top_k=k, filters=RetrievalFilters(include_confidential=q.include_confidential)
            )
        ),
        "hybrid_rrf": _run(
            lambda q: hybrid.retrieve(
                db, query=q.query, top_k=k, filters=RetrievalFilters(include_confidential=q.include_confidential)
            )
        ),
        "hybrid_reranked": _run(
            lambda q: reranker.rerank(
                query=q.query,
                chunks=hybrid.retrieve(
                    db, query=q.query, top_k=10, filters=RetrievalFilters(include_confidential=q.include_confidential)
                ),
                top_k=k,
            ).chunks
        ),
    }


def _evaluate_mode_full(
    *,
    name: str,
    dataset: Sequence[EvalQuery],
    fn: Callable[[EvalQuery], tuple[List[RetrievedChunk], bool]],
    k: int = 3,
) -> Dict[str, Any]:
    answerable = [q for q in dataset if not q.expect_abstain]
    recalls: List[float] = []
    precisions: List[float] = []
    rrs: List[float] = []
    multi_hop_hits: List[float] = []
    faithfulness_hits: List[float] = []
    contamination_flags: List[float] = []
    abstention_acc: List[float] = []
    latencies_ms: List[float] = []

    for q in dataset:
        t0 = time.perf_counter()
        chunks, abstained = fn(q)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        top_hits = list(chunks)[:k]

        if q.expect_abstain:
            abstention_acc.append(1.0 if abstained else 0.0)
            continue

        needle = q.expected_substring.lower()
        rel_flags = [1 if needle in c.content.lower() else 0 for c in top_hits]
        hit = 1.0 if any(rel_flags) else 0.0
        recalls.append(hit)
        precisions.append(sum(rel_flags) / max(k, 1))

        rr = 0.0
        for rank_idx, flag in enumerate(rel_flags, start=1):
            if flag == 1:
                rr = 1.0 / rank_idx
                break
        rrs.append(rr)

        if q.is_multi_hop:
            multi_hop_hits.append(hit)

        faithfulness_hits.append(1.0 if (not abstained and hit == 1.0) else 0.0)

        if q.target_sku:
            allowed = {s.upper() for s in (q.allowed_skus or (q.target_sku,))}
            contaminated = False
            for c in top_hits:
                cpid = str(c.metadata.get("product_id", "")).upper()
                cpids = {str(p).upper() for p in c.metadata.get("product_ids", [])}
                all_skus = ({cpid} if cpid else set()) | cpids
                if all_skus and not (all_skus & allowed):
                    # Exclude shared warranty chunk on warranty queries
                    if not ("warranty" in q.query.lower() and "warranty" in c.content.lower()):
                        contaminated = True
                        break
            contamination_flags.append(1.0 if contaminated else 0.0)

    n = max(len(answerable), 1)
    return {
        "mode": name,
        f"recall@{k}": round(sum(recalls) / n, 4),
        "evidence_precision": round(sum(precisions) / n, 4),
        "mrr": round(sum(rrs) / n, 4),
        "source_faithfulness": round(sum(faithfulness_hits) / n, 4),
        "wrong_product_contamination": round(
            sum(contamination_flags) / max(len(contamination_flags), 1), 4
        ),
        "multi_hop_accuracy": round(
            sum(multi_hop_hits) / max(len(multi_hop_hits), 1), 4
        ),
        "abstention_accuracy": round(
            sum(abstention_acc) / max(len(abstention_acc), 1), 4
        )
        if abstention_acc
        else None,
        "p50_latency_ms": round(float(np.percentile(latencies_ms, 50)), 2),
        "p95_latency_ms": round(float(np.percentile(latencies_ms, 95)), 2),
        "cost_per_request_usd": 0.0,
    }


def evaluate_ablation(
    db: Session,
    *,
    dense: DenseRetriever,
    sparse: SparseRetriever,
    hybrid: HybridRetriever,
    reranker: CrossEncoderReranker,
    graph_rag: HybridGraphRAGRetriever,
    dataset: Sequence[EvalQuery] = EXTENDED_GRAPHRAG_EVAL_DATASET,
    k: int = 3,
) -> Dict[str, Dict[str, Any]]:
    """Run 4-way ablation: A Dense, B Hybrid RRF, C Hybrid+Rerank, D Hybrid GraphRAG."""
    return {
        "A_dense_only": _evaluate_mode_full(
            name="A_dense_only",
            dataset=dataset,
            k=k,
            fn=lambda q: (
                hits := dense.retrieve(
                    db, query=q.query, top_k=k, filters=RetrievalFilters(include_confidential=q.include_confidential)
                ),
                not any((c.dense_score or 0.0) >= 0.38 for c in hits),
            ),
        ),
        "B_hybrid_rrf": _evaluate_mode_full(
            name="B_hybrid_rrf",
            dataset=dataset,
            k=k,
            fn=lambda q: (
                hits := hybrid.retrieve(
                    db, query=q.query, top_k=k, filters=RetrievalFilters(include_confidential=q.include_confidential)
                ),
                not any((c.dense_score or 0.0) >= 0.38 or (c.sparse_score or 0.0) > 0 for c in hits),
            ),
        ),
        "C_hybrid_rerank": _evaluate_mode_full(
            name="C_hybrid_rerank",
            dataset=dataset,
            k=k,
            fn=lambda q: (
                hits := reranker.rerank(
                    query=q.query,
                    chunks=hybrid.retrieve(
                        db, query=q.query, top_k=10, filters=RetrievalFilters(include_confidential=q.include_confidential)
                    ),
                    top_k=k,
                ).chunks,
                not any((c.dense_score or 0.0) >= 0.38 or (c.sparse_score or 0.0) > 0 for c in hits),
            ),
        ),
        "D_hybrid_graphrag": _evaluate_mode_full(
            name="D_hybrid_graphrag",
            dataset=dataset,
            k=k,
            fn=lambda q: (
                out := graph_rag.retrieve(
                    db, query=q.query, top_k=k, filters=RetrievalFilters(include_confidential=q.include_confidential)
                ),
                out.chunks,
                bool(getattr(out, "abstained", out.low_confidence)),
            )[1:],
        ),
    }


def main() -> None:
    init_db()
    GraphIngestionPipeline().ingest(sync_neo4j=False)
    embedder = EmbeddingService()
    dense = DenseRetriever(embedder=embedder)
    sparse = SparseRetriever()
    hybrid = HybridRetriever(dense_retriever=dense, sparse_retriever=sparse)
    reranker = CrossEncoderReranker()
    rag_pipeline = RAGPipeline(hybrid_retriever=hybrid, reranker=reranker)
    graph_client = Neo4jGraphClient()
    graph_rag = HybridGraphRAGRetriever(rag_pipeline=rag_pipeline, graph_client=graph_client)

    db = SessionLocal()
    try:
        report = evaluate_ablation(
            db,
            dense=dense,
            sparse=sparse,
            hybrid=hybrid,
            reranker=reranker,
            graph_rag=graph_rag,
            k=3,
        )
        print(json.dumps(report, indent=2))
        out_path = CFG_BACKEND_DIR / "data" / "models" / "rag_ablation_report.json"
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    finally:
        db.close()


if __name__ == "__main__":
    main()
