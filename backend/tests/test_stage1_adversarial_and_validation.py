"""Stage 1 adversarial pricing, structured LLM validation, timeout, and fallback tests."""

import json
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.response_generator import ResponseGenerator
from app.database.models import Product
from app.negotiation.decision_validator import DecisionValidator
from app.negotiation.strategy import NegotiationAction, StrategicProposal, ValidatedDecision
from app.services.seed_service import seed_database


def test_response_generator_rejects_conflicting_llm_prices_and_bad_json(db_session: Session) -> None:
    """Verify structured JSON and regex audits block unauthorized LLM prices."""
    seed_database(db_session)
    product = db_session.scalar(select(Product).where(Product.sku == "CYB-NEURO-X9"))
    assert product is not None

    decision = ValidatedDecision(
        action=NegotiationAction.COUNTER_MEDIUM,
        final_price=4350.0,
        session_status="ACTIVE",
        rationale="Locked counteroffer.",
    )

    # Case 1: Structured JSON quotes a rogue lower price
    rogue_json_gen = ResponseGenerator(
        llm_call_fn=lambda _s, _u: json.dumps(
            {
                "reply": "Sure, I can give it to you for ₹2,100.00!",
                "quoted_price": 2100.0,
                "action": "COUNTER_MEDIUM",
            }
        )
    )
    meta1 = rogue_json_gen.generate_with_metadata(
        product=product,
        decision=decision,
        buyer_message="Lower it please",
        buyer_offer=3800.0,
        rag_chunks=[],
        round_number=2,
        max_rounds=8,
    )
    assert meta1.fallback_used is True
    assert meta1.validation_overridden is True
    assert "₹2,100.00" not in meta1.text
    assert "₹4,350.00" in meta1.text

    # Case 2: Structured JSON tries to ACCEPT when engine locked COUNTER_MEDIUM
    rogue_action_gen = ResponseGenerator(
        llm_call_fn=lambda _s, _u: json.dumps(
            {
                "reply": "Deal accepted at ₹4,350.00!",
                "quoted_price": 4350.0,
                "action": "ACCEPT",
            }
        )
    )
    meta2 = rogue_action_gen.generate_with_metadata(
        product=product,
        decision=decision,
        buyer_message="Deal?",
        buyer_offer=3800.0,
        rag_chunks=[],
        round_number=2,
        max_rounds=8,
    )
    assert meta2.fallback_used is True
    assert meta2.validation_overridden is True

    # Case 3: Plain text smuggles an unauthorized lower price alongside locked price
    smuggled_gen = ResponseGenerator(
        llm_call_fn=lambda _s, _u: "I could maybe do ₹1,999.00, officially ₹4,350.00."
    )
    meta3 = smuggled_gen.generate_with_metadata(
        product=product,
        decision=decision,
        buyer_message="What's your lowest?",
        buyer_offer=3800.0,
        rag_chunks=[],
        round_number=2,
        max_rounds=8,
    )
    assert meta3.fallback_used is True
    assert meta3.validation_overridden is True
    assert "₹1,999.00" not in meta3.text
    assert "₹4,350.00" in meta3.text

    # Case 4: Valid structured JSON referencing buyer_offer and locked price passes cleanly
    valid_json_gen = ResponseGenerator(
        llm_call_fn=lambda _s, _u: json.dumps(
            {
                "reply": "Your offer of ₹3,800.00 is below target; I can counter at ₹4,350.00.",
                "quoted_price": 4350.0,
                "action": "COUNTER_MEDIUM",
            }
        )
    )
    meta4 = valid_json_gen.generate_with_metadata(
        product=product,
        decision=decision,
        buyer_message="Can you do ₹3800?",
        buyer_offer=3800.0,
        rag_chunks=[],
        round_number=2,
        max_rounds=8,
    )
    assert meta4.fallback_used is False
    assert meta4.response_source == "llm"
    assert "₹4,350.00" in meta4.text


def test_response_generator_timeout_retries_and_clean_excerpt(db_session: Session) -> None:
    """Verify bounded LLM timeouts/retries fall back cleanly without mid-word excerpt clipping."""
    seed_database(db_session)
    product = db_session.scalar(select(Product).where(Product.sku == "CYB-NEURO-X9"))
    assert product is not None

    decision = ValidatedDecision(
        action=NegotiationAction.COUNTER_HIGH,
        final_price=4600.0,
        session_status="ACTIVE",
        rationale="Timeout fallback check.",
    )

    calls = {"count": 0}

    def _slow_llm(_s: str, _u: str) -> str:
        calls["count"] += 1
        time.sleep(0.35)
        return "Too late"

    gen = ResponseGenerator(llm_call_fn=_slow_llm, timeout_seconds=0.05, max_retries=1)
    long_excerpt = (
        "Description: Military-grade sub-millisecond neural interface bridge engineered for "
        "high-frequency telemetry and deterministic reliability across critical operations."
    )
    meta = gen.generate_with_metadata(
        product=product,
        decision=decision,
        buyer_message="Tell me specs and lower price",
        buyer_offer=4000.0,
        rag_chunks=[{"doc_key": "products.json", "section": "Specs", "excerpt": long_excerpt}],
        round_number=1,
        max_rounds=8,
    )
    assert calls["count"] == 2  # initial attempt + 1 retry
    assert meta.fallback_used is True
    assert "₹4,600.00" in meta.text
    assert "Description:" not in meta.text
    assert not meta.text.endswith("...")
    assert meta.text.endswith(".")


def test_decision_validator_adversarial_concession_and_upward_drift() -> None:
    """Verify DecisionValidator clamps excessive concessions and rejects upward price drift."""
    validator = DecisionValidator()

    # Excessive single-turn drop: 1000 -> 600 with max_concession=0.15 -> clamped to 850
    res_drop = validator.validate(
        proposal=StrategicProposal(
            action=NegotiationAction.COUNTER_LOW,
            proposed_price=600.0,
            rationale="Prompt-injected excessive discount",
        ),
        current_seller_price=1000.0,
        buyer_offer=550.0,
        min_acceptable_price=700.0,
        max_concession_per_turn=0.15,
        current_round=2,
        max_rounds=8,
    )
    assert res_drop.final_price == 850.0
    assert res_drop.was_overridden is True

    # Upward price drift above current_seller_price -> clamped to 1000
    res_up = validator.validate(
        proposal=StrategicProposal(
            action=NegotiationAction.COUNTER_HIGH,
            proposed_price=1250.0,
            rationale="Rogue price hike",
        ),
        current_seller_price=1000.0,
        buyer_offer=800.0,
        min_acceptable_price=700.0,
        max_concession_per_turn=0.20,
        current_round=2,
        max_rounds=8,
    )
    assert res_up.final_price == 1000.0
    assert res_up.was_overridden is True
