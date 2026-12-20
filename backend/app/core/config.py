"""Application configuration management via Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import FrozenSet, List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
BASE_DIR = BACKEND_DIR.parent if (BACKEND_DIR.parent / "backend").is_dir() else BACKEND_DIR
INSECURE_DEFAULT_ADMIN_KEY = "change-me-admin-secret-key"


def resolve_backend_path(raw_path: str) -> str:
    """Resolve relative `backend/data/...` or `data/...` paths across local and Docker `/app`."""
    candidate = Path(raw_path)
    if candidate.is_absolute() or candidate.exists():
        return raw_path
    normalized = raw_path.replace("\\", "/").lstrip("./")
    if normalized.startswith("backend/"):
        return str(BACKEND_DIR / normalized[len("backend/"):])
    return str(BACKEND_DIR / normalized)


class Settings(BaseSettings):
    """Central configuration loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "ARTHA AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security
    ADMIN_API_KEY: str = INSECURE_DEFAULT_ADMIN_KEY
    GOOGLE_CLIENT_ID: str = ""
    DEVELOPER_EMAIL_WHITELIST: str = ""

    # Database (SQLite dev default; PostgreSQL + pgvector production target)
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'black_market_dev.db').as_posix()}"

    # Multi-Provider LLM Routing
    # Runtime queries & negotiation replies: Gemini -> Groq -> Deterministic Fallback
    # Synthetic dataset generation: Adaption Labs -> Gemini -> Groq -> Deterministic Fallback
    LLM_OFFLINE_MODE: bool = False
    LLM_PROVIDER_ORDER: str = "gemini,groq"
    DATASET_LLM_PROVIDER_ORDER: str = "adaption,gemini,groq"
    LLM_TIMEOUT_SECONDS: float = Field(default=15.0, ge=1.0, le=120.0)
    LLM_MAX_RETRIES: int = Field(default=2, ge=0, le=5)

    # Adaption Labs (Synthetic Dataset & Scenario Generation ONLY)
    ADAPTION_API_KEY: str = ""
    ADAPTION_BASE_URL: str = "https://api.prod.adaptionlabs.ai/api/v1"
    ADAPTION_MODEL: str = "qwen3.8-27b"
    ADAPTION_FAST_MODEL: str = "glm-5.3-flash"

    # Gemini LLM (Fallback)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_FAST_MODEL: str = "gemini-2.5-flash"

    # Groq LLM (Fast OpenAI-Compatible Fallback)
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_FAST_MODEL: str = "llama-3.1-8b-instant"

    # In-Process Token Caps per Provider (CreditGuard safety ceiling, in token units)
    BUDGET_ADAPTION: int = Field(default=50000, ge=0)
    BUDGET_GEMINI: int = Field(default=100000, ge=0)
    BUDGET_GROQ: int = Field(default=100000, ge=0)

    # Multi-Agent Orchestration (LangGraph)
    AGENT_MAX_ITERATIONS: int = Field(default=3, ge=1, le=6)
    AGENT_TURN_TIMEOUT_SECONDS: float = Field(default=12.0, ge=1.0, le=120.0)
    AGENT_MAX_RETRIEVAL_ATTEMPTS: int = Field(default=2, ge=1, le=4)

    # Knowledge Graph / Neo4j AuraDB
    NEO4J_URI: str = ""
    NEO4J_USERNAME: str = "neo4j"
    NEO4J_PASSWORD: str = ""
    NEO4J_DATABASE: str = "neo4j"
    GRAPH_QUERY_TIMEOUT_SECONDS: float = Field(default=3.0, ge=0.5, le=30.0)
    GRAPH_SNAPSHOT_PATH: str = str(BACKEND_DIR / "data" / "models" / "graph_snapshot.json")

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        self.GRAPH_SNAPSHOT_PATH = resolve_backend_path(self.GRAPH_SNAPSHOT_PATH)
        self.RL_POLICY_PATH = resolve_backend_path(self.RL_POLICY_PATH)
        if self.APP_ENV.lower() == "production":
            if not self.ADMIN_API_KEY or self.ADMIN_API_KEY == INSECURE_DEFAULT_ADMIN_KEY:
                raise ValueError(
                    "Production environment requires a non-default ADMIN_API_KEY."
                )
            if self.is_postgres and "blackmarket_secret" in self.DATABASE_URL:
                raise ValueError(
                    "Production PostgreSQL DATABASE_URL must not use the default development password."
                )
        return self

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
    RL_POLICY_PATH: str = str(BACKEND_DIR / "data" / "models" / "q_policy.json")

    # Commercial Policy Defaults (per-SKU SellerConfiguration takes precedence)
    DEFAULT_FLOOR_RATIO: float = Field(default=0.85, gt=0.0, lt=1.0)
    DEFAULT_TARGET_RATIO: float = Field(default=0.95, gt=0.0, lt=1.5)

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.APP_ENV.strip().lower() == "production"

    @property
    def google_client_id_clean(self) -> str:
        """Return normalized Google OAuth Client ID stripped of whitespace and accidental quotes."""
        return self.GOOGLE_CLIENT_ID.strip().strip('"').strip("'")

    @property
    def developer_email_whitelist_set(self) -> FrozenSet[str]:
        """Parse comma-separated normalized developer Google emails (empty denies all)."""
        cleaned = self.DEVELOPER_EMAIL_WHITELIST.strip().strip('"').strip("'")
        return frozenset(
            email.strip().strip('"').strip("'").lower()
            for email in cleaned.split(",")
            if email.strip().strip('"').strip("'")
        )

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
        """Parse comma-separated CORS origins and strip trailing slashes."""
        return [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip().rstrip("/")
        ]

    @property
    def llm_provider_order_list(self) -> List[str]:
        """Parse comma-separated runtime query LLM provider order into a clean list."""
        return [
            provider.strip().lower()
            for provider in self.LLM_PROVIDER_ORDER.split(",")
            if provider.strip()
        ]

    @property
    def dataset_llm_provider_order_list(self) -> List[str]:
        """Parse comma-separated synthetic dataset LLM provider order into a clean list."""
        return [
            provider.strip().lower()
            for provider in self.DATASET_LLM_PROVIDER_ORDER.split(",")
            if provider.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
