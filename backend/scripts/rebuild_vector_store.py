"""Full vector & FTS store rebuild script for BLACK MARKET AI."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.db import SessionLocal, init_db
from app.rag.document_loader import DocumentLoader
from app.rag.embeddings import EmbeddingService
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore
from scripts.ingest_documents import DEFAULT_KB_DIR


def rebuild_store(kb_dir: Path = DEFAULT_KB_DIR):
    """Clear all stored RAG records and re-ingest from disk."""
    init_db()
    loader = DocumentLoader()
    splitter = TextSplitter()
    embedder = EmbeddingService()
    store = VectorStore()

    documents = loader.load_directory(kb_dir)
    db = SessionLocal()
    try:
        store.clear_all(db)
        return store.ingest_documents(
            db,
            documents=documents,
            splitter=splitter,
            embedder=embedder,
        )
    finally:
        db.close()


def main() -> None:
    summary = rebuild_store()
    print(
        f"Rebuild complete | docs_processed={summary.docs_processed} "
        f"chunks_added={summary.chunks_added}"
    )


if __name__ == "__main__":
    main()
