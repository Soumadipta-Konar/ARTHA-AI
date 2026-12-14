"""FastAPI application factory and router registration for BLACK MARKET AI."""

from contextlib import asynccontextmanager
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.dependencies import get_embedder, get_reranker
from app.api.routes import admin, health, negotiations, products
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.database.db import SessionLocal, init_db
from app.services.seed_service import seed_database

logger = get_logger(__name__)


def _prewarm_rag_models() -> None:
    try:
        get_embedder()._get_model()
        get_reranker()._get_model()
        logger.info("Hybrid RAG neural models pre-warmed.")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Pre-warming RAG models skipped: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize schema and seed public catalog on application startup."""
    configure_logging()
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()

    if get_settings().PREWARM_RAG_MODELS:
        threading.Thread(target=_prewarm_rag_models, daemon=True).start()

    logger.info("BLACK MARKET AI API startup complete.")
    yield


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        description="Hybrid RAG + Game Theory + Reinforcement Learning Negotiation Platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router, prefix="/api")
    app.include_router(products.router, prefix="/api")
    app.include_router(negotiations.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")

    return app


app = create_app()
