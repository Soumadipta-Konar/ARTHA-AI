"""Dense semantic vector retriever supporting pgvector (Postgres) and NumPy cosine (SQLite)."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import DocumentChunk, KnowledgeDocument, VectorEmbedding
from app.rag.embeddings import EmbedderProtocol


@dataclass
class RetrievalFilters:
    """Metadata filters shared across dense and sparse retrievers."""

    doc_type: Optional[str] = None
    product_id: Optional[str] = None
    source: Optional[str] = None
    include_confidential: bool = False


@dataclass
class RetrievedChunk:
    """Unified retrieved chunk record carrying dense, sparse, RRF, and rerank scores."""

    chunk_id: str
    document_id: str
    doc_key: str
    title: str
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    dense_rank: Optional[int] = None
    dense_score: Optional[float] = None
    sparse_rank: Optional[int] = None
    sparse_score: Optional[float] = None
    rrf_score: Optional[float] = None
    rerank_score: Optional[float] = None


def matches_filters(
    *,
    chunk_meta: Dict[str, Any],
    doc_type: str,
    filters: Optional[RetrievalFilters],
) -> bool:
    """Apply consistent metadata filtering across retrieval backends."""
    if filters is None:
        return not bool(chunk_meta.get("is_confidential", False))

    if not filters.include_confidential and bool(chunk_meta.get("is_confidential", False)):
        return False

    if filters.doc_type and doc_type.lower() != filters.doc_type.lower():
        return False

    if filters.source and str(chunk_meta.get("source", "")).lower() != filters.source.lower():
        return False

    if filters.product_id:
        pid = filters.product_id.upper()
        meta_pid = str(chunk_meta.get("product_id", "")).upper()
        meta_pids = [str(p).upper() for p in chunk_meta.get("product_ids", [])]
        if pid != meta_pid and pid not in meta_pids:
            return False

    return True


class DenseRetriever:
    """Semantic cosine similarity retriever over stored chunk embeddings."""

    def __init__(self, embedder: EmbedderProtocol) -> None:
        self.embedder = embedder

    def retrieve(
        self,
        db: Session,
        *,
        query: str,
        top_k: int = 10,
        filters: Optional[RetrievalFilters] = None,
    ) -> List[RetrievedChunk]:
        """Retrieve top-k semantically similar chunks using cosine similarity."""
        if not query.strip() or top_k <= 0:
            return []

        query_vec = self.embedder.embed_query(query)
        is_postgres = db.bind is not None and db.bind.dialect.name.lower() == "postgresql"

        if is_postgres:
            return self._retrieve_postgres(db, query_vec=query_vec, top_k=top_k, filters=filters)
        return self._retrieve_in_process(db, query_vec=query_vec, top_k=top_k, filters=filters)

    def _retrieve_postgres(
        self,
        db: Session,
        *,
        query_vec: List[float],
        top_k: int,
        filters: Optional[RetrievalFilters],
    ) -> List[RetrievedChunk]:
        distance_expr = VectorEmbedding.embedding.cosine_distance(query_vec)
        stmt = (
            select(
                DocumentChunk,
                KnowledgeDocument,
                (1.0 - distance_expr).label("cosine_sim"),
            )
            .join(VectorEmbedding, VectorEmbedding.chunk_id == DocumentChunk.id)
            .join(KnowledgeDocument, KnowledgeDocument.id == DocumentChunk.document_id)
            .order_by(distance_expr.asc())
            .limit(max(top_k * 4, 40))
        )
        rows = db.execute(stmt).all()
        results: List[RetrievedChunk] = []
        for chunk, doc, sim in rows:
            if not matches_filters(chunk_meta=chunk.chunk_metadata, doc_type=doc.doc_type, filters=filters):
                continue
            results.append(
                RetrievedChunk(
                    chunk_id=str(chunk.id),
                    document_id=str(doc.id),
                    doc_key=doc.doc_key,
                    title=doc.title,
                    content=chunk.content,
                    metadata=dict(chunk.chunk_metadata),
                    dense_rank=len(results) + 1,
                    dense_score=round(float(sim), 6),
                )
            )
            if len(results) >= top_k:
                break
        return results

    def _retrieve_in_process(
        self,
        db: Session,
        *,
        query_vec: List[float],
        top_k: int,
        filters: Optional[RetrievalFilters],
    ) -> List[RetrievedChunk]:
        stmt = (
            select(DocumentChunk, KnowledgeDocument, VectorEmbedding.embedding)
            .join(VectorEmbedding, VectorEmbedding.chunk_id == DocumentChunk.id)
            .join(KnowledgeDocument, KnowledgeDocument.id == DocumentChunk.document_id)
        )
        rows = db.execute(stmt).all()

        filtered_items = []
        vectors = []
        for chunk, doc, emb in rows:
            if not matches_filters(chunk_meta=chunk.chunk_metadata, doc_type=doc.doc_type, filters=filters):
                continue
            filtered_items.append((chunk, doc))
            vectors.append(emb)

        if not filtered_items:
            return []

        mat = np.asarray(vectors, dtype=np.float64)
        q = np.asarray(query_vec, dtype=np.float64)
        q_norm = float(np.linalg.norm(q))
        if q_norm == 0.0:
            return []
        q = q / q_norm

        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms = np.where(norms == 0.0, 1.0, norms)
        mat_normed = mat / norms
        sims = mat_normed @ q

        ranked_indices = np.argsort(-sims)[:top_k]
        results: List[RetrievedChunk] = []
        for rank_idx, row_idx in enumerate(ranked_indices, start=1):
            chunk, doc = filtered_items[int(row_idx)]
            results.append(
                RetrievedChunk(
                    chunk_id=str(chunk.id),
                    document_id=str(doc.id),
                    doc_key=doc.doc_key,
                    title=doc.title,
                    content=chunk.content,
                    metadata=dict(chunk.chunk_metadata),
                    dense_rank=rank_idx,
                    dense_score=round(float(sims[int(row_idx)]), 6),
                )
            )
        return results
