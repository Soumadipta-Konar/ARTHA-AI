"""SQLAlchemy database engine, session management, and schema initialization."""

from typing import Generator, Optional

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite or PostgreSQL."""
    is_sqlite = database_url.lower().startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}

    eng = create_engine(
        database_url,
        connect_args=connect_args,
        hide_parameters=True,
        pool_pre_ping=not is_sqlite,
        future=True,
    )

    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return eng


_settings = get_settings()
engine = build_engine(_settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


def init_db(target_engine: Optional[Engine] = None) -> None:
    """Create database tables and PostgreSQL pgvector/FTS extensions & indexes."""
    # Import models so metadata registers all tables before create_all.
    from app.database import models  # noqa: F401

    eng = target_engine or engine
    dialect_name = eng.dialect.name.lower()

    if dialect_name == "postgresql":
        with eng.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

    Base.metadata.create_all(bind=eng)

    if dialect_name == "sqlite":
        with eng.begin() as conn:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(negotiation_sessions)")).fetchall()
            }
            if cols and "version" not in cols:
                conn.execute(
                    text("ALTER TABLE negotiation_sessions ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
                )
            if cols and "buyer_identity_verified" not in cols:
                conn.execute(
                    text("ALTER TABLE negotiation_sessions ADD COLUMN buyer_identity_verified BOOLEAN NOT NULL DEFAULT 0")
                )
            if cols and "memory_consent_granted" not in cols:
                conn.execute(
                    text("ALTER TABLE negotiation_sessions ADD COLUMN memory_consent_granted BOOLEAN NOT NULL DEFAULT 0")
                )
            if cols and "strategic_memory" not in cols:
                conn.execute(
                    text("ALTER TABLE negotiation_sessions ADD COLUMN strategic_memory JSON NOT NULL DEFAULT '{}'")
                )

    if dialect_name == "postgresql":
        with eng.begin() as conn:
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_document_chunks_search_vector "
                    "ON document_chunks USING gin (search_vector)"
                )
            )
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_vector_embeddings_hnsw "
                    "ON vector_embeddings USING hnsw (embedding vector_cosine_ops)"
                )
            )

    logger.info("Database initialized (dialect=%s)", dialect_name)


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy session for FastAPI endpoints."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
