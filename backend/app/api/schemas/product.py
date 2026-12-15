"""Pydantic schemas for public product catalog and health endpoints."""

from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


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


class HealthResponse(BaseModel):
    """System readiness report for database, Hybrid RAG, RL policy, and LLM."""

    status: str
    app_name: str
    database_dialect: str
    database_connected: bool
    products_count: int
    rag_chunks_count: int
    rl_policy_trained: bool
    gemini_configured: bool
    neo4j_configured: bool = False
    neo4j_connected: bool = False
    graph_backend: str = "uninitialized"
    note: Optional[str] = None
