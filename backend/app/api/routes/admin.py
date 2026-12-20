"""Protected administrative routes for Hybrid RAG document ingestion."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_embedder,
    get_graph_client,
    get_ingestion_tools,
    get_rag_pipeline,
)
from app.api.schemas.admin import (
    GraphIngestResponse,
    RagIngestRequest,
    RagIngestResponse,
    RestockRequest,
    RestockResponse,
)
from app.core.config import BACKEND_DIR, BASE_DIR
from app.core.security import require_admin_api_key
from app.database.db import get_db
from app.graph.client import Neo4jGraphClient
from app.graph.ingestion import GraphIngestionPipeline
from app.rag.embeddings import EmbedderProtocol
from app.services.seed_service import restock_catalog

router = APIRouter(prefix="/admin", tags=["Admin"])

DEFAULT_KB_DIR = BACKEND_DIR / "data" / "knowledge_base"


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
    get_rag_pipeline().clear_cache()
    total_chunks = store.count_chunks(db)
    return RagIngestResponse(
        rebuild=payload.rebuild,
        docs_processed=summary.docs_processed,
        docs_skipped=summary.docs_skipped,
        chunks_added=summary.chunks_added,
        chunks_skipped=summary.chunks_skipped,
        total_chunks_in_store=total_chunks,
    )


@router.post(
    "/graph/ingest",
    response_model=GraphIngestResponse,
    dependencies=[Depends(require_admin_api_key)],
)
def ingest_knowledge_graph(
    payload: RagIngestRequest = RagIngestRequest(),
    graph_client: Neo4jGraphClient = Depends(get_graph_client),
) -> GraphIngestResponse:
    """Build Knowledge Graph from KB and upsert idempotently to Neo4j AuraDB if configured."""
    target_dir = Path(payload.directory) if payload.directory else DEFAULT_KB_DIR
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

    report = GraphIngestionPipeline().ingest(
        kb_dir=resolved,
        neo4j_client=graph_client,
        sync_neo4j=True,
    )
    graph_client.clear_cache()
    return GraphIngestResponse(
        documents_loaded=report.documents_loaded,
        nodes_total=report.nodes_total,
        edges_total=report.edges_total,
        rejected_candidates_count=report.rejected_candidates_count,
        neo4j_synced=report.neo4j_synced,
        neo4j_sync_details=report.neo4j_sync_details,
    )


@router.post(
    "/inventory/restock",
    response_model=RestockResponse,
    dependencies=[Depends(require_admin_api_key)],
)
def restock_inventory(
    payload: RestockRequest = RestockRequest(),
    db: Session = Depends(get_db),
) -> RestockResponse:
    """Restock catalog inventory up to configured target/min quantities (Admin API Key required)."""
    updated = restock_catalog(db, min_quantity=payload.min_quantity)
    return RestockResponse(inventory=updated)
