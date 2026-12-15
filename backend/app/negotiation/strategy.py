"""Baseline negotiation strategies, action types, and turn decision structures."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class NegotiationAction(str, Enum):
    """Discrete negotiation actions shared across rule-based, GT, and RL policies."""

    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    COUNTER_HIGH = "COUNTER_HIGH"
    COUNTER_MEDIUM = "COUNTER_MEDIUM"
    COUNTER_LOW = "COUNTER_LOW"
    MAKE_CONCESSION = "MAKE_CONCESSION"


@dataclass
class StrategicProposal:
    """Raw action proposal emitted by a rule-based, Game Theory, or RL policy."""

    action: NegotiationAction
    proposed_price: Optional[float] = None
    rationale: str = ""
    confidence: float = 0.5
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ValidatedDecision:
    """Financial decision verified by DecisionValidator prior to response generation."""

    action: NegotiationAction
    final_price: float
    session_status: str  # ACTIVE | ACCEPTED | FAILED
    rationale: str
    was_overridden: bool = False
    override_reason: Optional[str] = None


@dataclass
class TurnResult:
    """Complete result of one buyer-seller negotiation turn."""

    session_id: str
    round_number: int
    status: str
    buyer_offer: Optional[float]
    seller_action: str
    seller_price: float
    agreed_price: Optional[float]
    seller_message: str
    rationale: str
    retrieved_doc_refs: List[Dict[str, Any]] = field(default_factory=list)
    decision_trace: Dict[str, Any] = field(default_factory=dict)
    trace_id: str = "-"
    response_source: str = "deterministic_fallback"
    fallback_used: bool = True


class FixedPriceStrategy:
    """Non-negotiating baseline seller that only accepts offers >= list asking price."""

    name = "fixed_price"

    def propose(
        self,
        *,
        current_seller_price: float,
        buyer_offer: Optional[float],
        min_acceptable_price: float,
        target_price: float,
        current_round: int,
        max_rounds: int,
    ) -> StrategicProposal:
        if buyer_offer is not None and buyer_offer >= current_seller_price:
            return StrategicProposal(
                action=NegotiationAction.ACCEPT,
                proposed_price=buyer_offer,
                rationale="Buyer met fixed asking price.",
                confidence=1.0,
            )
        return StrategicProposal(
            action=NegotiationAction.REJECT,
            proposed_price=current_seller_price,
            rationale="Fixed-price policy maintains list asking price.",
            confidence=1.0,
        )


class RuleBasedNegotiationStrategy:
    """Deterministic rule-based seller using round progress and offer proximity."""

    name = "rule_based"

    def propose(
        self,
        *,
        current_seller_price: float,
        buyer_offer: Optional[float],
        min_acceptable_price: float,
        target_price: float,
        current_round: int,
        max_rounds: int,
    ) -> StrategicProposal:
        if buyer_offer is None:
            return StrategicProposal(
                action=NegotiationAction.COUNTER_HIGH,
                proposed_price=current_seller_price,
                rationale="No numerical buyer offer supplied; anchoring at current asking price.",
                confidence=0.7,
            )

        if buyer_offer >= current_seller_price:
            return StrategicProposal(
                action=NegotiationAction.ACCEPT,
                proposed_price=buyer_offer,
                rationale="Buyer offer meets or exceeds current seller price.",
                confidence=1.0,
            )

        if buyer_offer >= target_price and current_round >= 2:
            return StrategicProposal(
                action=NegotiationAction.ACCEPT,
                proposed_price=buyer_offer,
                rationale="Buyer offer reached seller target price.",
                confidence=0.95,
            )

        if buyer_offer >= min_acceptable_price and current_round >= max_rounds:
            return StrategicProposal(
                action=NegotiationAction.ACCEPT,
                proposed_price=buyer_offer,
                rationale="Final round reached with offer above reservation floor.",
                confidence=0.9,
            )

        if buyer_offer < min_acceptable_price * 0.65:
            return StrategicProposal(
                action=NegotiationAction.REJECT,
                proposed_price=current_seller_price,
                rationale="Lowball offer far below acceptable threshold; holding firm.",
                confidence=0.85,
            )

        gap_ratio = (current_seller_price - buyer_offer) / max(current_seller_price, 1.0)
        progress = current_round / max(max_rounds, 1)

        if gap_ratio <= 0.08 and buyer_offer >= min_acceptable_price:
            return StrategicProposal(
                action=NegotiationAction.MAKE_CONCESSION,
                rationale="Offer is close to current ask; offering strategic final concession.",
                confidence=0.85,
            )
        if progress >= 0.65:
            return StrategicProposal(
                action=NegotiationAction.COUNTER_LOW,
                rationale="Late-stage negotiation; accelerating concession toward ZOPA.",
                confidence=0.8,
            )
        if progress >= 0.35:
            return StrategicProposal(
                action=NegotiationAction.COUNTER_MEDIUM,
                rationale="Mid-stage negotiation; balanced counteroffer.",
                confidence=0.8,
            )
        return StrategicProposal(
            action=NegotiationAction.COUNTER_HIGH,
            rationale="Early-stage negotiation; small measured concession.",
            confidence=0.8,
        )
