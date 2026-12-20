"""Persistent session strategic memory and consent-gated long-term memory boundary."""

import re
from typing import Any, Dict, List, Literal, Optional, Sequence

from pydantic import BaseModel, Field

from app.core.currency import format_inr

TacticalPosture = Literal[
    "ANCHOR_FIRM",
    "EVIDENCE_DEFENSE",
    "CONTROLLED_CONCESSION",
    "CREDIBLE_REFUSAL",
    "WALKAWAY_WARNING",
    "CLOSE_DEAL",
]

OBJECTION_PATTERNS = {
    "price_too_high": re.compile(r"\b(?:expensive|overpriced|too\s+high|too\s+much|steep|costly)\b", re.I),
    "competitor_cheaper": re.compile(r"\b(?:cheaper|competitor|rival|other\s+seller|elsewhere|better\s+deal)\b", re.I),
    "budget_constraint": re.compile(r"\b(?:budget|afford|cap|limit|max\s+i\s+can)\b", re.I),
    "warranty_concern": re.compile(r"\b(?:warranty|guarantee|defect|broken|replace|replacement)\b", re.I),
    "spec_verification": re.compile(r"\b(?:spec|specs|bandwidth|latency|qubits?|battery|proof|verify)\b", re.I),
}


class ObservedSessionFacts(BaseModel):
    """Strictly observed facts from buyer and seller turns (never speculative)."""

    buyer_offer_history: List[Dict[str, Any]] = Field(default_factory=list)
    offer_trend: Literal["initial", "rising", "stagnant", "falling"] = "initial"
    rejection_history: List[Dict[str, Any]] = Field(default_factory=list)
    explicitly_stated_budget: Optional[float] = None
    buyer_objections: List[str] = Field(default_factory=list)
    previously_presented_evidence: List[str] = Field(default_factory=list)
    negotiation_commitments: List[str] = Field(default_factory=list)


class InferredBuyerHypotheses(BaseModel):
    """Uncertain model-derived behavioral hypotheses (kept separate from observed facts)."""

    est_buyer_wtp: Optional[float] = None
    est_buyer_desperation: float = 0.3
    confidence_in_inferred_behavior: float = 0.35
    uncertain_signals: List[str] = Field(default_factory=list)


class StrategicMemoryState(BaseModel):
    """Structured per-session memory persisted across negotiation rounds."""

    memory_scope: Literal["anonymous_session_only", "consented_identity_scoped"] = "anonymous_session_only"
    observed_facts: ObservedSessionFacts = Field(default_factory=ObservedSessionFacts)
    inferred_hypotheses: InferredBuyerHypotheses = Field(default_factory=InferredBuyerHypotheses)
    current_tactical_posture: TacticalPosture = "ANCHOR_FIRM"
    strategy_changes: List[Dict[str, Any]] = Field(default_factory=list)
    opportunity_cost_estimate: float = 0.0


def can_access_long_term_memory(
    *,
    buyer_identity_verified: bool,
    memory_consent_granted: bool,
) -> bool:
    """Enforce strict identity + explicit consent requirement for cross-session memory."""
    return bool(buyer_identity_verified and memory_consent_granted)


def load_strategic_memory(
    raw_memory: Optional[Dict[str, Any]],
    *,
    buyer_identity_verified: bool = False,
    memory_consent_granted: bool = False,
) -> StrategicMemoryState:
    """Hydrate validated StrategicMemoryState from persisted session JSON."""
    scope: Literal["anonymous_session_only", "consented_identity_scoped"] = (
        "consented_identity_scoped"
        if can_access_long_term_memory(
            buyer_identity_verified=buyer_identity_verified,
            memory_consent_granted=memory_consent_granted,
        )
        else "anonymous_session_only"
    )
    if not raw_memory:
        return StrategicMemoryState(memory_scope=scope)
    try:
        loaded = StrategicMemoryState.model_validate(raw_memory)
        loaded.memory_scope = scope
        return loaded
    except Exception:  # noqa: BLE001
        return StrategicMemoryState(memory_scope=scope)


