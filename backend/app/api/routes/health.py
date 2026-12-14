"""System health check API route."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.dependencies import get_rl_agent
from app.api.schemas.product import HealthResponse
from app.core.config import Settings, get_settings
from app.database.db import get_db
from app.database.models import DocumentChunk, Product
from app.reinforcement_learning.rl_agent import RLNegotiationAgent

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    rl_agent: RLNegotiationAgent = Depends(get_rl_agent),
) -> HealthResponse:
    """Verify database connectivity, seeded products, RAG chunks, and RL/LLM status."""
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

    return HealthResponse(
        status="ok" if db_connected else "degraded",
        app_name=settings.APP_NAME,
        database_dialect=dialect,
        database_connected=db_connected,
        products_count=products_count,
        rag_chunks_count=chunks_count,
        rl_policy_trained=rl_agent.is_trained,
        gemini_configured=bool(settings.GEMINI_API_KEY),
        note=(
            "Running local SQLite mode"
            if dialect == "sqlite"
            else "Running PostgreSQL + pgvector mode"
        ),
    )
