"""Protected administrative routes for Hybrid RAG document ingestion."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_embedder, get_ingestion_tools
from app.api.schemas.admin import RagIngestRequest, RagIngestResponse
from app.core.config import BASE_DIR
from app.core.security import require_admin_api_key
from app.database.db import get_db
from app.rag.embeddings import EmbedderProtocol

router = APIRouter(prefix="/admin", tags=["Admin"])

DEFAULT_KB_DIR = BASE_DIR / "backend" / "data" / "knowledge_base"


@router.post(
    "/rag/ingest",
    response_model=RagIngestResponse,
    dependencies=[Depends(require_admin_api_key)],
)
def ingest_rag_documents(
    payload: RagIngestRequest = RagIngestRequest(),
    db: Session = Depends(get_db),
    embedder: EmbedderProtocol = Depends(get_embedder),
) -> RagIngestResponse:
    """Trigger incremental Hybrid RAG ingestion or rebuild (Admin API Key required)."""
    loader, splitter, store = get_ingestion_tools()
    target_dir = Path(payload.directory) if payload.directory else DEFAULT_KB_DIR

    # Prevent path traversal outside workspace root.
    resolved = target_dir.resolve()
    if not resolved.is_relative_to(BASE_DIR.resolve()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ingestion directory must reside within workspace.",
        )

    if not resolved.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Knowledge directory not found: {resolved}",
        )

    documents = loader.load_directory(resolved)
    if payload.rebuild:
        store.clear_all(db)

    summary = store.ingest_documents(
        db,
        documents=documents,
        splitter=splitter,
        embedder=embedder,
    )
    total_chunks = store.count_chunks(db)
    return RagIngestResponse(
        rebuild=payload.rebuild,
        docs_processed=summary.docs_processed,
        docs_skipped=summary.docs_skipped,
        chunks_added=summary.chunks_added,
        chunks_skipped=summary.chunks_skipped,
        total_chunks_in_store=total_chunks,
    )