def extract_buyer_objections(buyer_message: str) -> List[str]:
    """Detect structured objection categories from buyer text."""
    text = buyer_message or ""
    found = [label for label, pat in OBJECTION_PATTERNS.items() if pat.search(text)]
    return sorted(found)


def compute_offer_trend(offer_history: List[Dict[str, Any]]) -> Literal["initial", "rising", "stagnant", "falling"]:
    """Compute buyer offer trajectory strictly from observed numerical offers."""
    amounts = [float(item["amount"]) for item in offer_history if item.get("amount") is not None]
    if len(amounts) <= 1:
        return "initial"
    delta = amounts[-1] - amounts[-2]
    if delta > 1.0:
        return "rising"
    if delta < -1.0:
        return "falling"
    return "stagnant"


def update_strategic_memory(
    *,
    prev_memory: StrategicMemoryState,
    round_number: int,
    buyer_message: str,
    buyer_offer: Optional[float],
    budget_cap_detected: Optional[float],
    est_wtp: Optional[float],
    desperation: float,
    wtp_confidence: float,
    uncertain_signals: Sequence[str],
    seller_action: str,
    seller_price: float,
    session_status: str,
    new_posture: TacticalPosture,
    posture_reason: str,
    retrieved_doc_refs: Sequence[Dict[str, Any]],
    opportunity_cost: float,
) -> StrategicMemoryState:
    """Produce updated StrategicMemoryState cleanly separating facts from hypotheses."""
    facts = prev_memory.observed_facts.model_copy(deep=True)

    if buyer_offer is not None:
        facts.buyer_offer_history.append(
            {"round": round_number, "amount": round(float(buyer_offer), 2)}
        )
    facts.offer_trend = compute_offer_trend(facts.buyer_offer_history)

    if seller_action == "REJECT":
        facts.rejection_history.append(
            {
                "round": round_number,
                "rejected_offer": round(float(buyer_offer), 2) if buyer_offer is not None else None,
                "held_price": round(float(seller_price), 2),
            }
        )

    if budget_cap_detected is not None:
        facts.explicitly_stated_budget = round(float(budget_cap_detected), 2)

    for obj in extract_buyer_objections(buyer_message):
        if obj not in facts.buyer_objections:
            facts.buyer_objections.append(obj)

    for ref in retrieved_doc_refs:
        ev_key = str(ref.get("chunk_id") or f"{ref.get('doc_key')}:{ref.get('section')}")
        if ev_key and ev_key not in facts.previously_presented_evidence:
            facts.previously_presented_evidence.append(ev_key)

    if session_status == "ACCEPTED":
        facts.negotiation_commitments.append(
            f"Round {round_number}: Agreement locked at {format_inr(seller_price)}"
        )
    elif seller_action != "REJECT":
        facts.negotiation_commitments.append(
            f"Round {round_number}: Seller counteroffer valid at {format_inr(seller_price)}"
        )
    # Keep commitments bounded to last 10 entries
    facts.negotiation_commitments = facts.negotiation_commitments[-10:]

    strategy_changes = list(prev_memory.strategy_changes)
    if new_posture != prev_memory.current_tactical_posture or not strategy_changes:
        strategy_changes.append(
            {
                "round": round_number,
                "from_posture": prev_memory.current_tactical_posture if strategy_changes else None,
                "to_posture": new_posture,
                "reason": posture_reason,
            }
        )

    hypotheses = InferredBuyerHypotheses(
        est_buyer_wtp=round(float(est_wtp), 2) if est_wtp is not None else None,
        est_buyer_desperation=round(float(desperation), 4),
        confidence_in_inferred_behavior=round(float(wtp_confidence), 2),
        uncertain_signals=list(dict.fromkeys(uncertain_signals)),
    )

    return StrategicMemoryState(
        memory_scope=prev_memory.memory_scope,
        observed_facts=facts,
        inferred_hypotheses=hypotheses,
        current_tactical_posture=new_posture,
        strategy_changes=strategy_changes[-10:],
        opportunity_cost_estimate=round(float(opportunity_cost), 2),
    )
