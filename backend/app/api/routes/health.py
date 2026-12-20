"""System health check API routes (minimal public liveness; developer-only diagnostics)."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.dependencies import get_graph_client, get_llm_router, get_rl_agent
from app.api.routes.auth import developer
from app.api.schemas.product import HealthResponse, PublicHealthResponse
from app.core.config import Settings, get_settings
from app.database.db import get_db
from app.database.models import DocumentChunk, Product
from app.graph.client import Neo4jGraphClient
from app.llm.router import LLMProviderRouter
from app.reinforcement_learning.rl_agent import RLNegotiationAgent

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=PublicHealthResponse)
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PublicHealthResponse:
    """Return minimal public liveness status without leaking infrastructure internals."""
    db_connected = False
    products_count = 0

    try:
        db.execute(text("SELECT 1"))
        db_connected = True
        products_count = int(db.scalar(select(func.count(Product.id))) or 0)
    except Exception:  # noqa: BLE001
        db_connected = False

    return PublicHealthResponse(
        status="ok" if db_connected else "degraded",
        app_name=settings.APP_NAME,
        database_connected=db_connected,
        products_count=products_count,
    )


@router.get("/health/details", response_model=HealthResponse, dependencies=[Depends(developer)])
def health_details(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    rl_agent: RLNegotiationAgent = Depends(get_rl_agent),
    graph_client: Neo4jGraphClient = Depends(get_graph_client),
    llm_router: LLMProviderRouter = Depends(get_llm_router),
) -> HealthResponse:
    """Verify database, RAG chunks, RL policy, LLM providers, and graph status (developer only)."""
    db_connected = False
    products_count = 0
    chunks_count = 0
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"

    try:
        db.execute(text("SELECT 1"))
        db_connected = True
        products_count = int(db.scalar(select(func.count(Product.id))) or 0)
        chunks_count = int(db.scalar(select(func.count(DocumentChunk.id))) or 0)
    except Exception:  # noqa: BLE001
        db_connected = False

    graph_status = graph_client.health_status()

    return HealthResponse(
        status="ok" if db_connected else "degraded",
        app_name=settings.APP_NAME,
        database_dialect=dialect,
        database_connected=db_connected,
        products_count=products_count,
        rag_chunks_count=chunks_count,
        rl_policy_trained=rl_agent.is_trained,
        gemini_configured=bool(settings.GEMINI_API_KEY),
        adaption_configured=bool(settings.ADAPTION_API_KEY),
        groq_configured=bool(settings.GROQ_API_KEY),
        llm_offline_mode=bool(settings.LLM_OFFLINE_MODE),
        active_llm_providers=(
            []
            if settings.LLM_OFFLINE_MODE
            else llm_router.configured_providers()
        ),
        dataset_llm_providers=(
            []
            if settings.LLM_OFFLINE_MODE
            else llm_router.configured_dataset_providers()
        ),
        neo4j_configured=bool(graph_status.get("neo4j_configured", False)),
        neo4j_connected=bool(graph_status.get("neo4j_connected", False)),
        graph_backend=str(graph_status.get("graph_backend", "uninitialized")),
        note=(
            "Running local SQLite mode"
            if dialect == "sqlite"
            else "Running PostgreSQL + pgvector mode"
        ),
    )

