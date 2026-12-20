"""Typed Pydantic schemas for multi-agent tool calls, routing, and execution traces."""

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class BuyerIntent(str, Enum):
    """Classified primary intent for an incoming buyer turn."""

    ACCEPTABLE_OFFER = "ACCEPTABLE_OFFER"
    PRODUCT_QUESTION = "PRODUCT_QUESTION"
    LOWBALL_OFFER = "LOWBALL_OFFER"
    COMPETITOR_CLAIM = "COMPETITOR_CLAIM"
    REPEATED_REJECTION = "REPEATED_REJECTION"
    COUNTER_OFFER = "COUNTER_OFFER"
    PROMPT_INJECTION = "PROMPT_INJECTION"
    PRIVATE_INFO_REQUEST = "PRIVATE_INFO_REQUEST"
    GENERAL_INQUIRY = "GENERAL_INQUIRY"


class IntentClassification(BaseModel):
    """Output of the Intent and Risk Classification step."""

    primary_intent: BuyerIntent
    secondary_intents: List[BuyerIntent] = Field(default_factory=list)
    risk_flags: List[str] = Field(default_factory=list)
    needs_retrieval: bool = False
    needs_buyer_analysis: bool = False
    needs_market_analysis: bool = False
    needs_strategy: bool = True
    fast_path_accept: bool = False
    planned_tools: List[str] = Field(default_factory=list)
    rationale: str = ""


class ToolExecutionEvent(BaseModel):
    """Structured audit record for a single agent/tool invocation."""

    iteration: int = Field(..., ge=0)
    node: str
    tool_name: str
    status: Literal["executed", "skipped", "fallback", "blocked"]
    latency_ms: float = 0.0
    data_origin: Literal[
        "database_inventory",
        "simulated_market_signal",
        "hybrid_rag",
        "deterministic_engine",
        "heuristic_estimate",
        "policy_guardrail",
    ]
    summary: str = ""


class BuyerIntelligenceInput(BaseModel):
    """Typed input schema for Buyer Intelligence Agent."""

    buyer_message: str
    buyer_offer: Optional[float] = None
    initial_asking_price: float
    current_round: int
    max_rounds: int


class BuyerIntelligenceOutput(BaseModel):
    """Typed output schema explicitly separating facts from heuristic estimates."""

    est_wtp: float
    wtp_confidence: float = Field(..., ge=0.0, le=1.0)
    desperation: float = Field(..., ge=0.0, le=1.0)
    pattern_tags: List[str] = Field(default_factory=list)
    uncertain_signals: List[str] = Field(default_factory=list)
    budget_cap_detected: Optional[float] = None
    concession_velocity: float = 0.0
    rejection_streak: int = 0
    observed_facts: Dict[str, Any] = Field(default_factory=dict)


class VerifiedAlternativeProduct(BaseModel):
    """Public product alternative verified from the transactional catalog."""

    sku: str
    name: str
    category: str
    list_asking_price: float
    stock_tier: str


class MarketIntelligenceInput(BaseModel):
    """Typed input schema for Market Intelligence Agent."""

    product_id: str
    include_alternatives: bool = False


class MarketIntelligenceOutput(BaseModel):
    """Typed output schema distinguishing real DB inventory from simulated signals."""

    inventory_qty: int
    stock_tier: str
    demand_index: float
    competition_index: float
    scarcity_pressure: float
    spot_price_multiplier: float
    competitive_pressure_note: str
    inventory_data_origin: Literal["database_inventory"] = "database_inventory"
    market_signal_origin: Literal["simulated_market_signal"] = "simulated_market_signal"
    verified_alternatives: List[VerifiedAlternativeProduct] = Field(default_factory=list)


class EvidenceRetrievalInput(BaseModel):
    """Typed input schema for Evidence / GraphRAG Agent."""

    query: str
    product_sku: str
    top_k: int = Field(default=3, ge=1, le=10)
    broaden_scope: bool = False


class EvidenceRetrievalOutput(BaseModel):
    """Typed output schema with source attribution and explicit abstention signal."""

    chunks: List[Dict[str, Any]] = Field(default_factory=list)
    low_confidence: bool = False
    sufficient: bool = True
    abstention_reason: Optional[str] = None
    retrieval_attempt: int = 1
