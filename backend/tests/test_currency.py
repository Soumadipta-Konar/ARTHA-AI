from app.agents.buyer_analyzer import BuyerAnalyzer
from app.agents.response_generator import ResponseGenerator
from app.core.currency import format_inr
from app.negotiation.strategy import NegotiationAction, ValidatedDecision


def test_indian_grouping_and_budget():
    assert format_inr(-12345678.5) == "-₹1,23,45,678.50"
    analysis = BuyerAnalyzer().analyze(
        buyer_message="My budget is ₹1,23,456.50", buyer_offer=None, offer_history=[],
        initial_asking_price=150000, min_acceptable_price=110000, current_round=1, max_rounds=8,
    )
    assert analysis.budget_cap_detected == 123456.5


def test_locked_rupee_quote():
    decision = ValidatedDecision(
        action=NegotiationAction.COUNTER_MEDIUM, final_price=123456.5,
        session_status="ACTIVE", rationale="Locked counteroffer.",
    )

    def audit(reply):
        return ResponseGenerator._validate_and_normalize_reply(
            raw_reply=reply, decision=decision, buyer_offer=100000,
        )

    assert audit("INR 123456.50") == "₹1,23,456.50"
    assert audit("₹1,00,000 is low. ₹1,23,456.50") == "₹1,00,000.00 is low. ₹1,23,456.50"
    assert audit("₹1,23,456.50 or ₹1,23,456.49") is None
    assert audit("₹1,23,456.50 or $1") is None
