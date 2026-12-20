"""Incremental knowledge base ingestion script for Hybrid RAG."""

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import BACKEND_DIR as CFG_BACKEND_DIR
from app.database.db import SessionLocal, init_db
from app.rag.document_loader import DocumentLoader
from app.rag.embeddings import EmbeddingService
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore

DEFAULT_KB_DIR = CFG_BACKEND_DIR / "data" / "knowledge_base"


def run_ingestion(kb_dir: Path = DEFAULT_KB_DIR):
    """Load and incrementally ingest all documents from `kb_dir`."""
    init_db()
    loader = DocumentLoader()
    splitter = TextSplitter()
    embedder = EmbeddingService()
    store = VectorStore()

    documents = loader.load_directory(kb_dir)
    db = SessionLocal()
    try:
        return store.ingest_documents(
            db,
            documents=documents,
            splitter=splitter,
            embedder=embedder,
        )
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Incrementally ingest knowledge base documents.")
    parser.add_argument("--dir", type=Path, default=DEFAULT_KB_DIR)
    args = parser.parse_args()

    summary = run_ingestion(args.dir)
    print(
        f"Ingestion complete | docs_processed={summary.docs_processed} "
        f"docs_skipped={summary.docs_skipped} chunks_added={summary.chunks_added} "
        f"chunks_skipped={summary.chunks_skipped}"
    )


if __name__ == "__main__":
    main()
