"""Hybrid GraphRAG combining Vector+BM25 RRF with bounded Neo4j/KG traversal."""

from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.models import DocumentChunk, KnowledgeDocument
from app.graph.client import Neo4jGraphClient
from app.rag.dense_retriever import RetrievalFilters, RetrievedChunk, matches_filters
from app.rag.rag_pipeline import RAGPipeline, RetrievalOutput
from app.rag.sparse_retriever import tokenize_lexical

logger = get_logger(__name__)

# Known product aliases for deterministic entity linking without LLM cost.
ENTITY_ALIASES: Dict[str, tuple[str, ...]] = {
    "CYB-NEURO-X9": ("cyb-neuro-x9", "neurolink", "kuroshio", "cortex bridge", "zerotrace"),
    "DECK-PHANTOM-V4": ("deck-phantom-v4", "phantom-v4", "spectre", "icebreaker", "64-qubit", "cyberdeck"),
    "OPT-KITSUNE-77": ("opt-kitsune-77", "kitsune-77", "kitsune", "ocular", "thermal-spectral"),
    "STL-GHOST-M2": ("stl-ghost-m2", "ghost-m2", "mirage", "rf cloak"),
    "QNT-VAULT-512": ("qnt-vault-512", "q-vault", "aegis", "die-zeroization"),
    "BIO-ADREN-S3": ("bio-adren-s3", "adren-s3", "valkyrie", "reflex regulator"),
}

MULTI_HOP_TRIGGERS = (
    "pair",
    "pairs",
    "compatible",
    "lead time",
    "replace",
    "replacement",
    "compare",
    "alternative",
    "warranty",
    "guarantee",
    "competition",
    "rival",
    "which",
)

STOPWORDS: Set[str] = {
    "what",
    "which",
    "does",
    "have",
    "with",
    "that",
    "this",
    "from",
    "for",
    "and",
    "the",
    "are",
    "how",
    "many",
    "long",
    "its",
    "why",
    "against",
    "protect",
    "support",
    "between",
    "difference",
    "versus",
    "into",
    "about",
    "when",
    "there",
    "their",
    "can",
    "you",
    "tell",
    "standard",
    "modules",
    "other",
    "than",
    "include",
    "includes",
    "contain",
    "contains",
    "provide",
    "provides",
    "offer",
    "offers",
    "cover",
    "covers",
    "make",
    "work",
    "used",
    "need",
    "want",
    "give",
    "much",
    "many",
}


@dataclass
class GraphEntityLinks:
    """Entities and multi-hop signals extracted from a buyer query."""

    linked_skus: List[str] = field(default_factory=list)
    is_multi_hop: bool = False
    is_warranty_query: bool = False
    is_market_query: bool = False
    non_entity_terms: List[str] = field(default_factory=list)


def link_query_entities(query: str) -> GraphEntityLinks:
    """Deterministically link buyer query terms to canonical product SKUs and concepts."""
    lowered = query.lower()
    linked: List[str] = []
    alias_tokens: Set[str] = set()

    for sku, aliases in ENTITY_ALIASES.items():
        if any(alias in lowered for alias in aliases):
            linked.append(sku)
            for alias in aliases:
                alias_tokens.update(tokenize_lexical(alias))

    is_multi_hop = any(trig in lowered for trig in MULTI_HOP_TRIGGERS)
    is_warranty = any(w in lowered for w in ("warranty", "guarantee", "cold-swap", "escrow", "defect"))
    is_market = any(w in lowered for w in ("lead time", "competition", "rival", "discount", "scarce", "demand"))

    q_tokens = tokenize_lexical(query)
    non_entity_terms = [
        tok for tok in q_tokens if tok not in alias_tokens and tok not in STOPWORDS and len(tok) >= 3
    ]

    return GraphEntityLinks(
        linked_skus=linked,
        is_multi_hop=is_multi_hop,
        is_warranty_query=is_warranty,
        is_market_query=is_market,
        non_entity_terms=non_entity_terms,
    )


