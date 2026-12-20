"""Sparse lexical retriever: PostgreSQL FTS on Postgres and Okapi BM25 on SQLite."""

import math
import re
from collections import Counter
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import DocumentChunk, KnowledgeDocument
from app.rag.dense_retriever import RetrievalFilters, RetrievedChunk, matches_filters

# Preserves exact SKUs (cyb-neuro-x9), decimals (4.8), and alphanumeric spec tokens.
TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")


def tokenize_lexical(text: str) -> List[str]:
    """Tokenize text while preserving compound SKU and numeric specification tokens."""
    lowered = text.lower()
    raw_tokens = TOKEN_PATTERN.findall(lowered)
    expanded: List[str] = list(raw_tokens)
    for tok in raw_tokens:
        if "-" in tok:
            expanded.extend(part for part in tok.split("-") if part)
    return expanded


class SparseRetriever:
    """Lexical BM25 / PostgreSQL Full-Text Search retriever independent of embeddings."""

    def __init__(self, *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b

    def retrieve(
        self,
        db: Session,
        *,
        query: str,
        top_k: int = 10,
        filters: Optional[RetrievalFilters] = None,
    ) -> List[RetrievedChunk]:
        """Retrieve top-k lexically relevant chunks via BM25 or PostgreSQL FTS."""
        if not query.strip() or top_k <= 0:
            return []

        is_postgres = db.bind is not None and db.bind.dialect.name.lower() == "postgresql"
        if is_postgres:
            return self._retrieve_postgres_fts(db, query=query, top_k=top_k, filters=filters)
        return self._retrieve_bm25(db, query=query, top_k=top_k, filters=filters)

    def _retrieve_postgres_fts(
        self,
        db: Session,
        *,
        query: str,
        top_k: int,
        filters: Optional[RetrievalFilters],
    ) -> List[RetrievedChunk]:
        # Build a safe OR tsquery from alphanumeric tokens so hyphenated SKUs
        # (e.g., CYB-NEURO-X9) are never treated as negation operators.
        safe_terms = []
        seen_terms = set()
        for tok in tokenize_lexical(query):
            for part in re.findall(r"[a-z0-9]+", tok):
                if len(part) >= 2 and part not in seen_terms:
                    seen_terms.add(part)
                    safe_terms.append(part)
        if not safe_terms:
            return []

        or_query_str = " | ".join(safe_terms[:24])
        ts_query = func.to_tsquery("english", or_query_str)
        simple_query = func.to_tsquery("simple", or_query_str)
        fts_vec = func.coalesce(
            DocumentChunk.search_vector,
            func.to_tsvector("english", DocumentChunk.content),
        )
        simple_vec = func.to_tsvector("simple", DocumentChunk.content)
        fts_rank = func.ts_rank_cd(fts_vec, ts_query, 32)
        exact_rank = func.ts_rank_cd(simple_vec, simple_query, 32)
        combined_rank = fts_rank + (1.5 * exact_rank)

        stmt = (
            select(DocumentChunk, KnowledgeDocument, combined_rank.label("bm25_score"))
            .join(KnowledgeDocument, KnowledgeDocument.id == DocumentChunk.document_id)
            .where(fts_vec.op("@@")(ts_query) | simple_vec.op("@@")(simple_query))
            .order_by(combined_rank.desc())
            .limit(max(top_k * 4, 40))
        )
        rows = db.execute(stmt).all()
        results: List[RetrievedChunk] = []
        for chunk, doc, score in rows:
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
                    sparse_rank=len(results) + 1,
                    sparse_score=round(float(score), 6),
                )
            )
            if len(results) >= top_k:
                break
        return results

    def _retrieve_bm25(
        self,
        db: Session,
        *,
        query: str,
        top_k: int,
        filters: Optional[RetrievalFilters],
    ) -> List[RetrievedChunk]:
        stmt = (
            select(DocumentChunk, KnowledgeDocument)
            .join(KnowledgeDocument, KnowledgeDocument.id == DocumentChunk.document_id)
        )
        rows = db.execute(stmt).all()

        docs_filtered = [
            (chunk, doc)
            for chunk, doc in rows
            if matches_filters(chunk_meta=chunk.chunk_metadata, doc_type=doc.doc_type, filters=filters)
        ]
        if not docs_filtered:
            return []

        query_tokens = tokenize_lexical(query)
        if not query_tokens:
            return []

        # Exact compound identifiers (e.g., SKUs or numbers with units) receive extra boost.
        exact_identifiers = [
            tok for tok in TOKEN_PATTERN.findall(query.lower()) if ("-" in tok or any(ch.isdigit() for ch in tok))
        ]

        doc_tokens_list = [tokenize_lexical(f"{doc.title} {chunk.content}") for chunk, doc in docs_filtered]
        num_docs = len(doc_tokens_list)
        avg_dl = sum(len(toks) for toks in doc_tokens_list) / max(num_docs, 1)

        doc_freqs: Dict[str, int] = Counter()
        for toks in doc_tokens_list:
            for term in set(toks):
                doc_freqs[term] += 1

        scored = []
        for (chunk, doc), toks in zip(docs_filtered, doc_tokens_list):
            dl = len(toks)
            tf_map = Counter(toks)
            bm25 = 0.0
            for q_term in query_tokens:
                tf = tf_map.get(q_term, 0)
                if tf == 0:
                    continue
                df = doc_freqs.get(q_term, 0)
                idf = math.log(1.0 + (num_docs - df + 0.5) / (df + 0.5))
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / max(avg_dl, 1e-6)))
                bm25 += idf * ((tf * (self.k1 + 1.0)) / max(denom, 1e-6))

            lowered_content = chunk.content.lower()
            for ident in exact_identifiers:
                if ident in lowered_content:
                    bm25 += 2.5

            if bm25 > 0.0:
                scored.append((bm25, chunk, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        results: List[RetrievedChunk] = []
        for rank_idx, (score, chunk, doc) in enumerate(scored[:top_k], start=1):
            results.append(
                RetrievedChunk(
                    chunk_id=str(chunk.id),
                    document_id=str(doc.id),
                    doc_key=doc.doc_key,
                    title=doc.title,
                    content=chunk.content,
                    metadata=dict(chunk.chunk_metadata),
                    sparse_rank=rank_idx,
                    sparse_score=round(float(score), 6),
                )
            )
        return results
