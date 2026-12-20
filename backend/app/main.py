"""FastAPI application factory, trace middleware, exception handlers, and routers."""

from contextlib import asynccontextmanager
import threading
import uuid

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.dependencies import get_embedder, get_reranker
from app.api.routes import admin, auth, graph, health, negotiations, observatory, products
from app.core.config import get_settings
from app.core.exceptions import ArthaError
from app.core.logging import configure_logging, get_logger, get_trace_id, reset_trace_id, set_trace_id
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
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    if get_settings().PREWARM_RAG_MODELS:
        threading.Thread(target=_prewarm_rag_models, daemon=True).start()

    logger.info("ARTHA AI API startup complete.")
    yield


def _error_payload(
    *,
    error_code: str,
    message: str,
    details: dict | list | None = None,
) -> dict:
    return {
        "error_code": error_code,
        "message": message,
        "detail": message,
        "trace_id": get_trace_id(),
        "details": details or {},
    }


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.2.0",
        description="ARTHA AI — Evidence-Grounded Multi-Agent Strategic Negotiation Platform",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def attach_trace_id(request: Request, call_next):
        incoming = request.headers.get("X-Trace-Id", "").strip()
        trace_id = incoming[:64] if incoming else uuid.uuid4().hex[:16]
        token = set_trace_id(trace_id)
        try:
            response = await call_next(request)
            response.headers["X-Trace-Id"] = trace_id
            if request.url.path.startswith("/api/auth/") or "authorization" in request.headers:
                response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            reset_trace_id(token)

    @app.exception_handler(ArthaError)
    async def handle_artha_error(_request: Request, exc: ArthaError) -> JSONResponse:
        logger.warning("Domain error [%s]: %s", exc.error_code, exc.message)
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                error_code=exc.error_code,
                message=exc.message,
                details=exc.details,
            ),
            headers={"X-Trace-Id": get_trace_id()},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_payload(
                error_code="REQUEST_VALIDATION_ERROR",
                message="Invalid request payload.",
                details={} if _request.url.path.startswith("/api/auth/") else {"errors": jsonable_encoder(exc.errors())},
            ),
            headers={"X-Trace-Id": get_trace_id()},
        )

    @app.exception_handler(HTTPException)
    async def handle_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        msg = exc.detail if isinstance(exc.detail, str) else "HTTP request error."
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                error_code=f"HTTP_{exc.status_code}",
                message=msg,
                details={} if isinstance(exc.detail, str) else {"detail": exc.detail},
            ),
            headers={**(exc.headers or {}), "X-Trace-Id": get_trace_id()},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                error_code="INTERNAL_SERVER_ERROR",
                message="An unexpected server error occurred.",
            ),
            headers={"X-Trace-Id": get_trace_id()},
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(products.router, prefix="/api")
    app.include_router(negotiations.router, prefix="/api")
    app.include_router(graph.router, prefix="/api")
    app.include_router(observatory.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")

    return app


app = create_app()