class HybridGraphRAGRetriever:
    """Extends Hybrid RAG (Dense + Sparse + RRF + Rerank) with Neo4j/KG multi-hop evidence."""

    def __init__(
        self,
        *,
        rag_pipeline: RAGPipeline,
        graph_client: Optional[Neo4jGraphClient] = None,
    ) -> None:
        self.rag_pipeline = rag_pipeline
        self.graph_client = graph_client or Neo4jGraphClient()

    def retrieve(
        self,
        db: Session,
        *,
        query: str,
        top_k: int = 3,
        filters: Optional[RetrievalFilters] = None,
    ) -> RetrievalOutput:
        """Execute Dense + Sparse + KG Entity Linking + Bounded Traversal + Source-Aware Reranking."""
        base_out = self.rag_pipeline.retrieve(
            db,
            query=query,
            top_k=max(top_k * 2, 6),
            fusion_candidates=14,
            filters=filters,
        )

        links = link_query_entities(query)
        target_skus = list(links.linked_skus)
        if filters and filters.product_id and filters.product_id.upper() not in target_skus:
            target_skus.append(filters.product_id.upper())

        # Bounded 1-2 hop graph neighborhood query (Neo4j AuraDB or explicit local fallback).
        graph_res = self.graph_client.query_product_neighborhood(
            skus=target_skus,
            max_hops=2 if links.is_multi_hop else 1,
            limit=25,
        )
        related_skus = [s.upper() for s in graph_res.get("related_skus", [])]
        graph_facts = graph_res.get("facts", [])
        graph_chunk_hashes = list(graph_res.get("evidence_chunk_ids", []))

        # If multi-hop discovered related SKUs (e.g., PAIRS_WITH), pull their supporting chunks too.
        if links.is_multi_hop and related_skus:
            extra_res = self.graph_client.query_product_neighborhood(
                skus=related_skus,
                max_hops=1,
                limit=15,
            )
            for cid in extra_res.get("evidence_chunk_ids", []):
                if cid not in graph_chunk_hashes:
                    graph_chunk_hashes.append(cid)
            for fact in extra_res.get("facts", []):
                if fact not in graph_facts:
                    graph_facts.append(fact)

        # Hydrate graph-linked DocumentChunks from SQLAlchemy so graph paths inject missed evidence.
        merged_by_id: Dict[str, RetrievedChunk] = {c.chunk_id: c for c in base_out.chunks}
        graph_boost_ids: Set[str] = set()

        if graph_chunk_hashes:
            rows = db.execute(
                select(DocumentChunk, KnowledgeDocument).join(
                    KnowledgeDocument, KnowledgeDocument.id == DocumentChunk.document_id
                )
            ).all()
            hash_prefixes = set(graph_chunk_hashes)
            for chunk, doc in rows:
                if chunk.chunk_hash[:16] not in hash_prefixes:
                    continue
                if not matches_filters(
                    chunk_meta=chunk.chunk_metadata, doc_type=doc.doc_type, filters=filters
                ):
                    continue
                cid = str(chunk.id)
                graph_boost_ids.add(cid)
                if cid not in merged_by_id:
                    merged_by_id[cid] = RetrievedChunk(
                        chunk_id=cid,
                        document_id=str(doc.id),
                        doc_key=doc.doc_key,
                        title=doc.title,
                        content=chunk.content,
                        metadata=dict(chunk.chunk_metadata),
                        rrf_score=0.015,
                    )

        # Source-aware scoring to curb wrong-product contamination and reward multi-hop matches.
        allowed_skus = {s.upper() for s in target_skus}
        if links.is_multi_hop:
            allowed_skus.update(related_skus)

        scored_candidates: List[tuple[float, bool, RetrievedChunk]] = []
        for chunk in merged_by_id.values():
            base_score = float(chunk.rrf_score or 0.0)
            if chunk.rerank_score is not None:
                base_score += max(-0.03, min(0.05, chunk.rerank_score * 0.006))

            lowered_content = chunk.content.lower()
            term_hits = sum(1 for t in links.non_entity_terms if t in lowered_content)
            base_score += 0.015 * term_hits

            chunk_pid = str(chunk.metadata.get("product_id", "")).upper()
            chunk_pids = {str(p).upper() for p in chunk.metadata.get("product_ids", [])}
            all_chunk_skus = ({chunk_pid} if chunk_pid else set()) | chunk_pids

            is_contaminated = False
            if allowed_skus and all_chunk_skus:
                if all_chunk_skus & allowed_skus:
                    base_score += 0.022
                    if chunk.chunk_id in graph_boost_ids:
                        base_score += 0.010
                else:
                    is_warranty_chunk = "warranty" in lowered_content and links.is_warranty_query
                    if not is_warranty_chunk:
                        is_contaminated = True
                        base_score -= 0.10
            elif chunk.chunk_id in graph_boost_ids:
                base_score += 0.010

            scored_candidates.append((base_score, is_contaminated, chunk))

        # Prefer non-contaminated chunks when verified matching chunks exist.
        clean_candidates = [item for item in scored_candidates if not item[1]]
        pool = clean_candidates if clean_candidates else scored_candidates
        pool.sort(key=lambda item: item[0], reverse=True)
        final_chunks = [c for _, _, c in pool[:top_k]]

        # Grounding & abstention check: ensure non-entity terms are grounded if present.
        has_term_grounding = True
        if links.non_entity_terms and final_chunks:
            combined_text = " ".join(c.content.lower() for c in final_chunks)
            matched_terms = sum(1 for t in links.non_entity_terms if t in combined_text)
            coverage = matched_terms / max(len(links.non_entity_terms), 1)
            min_required_coverage = 0.30 if len(links.non_entity_terms) >= 3 else 0.50
            if (matched_terms == 0 or coverage < min_required_coverage) and all(
                (c.dense_score or 0.0) < 0.48 for c in final_chunks
            ):
                has_term_grounding = False

        low_confidence = base_out.low_confidence or not final_chunks or not has_term_grounding
        if graph_facts and has_term_grounding and final_chunks:
            # Graph path + term grounding confirms high-confidence evidence
            low_confidence = False

        sources = [
            {
                "chunk_id": c.chunk_id,
                "doc_key": c.doc_key,
                "title": c.title,
                "section": c.metadata.get("section", "General"),
                "dense_rank": c.dense_rank,
                "dense_score": c.dense_score,
                "sparse_rank": c.sparse_rank,
                "sparse_score": c.sparse_score,
                "rrf_score": c.rrf_score,
                "rerank_score": c.rerank_score,
                "graph_supported": c.chunk_id in graph_boost_ids,
            }
            for c in final_chunks
        ]

        out = RetrievalOutput(
            chunks=final_chunks,
            rerank_fallback=base_out.rerank_fallback,
            low_confidence=low_confidence,
            sources=sources,
        )
        # Attach optional GraphRAG metadata cleanly via attributes on RetrievalOutput or dict
        out.graph_facts = graph_facts[:8]  # type: ignore[attr-defined]
        out.graph_backend = graph_res.get("graph_backend", "unavailable")  # type: ignore[attr-defined]
        out.neo4j_connected = bool(graph_res.get("neo4j_connected", False))  # type: ignore[attr-defined]
        out.abstained = low_confidence  # type: ignore[attr-defined]
        return out
