"""Vector and FTS storage manager for incremental Hybrid RAG ingestion."""

from dataclasses import dataclass
from typing import List, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.models import DocumentChunk, KnowledgeDocument, VectorEmbedding
from app.rag.document_loader import LoadedDocument
from app.rag.embeddings import EmbedderProtocol
from app.rag.text_splitter import TextChunk, TextSplitter

logger = get_logger(__name__)


@dataclass(frozen=True)
class IngestionSummary:
    """Counts recorded during an incremental or rebuild ingestion run."""

    docs_processed: int
    docs_skipped: int
    chunks_added: int
    chunks_skipped: int


class VectorStore:
    """Persists KnowledgeDocuments, DocumentChunks, and VectorEmbeddings cleanly."""

    def ingest_documents(
        self,
        db: Session,
        *,
        documents: List[LoadedDocument],
        splitter: TextSplitter,
        embedder: EmbedderProtocol,
    ) -> IngestionSummary:
        """Incrementally ingest documents, skipping unchanged hashes and duplicate chunks."""
        is_postgres = db.bind is not None and db.bind.dialect.name.lower() == "postgresql"
        docs_processed = 0
        docs_skipped = 0
        chunks_added = 0
        chunks_skipped = 0

        for doc in documents:
            existing_doc = db.scalar(
                select(KnowledgeDocument).where(KnowledgeDocument.doc_key == doc.doc_key)
            )
            if existing_doc is not None and existing_doc.content_hash == doc.content_hash:
                docs_skipped += 1
                continue

            if existing_doc is not None:
                # Document changed: replace its chunks/embeddings cleanly.
                db.execute(
                    delete(DocumentChunk).where(DocumentChunk.document_id == existing_doc.id)
                )
                db.flush()
                existing_doc.title = doc.title
                existing_doc.source_path = doc.source_path
                existing_doc.doc_type = doc.doc_type
                existing_doc.content_hash = doc.content_hash
                existing_doc.doc_metadata = dict(doc.metadata)
                db_doc = existing_doc
            else:
                db_doc = KnowledgeDocument(
                    doc_key=doc.doc_key,
                    title=doc.title,
                    source_path=doc.source_path,
                    doc_type=doc.doc_type,
                    content_hash=doc.content_hash,
                    doc_metadata=dict(doc.metadata),
                )
                db.add(db_doc)
                db.flush()

            chunks: List[TextChunk] = splitter.split_document(doc)
            new_chunks: List[TextChunk] = []
            for chunk in chunks:
                dup = db.scalar(
                    select(DocumentChunk.id).where(DocumentChunk.chunk_hash == chunk.chunk_hash)
                )
                if dup is not None:
                    chunks_skipped += 1
                    continue
                new_chunks.append(chunk)

            if new_chunks:
                vectors = embedder.embed_documents([c.content for c in new_chunks])
                for chunk, vec in zip(new_chunks, vectors):
                    search_vec_val = (
                        func.to_tsvector("english", chunk.content)
                        if is_postgres
                        else chunk.content.lower()
                    )
                    db_chunk = DocumentChunk(
                        document_id=db_doc.id,
                        chunk_index=chunk.chunk_index,
                        chunk_hash=chunk.chunk_hash,
                        content=chunk.content,
                        search_vector=search_vec_val,
                        chunk_metadata=dict(chunk.metadata),
                    )
                    db.add(db_chunk)
                    db.flush()
                    db.add(
                        VectorEmbedding(
                            chunk_id=db_chunk.id,
                            embedding=vec,
                            model_name=embedder.model_name,
                        )
                    )
                    chunks_added += 1

            docs_processed += 1

        db.commit()
        summary = IngestionSummary(
            docs_processed=docs_processed,
            docs_skipped=docs_skipped,
            chunks_added=chunks_added,
            chunks_skipped=chunks_skipped,
        )
        logger.info("Ingestion complete: %s", summary)
        return summary

    def clear_all(self, db: Session) -> None:
        """Delete all ingested documents, chunks, and vector embeddings."""
        db.execute(delete(VectorEmbedding))
        db.execute(delete(DocumentChunk))
        db.execute(delete(KnowledgeDocument))
        db.commit()
        logger.info("Cleared all RAG documents, chunks, and embeddings.")

    def count_chunks(self, db: Session) -> int:
        """Return total stored DocumentChunk count."""
        return int(db.scalar(select(func.count(DocumentChunk.id))) or 0)
