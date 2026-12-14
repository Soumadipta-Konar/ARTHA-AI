"""Application configuration management via Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Central configuration loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "BLACK MARKET AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security
    ADMIN_API_KEY: str = "change-me-admin-secret-key"

    # Database (SQLite dev default; PostgreSQL + pgvector production target)
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'black_market_dev.db').as_posix()}"

    # Gemini LLM
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # Hybrid RAG
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = Field(default=384, ge=1)
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    RAG_RRF_K: int = Field(default=60, ge=1)
    RAG_TOP_K_DENSE: int = Field(default=10, ge=1)
    RAG_TOP_K_SPARSE: int = Field(default=10, ge=1)
    RAG_TOP_K_RERANK: int = Field(default=5, ge=1)
    PREWARM_RAG_MODELS: bool = False

    # Reinforcement Learning
    RL_POLICY_PATH: str = str(BASE_DIR / "backend" / "data" / "models" / "q_policy.json")

    @property
    def is_postgres(self) -> bool:
        """Return True when configured database backend is PostgreSQL."""
        return self.DATABASE_URL.lower().startswith("postgresql")

    @property
    def is_sqlite(self) -> bool:
        """Return True when configured database backend is SQLite."""
        return self.DATABASE_URL.lower().startswith("sqlite")

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
