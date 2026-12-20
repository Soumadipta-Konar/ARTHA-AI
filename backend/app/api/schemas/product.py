"""Pydantic schemas for public product catalog and health endpoints."""

from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProductPublicResponse(BaseModel):
    """Buyer-facing product payload strictly excluding confidential seller thresholds."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sku: str
    name: str
    category: str
    specifications: Dict[str, Any]
    base_market_price: float
    list_asking_price: float
    description: str
    stock_tier: str
    demand_index: float
    competition_index: float


class PublicHealthResponse(BaseModel):
    """Minimal unauthenticated liveness status (no internal infrastructure details)."""

    status: str
    app_name: str
    database_connected: bool
    products_count: int


class HealthResponse(BaseModel):
    """Detailed system readiness report for verified developers."""

    status: str
    app_name: str
    database_dialect: str
    database_connected: bool
    products_count: int
    rag_chunks_count: int
    rl_policy_trained: bool
    gemini_configured: bool
    adaption_configured: bool = False
    groq_configured: bool = False
    llm_offline_mode: bool = False
    active_llm_providers: List[str] = Field(default_factory=list)
    dataset_llm_providers: List[str] = Field(default_factory=list)
    neo4j_configured: bool = False
    neo4j_connected: bool = False
    graph_backend: str = "uninitialized"
    note: Optional[str] = None
