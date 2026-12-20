"""Reciprocal Rank Fusion (RRF) combining dense and sparse retrieval lists."""

from typing import Dict, List

from app.rag.dense_retriever import RetrievedChunk


def reciprocal_rank_fusion(
    *,
    dense_results: List[RetrievedChunk],
    sparse_results: List[RetrievedChunk],
    k: int = 60,
    dense_weight: float = 1.0,
    sparse_weight: float = 1.0,
) -> List[RetrievedChunk]:
    """Fuse dense and sparse result lists via RRF_score(d) = sum_i w_i / (k + rank_i(d)).

    Deduplicates chunks by `chunk_id` and preserves original dense/sparse rank metadata.
    """
    if k <= 0:
        raise ValueError("RRF constant k must be positive.")

    fused: Dict[str, RetrievedChunk] = {}

    for fallback_rank, item in enumerate(dense_results, start=1):
        rank = item.dense_rank or fallback_rank
        rrf_contrib = dense_weight / (k + rank)
        existing = fused.get(item.chunk_id)
        if existing is None:
            fused[item.chunk_id] = RetrievedChunk(
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                doc_key=item.doc_key,
                title=item.title,
                content=item.content,
                metadata=dict(item.metadata),
                dense_rank=rank,
                dense_score=item.dense_score,
                sparse_rank=item.sparse_rank,
                sparse_score=item.sparse_score,
                rrf_score=rrf_contrib,
            )
        else:
            existing.dense_rank = rank
            existing.dense_score = item.dense_score
            existing.rrf_score = (existing.rrf_score or 0.0) + rrf_contrib

    for fallback_rank, item in enumerate(sparse_results, start=1):
        rank = item.sparse_rank or fallback_rank
        rrf_contrib = sparse_weight / (k + rank)
        existing = fused.get(item.chunk_id)
        if existing is None:
            fused[item.chunk_id] = RetrievedChunk(
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                doc_key=item.doc_key,
                title=item.title,
                content=item.content,
                metadata=dict(item.metadata),
                dense_rank=item.dense_rank,
                dense_score=item.dense_score,
                sparse_rank=rank,
                sparse_score=item.sparse_score,
                rrf_score=rrf_contrib,
            )
        else:
            existing.sparse_rank = rank
            existing.sparse_score = item.sparse_score
            existing.rrf_score = (existing.rrf_score or 0.0) + rrf_contrib

    ordered = sorted(
        fused.values(),
        key=lambda chunk: chunk.rrf_score or 0.0,
        reverse=True,
    )
    for chunk in ordered:
        chunk.rrf_score = round(float(chunk.rrf_score or 0.0), 8)
    return ordered
