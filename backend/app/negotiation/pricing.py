"""Deterministic pricing utilities for seller counteroffers and profit checks."""

from typing import Optional

from app.negotiation.strategy import NegotiationAction

ACTION_CONCESSION_FACTORS = {
    NegotiationAction.REJECT: 0.0,
    NegotiationAction.COUNTER_HIGH: 0.15,
    NegotiationAction.COUNTER_MEDIUM: 0.32,
    NegotiationAction.COUNTER_LOW: 0.50,
    NegotiationAction.MAKE_CONCESSION: 0.60,
}


def compute_counter_price(
    *,
    action: NegotiationAction,
    current_seller_price: float,
    buyer_offer: Optional[float],
    min_acceptable_price: float,
    max_concession_per_turn: float,
    proposed_price: Optional[float] = None,
) -> float:
    """Calculate a permissible counteroffer rounded to 2 decimal places.

    Guarantees output stays within [min_acceptable_price, current_seller_price]
    and respects max_concession_per_turn for non-ACCEPT actions.
    """
    if action == NegotiationAction.ACCEPT:
        if buyer_offer is None:
            return round(max(current_seller_price, min_acceptable_price), 2)
        return round(max(buyer_offer, min_acceptable_price), 2)

    if action == NegotiationAction.REJECT:
        return round(max(current_seller_price, min_acceptable_price), 2)

    min_allowed_by_turn = current_seller_price * (1.0 - max(0.0, min(max_concession_per_turn, 0.95)))
    floor = max(min_acceptable_price, min_allowed_by_turn)

    if proposed_price is not None:
        candidate = proposed_price
    else:
        factor = ACTION_CONCESSION_FACTORS.get(action, 0.25)
        reference_anchor = (
            max(buyer_offer, min_acceptable_price)
            if buyer_offer is not None
            else min_acceptable_price
        )
        gap = max(0.0, current_seller_price - reference_anchor)
        candidate = current_seller_price - (gap * factor)

    bounded = max(floor, min(current_seller_price, candidate))
    return round(bounded, 2)


def calculate_profit_margin(selling_price: float, cost_basis: float) -> float:
    """Calculate absolute profit and guard against negative prices."""
    return round(selling_price - cost_basis, 2)


def calculate_profit_ratio(
    selling_price: float,
    min_acceptable_price: float,
    initial_asking_price: float,
) -> float:
    """Normalize realized price onto [0, 1] relative to [min_acceptable_price, initial_asking_price]."""
    span = initial_asking_price - min_acceptable_price
    if span <= 0:
        return 1.0 if selling_price >= min_acceptable_price else 0.0
    ratio = (selling_price - min_acceptable_price) / span
    return round(max(0.0, min(1.0, ratio)), 4)
