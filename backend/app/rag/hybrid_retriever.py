"""Hybrid retriever combining dense semantic search and sparse BM25/FTS via RRF."""

from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.dense_retriever import DenseRetriever, RetrievalFilters, RetrievedChunk
from app.rag.fusion import reciprocal_rank_fusion
from app.rag.sparse_retriever import SparseRetriever

logger = get_logger(__name__)


class HybridRetriever:
    """Executes dense + sparse retrieval independently and merges via Reciprocal Rank Fusion."""

    def __init__(
        self,
        *,
        dense_retriever: DenseRetriever,
        sparse_retriever: Optional[SparseRetriever] = None,
        rrf_k: Optional[int] = None,
        dense_weight: float = 1.0,
        sparse_weight: float = 1.0,
        top_k_dense: Optional[int] = None,
        top_k_sparse: Optional[int] = None,
    ) -> None:
        settings = get_settings()
        self.dense_retriever = dense_retriever
        self.sparse_retriever = sparse_retriever or SparseRetriever()
        self.rrf_k = rrf_k or settings.RAG_RRF_K
        self.dense_weight = dense_weight
        self.sparse_weight = sparse_weight
        self.top_k_dense = top_k_dense or settings.RAG_TOP_K_DENSE
        self.top_k_sparse = top_k_sparse or settings.RAG_TOP_K_SPARSE

    def retrieve(
        self,
        db: Session,
        *,
        query: str,
        top_k: int = 10,
        filters: Optional[RetrievalFilters] = None,
    ) -> List[RetrievedChunk]:
        """Run dense and sparse retrieval independently and return RRF-fused top-k chunks."""
        if not query.strip() or top_k <= 0:
            return []

        try:
            dense_hits = self.dense_retriever.retrieve(
                db,
                query=query,
                top_k=max(self.top_k_dense, top_k),
                filters=filters,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Dense retrieval unavailable (%s); falling back to sparse BM25/FTS.", exc)
            dense_hits = []
        sparse_hits = self.sparse_retriever.retrieve(
            db,
            query=query,
            top_k=max(self.top_k_sparse, top_k),
            filters=filters,
        )

        fused = reciprocal_rank_fusion(
            dense_results=dense_hits,
            sparse_results=sparse_hits,
            k=self.rrf_k,
            dense_weight=self.dense_weight,
            sparse_weight=self.sparse_weight,
        )
        return fused[:top_k]
