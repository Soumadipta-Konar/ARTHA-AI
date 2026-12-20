"""Unit and lifecycle tests for the basic negotiation engine and financial guardrails."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import NegotiationMessage, Offer, Product
from app.negotiation.decision_validator import DecisionValidator
from app.negotiation.negotiation_engine import NegotiationEngine
from app.negotiation.pricing import (
    calculate_profit_margin,
    calculate_profit_ratio,
    compute_counter_price,
)
from app.negotiation.strategy import NegotiationAction, StrategicProposal
from app.services.seed_service import seed_database


def test_pricing_bounds_and_profit_metrics() -> None:
    """Verify counteroffers respect floor price and max_concession_per_turn."""
    price = compute_counter_price(
        action=NegotiationAction.COUNTER_LOW,
        current_seller_price=1000.0,
        buyer_offer=500.0,
        min_acceptable_price=800.0,
        max_concession_per_turn=0.10,
    )
    # Max 10% drop from 1000 -> 900.00
    assert price == 900.0

    floor_clamped = compute_counter_price(
        action=NegotiationAction.MAKE_CONCESSION,
        current_seller_price=820.0,
        buyer_offer=600.0,
        min_acceptable_price=800.0,
        max_concession_per_turn=0.50,
    )
    assert floor_clamped >= 800.0

    assert calculate_profit_margin(950.0, 700.0) == 250.0
    assert calculate_profit_ratio(900.0, 800.0, 1000.0) == 0.5


def test_decision_validator_blocks_accept_below_floor() -> None:
    """Verify DecisionValidator overrides any ACCEPT proposal below min_acceptable_price."""
    validator = DecisionValidator()
    proposal = StrategicProposal(
        action=NegotiationAction.ACCEPT,
        proposed_price=750.0,
        rationale="Rogue accept below floor",
    )

    validated = validator.validate(
        proposal=proposal,
        current_seller_price=1000.0,
        buyer_offer=750.0,
        min_acceptable_price=850.0,
        max_concession_per_turn=0.25,
        current_round=2,
        max_rounds=8,
    )
    assert validated.action != NegotiationAction.ACCEPT
    assert validated.final_price >= 850.0
    assert validated.session_status == "ACTIVE"
    assert validated.was_overridden is True


def test_decision_validator_clamps_proposed_price_above_floor() -> None:
    """Verify explicit proposed_price below floor is clamped up to min_acceptable_price."""
    validator = DecisionValidator()
    proposal = StrategicProposal(
        action=NegotiationAction.COUNTER_LOW,
        proposed_price=600.0,
        rationale="Overly generous counter",
    )
    validated = validator.validate(
        proposal=proposal,
        current_seller_price=950.0,
        buyer_offer=650.0,
        min_acceptable_price=850.0,
        max_concession_per_turn=0.30,
        current_round=3,
        max_rounds=8,
    )
    assert validated.final_price >= 850.0


def test_negotiation_engine_deal_acceptance_and_inventory_decrement(db_session: Session) -> None:
    """Verify multi-turn negotiation leading to acceptance updates DB and decrements stock."""
    seed_database(db_session)
    product = db_session.scalar(select(Product).where(Product.sku == "CYB-NEURO-X9"))
    assert product is not None
    initial_qty = product.inventory.quantity_available
    min_floor = float(product.seller_config.min_acceptable_price)
    asking = float(product.list_asking_price)

    engine = NegotiationEngine()
    session = engine.start_negotiation(db_session, product_id=product.id, strategy="rule_based")
    assert session.status == "ACTIVE"
    assert session.current_seller_price == asking

    # Turn 1: Lowball offer -> should reject and preserve floor
    turn1 = engine.process_turn(
        db_session,
        session_id=session.id,
        buyer_message="Can you do ₹1500?",
        buyer_offer=1500.0,
    )
    assert turn1.status == "ACTIVE"
    assert turn1.seller_action == "REJECT"
    assert turn1.seller_price >= min_floor
    assert f"₹{turn1.seller_price:,.2f}" in turn1.seller_message

    # Turn 2: Mid-ZOPA offer -> seller counters downward within bounds
    turn2 = engine.process_turn(
        db_session,
        session_id=session.id,
        buyer_message="How about ₹3900?",
        buyer_offer=3900.0,
    )
    assert turn2.status == "ACTIVE"
    assert min_floor <= turn2.seller_price <= turn1.seller_price

    # Turn 3: Buyer meets current seller price -> ACCEPTED
    turn3 = engine.process_turn(
        db_session,
        session_id=session.id,
        buyer_message=f"Deal at ₹{turn2.seller_price:.2f}.",
        buyer_offer=turn2.seller_price,
    )
    assert turn3.status == "ACCEPTED"
    assert turn3.seller_action == "ACCEPT"
    assert turn3.agreed_price == turn2.seller_price
    assert f"₹{turn3.seller_price:,.2f}" in turn3.seller_message

    db_session.refresh(product)
    assert product.inventory.quantity_available == initial_qty - 1

    # Turn 4 on closed session -> ValueError
    with pytest.raises(ValueError, match="already closed"):
        engine.process_turn(
            db_session,
            session_id=session.id,
            buyer_message="Wait one more thing",
            buyer_offer=4000.0,
        )

    offers = db_session.scalars(select(Offer).where(Offer.session_id == session.id)).all()
    messages = db_session.scalars(
        select(NegotiationMessage).where(NegotiationMessage.session_id == session.id)
    ).all()
    assert len(offers) == 6  # 3 buyer + 3 seller
    assert len(messages) == 7  # 1 initial greeting + 3 buyer + 3 seller


def test_negotiation_engine_fails_at_max_rounds(db_session: Session) -> None:
    """Verify hitting max_rounds with unacceptable offers closes session as FAILED."""
    seed_database(db_session)
    product = db_session.scalar(select(Product).where(Product.sku == "STL-GHOST-M2"))
    assert product is not None
    initial_qty = product.inventory.quantity_available
    max_rounds = product.seller_config.max_rounds

    engine = NegotiationEngine()
    session = engine.start_negotiation(db_session, product_id=product.id, strategy="fixed_price")

    last_turn = None
    for idx in range(max_rounds):
        last_turn = engine.process_turn(
            db_session,
            session_id=session.id,
            buyer_message=f"Round {idx + 1} offer",
            buyer_offer=900.0,
        )

    assert last_turn is not None
    assert last_turn.round_number == max_rounds
    assert last_turn.status == "FAILED"
    assert last_turn.agreed_price is None

    db_session.refresh(product)
    assert product.inventory.quantity_available == initial_qty
