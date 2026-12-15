"""Pydantic schemas for negotiation lifecycle, history, and analytics."""

from datetime import datetime
import math
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

StrategyType = Literal["agentic", "hybrid", "rl", "game_theory", "rule_based", "fixed_price"]


class StartNegotiationRequest(BaseModel):
    """Input payload to start a new negotiation session."""

    product_id: UUID
    strategy: StrategyType = "hybrid"


class SubmitOfferRequest(BaseModel):
    """Input payload for a buyer turn (message and/or numerical offer)."""

    message: str = Field(..., min_length=1, max_length=2000)
    offer_amount: Optional[float] = Field(default=None, gt=0, le=10_000_000)
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=128)

    @field_validator("message")
    @classmethod
    def _strip_non_empty_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be blank whitespace.")
        return cleaned

    @field_validator("offer_amount")
    @classmethod
    def _finite_offer(cls, value: Optional[float]) -> Optional[float]:
        if value is not None and not math.isfinite(value):
            raise ValueError("Offer amount must be finite.")
        return value


class NegotiationSessionResponse(BaseModel):
    """Sanitized negotiation session state exposed to buyers."""

    session_id: UUID
    product_id: UUID
    product_sku: str
    product_name: str
    status: str
    active_strategy: str
    current_round: int
    max_rounds: int
    initial_asking_price: float
    current_seller_price: float
    current_buyer_offer: Optional[float] = None
    agreed_price: Optional[float] = None
    est_buyer_wtp: Optional[float] = None
    est_buyer_desperation: float
    created_at: datetime
    updated_at: datetime


class TurnOfferResponse(BaseModel):
    """Response returned after executing one negotiation turn."""

    session_id: UUID
    round_number: int
    status: str
    buyer_offer: Optional[float] = None
    seller_action: str
    seller_price: float
    agreed_price: Optional[float] = None
    seller_message: str
    rationale: str
    retrieved_doc_refs: List[Dict[str, Any]] = Field(default_factory=list)
    trace_id: str = "-"
    response_source: str = "deterministic_fallback"
    fallback_used: bool = True


class OfferHistoryItem(BaseModel):
    """Single offer or counteroffer event."""

    round_number: int
    actor: str
    amount: Optional[float] = None
    action_taken: str
    created_at: datetime


class MessageHistoryItem(BaseModel):
    """Single chat message with optional public RAG source citations."""

    round_number: int
    sender: str
    content: str
    retrieved_doc_refs: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


class NegotiationHistoryResponse(BaseModel):
    """Full chronological history of offers and messages for a session."""

    session_id: UUID
    status: str
    offers: List[OfferHistoryItem]
    messages: List[MessageHistoryItem]


class PriceProgressionPoint(BaseModel):
    """Chart-ready data point comparing buyer offers vs seller counteroffers per round."""

    round_number: int
    buyer_offer: Optional[float] = None
    seller_price: Optional[float] = None
    seller_action: Optional[str] = None
    nash_price: Optional[float] = None


class NegotiationAnalyticsResponse(BaseModel):
    """Session-level analytics and post-game XAI explanation (secret-free)."""

    session_id: UUID
    product_name: str
    product_sku: str
    status: str
    active_strategy: str
    current_round: int
    max_rounds: int
    initial_asking_price: float
    final_or_current_price: float
    agreed_price: Optional[float] = None
    est_buyer_wtp: Optional[float] = None
    est_buyer_desperation: float
    price_progression: List[PriceProgressionPoint]
    last_decision_trace: Dict[str, Any] = Field(default_factory=dict)
    strategic_memory: Dict[str, Any] = Field(default_factory=dict)
    retrieved_documents: List[Dict[str, Any]] = Field(default_factory=list)


class StrategyComparisonMetric(BaseModel):
    """Aggregate performance metric for a seller strategy or RL benchmark."""

    strategy: str
    sessions_count: int
    accepted_count: int
    success_rate: float
    avg_selling_price: float
    avg_rounds: float
    total_realized_profit: float


class PlatformAnalyticsResponse(BaseModel):
    """Global marketplace negotiation and RL performance summary."""

    total_sessions: int
    accepted_sessions: int
    failed_sessions: int
    active_sessions: int
    transaction_success_rate: float
    total_realized_profit: float
    avg_selling_price: float
    avg_rounds: float
    strategy_breakdown: List[StrategyComparisonMetric]
    rl_training_runs: List[Dict[str, Any]] = Field(default_factory=list)
