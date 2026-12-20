"""RL state representation and discretization across 8 negotiation observables."""

from dataclasses import dataclass
from typing import Optional, Tuple

from app.negotiation.strategy import NegotiationAction
from app.reinforcement_learning.actions import action_to_index


@dataclass(frozen=True)
class NegotiationStateObservation:
    """Raw continuous/discrete state features observed at the start of a seller turn."""

    current_seller_price: float
    initial_asking_price: float
    min_acceptable_price: float
    buyer_offer: Optional[float]
    est_buyer_wtp: float
    est_buyer_desperation: float
    inventory_qty: int
    market_demand_index: float
    current_round: int
    max_rounds: int
    previous_action: Optional[NegotiationAction] = None


def _bucket_ratio(value: float, edges: Tuple[float, ...]) -> int:
    for idx, edge in enumerate(edges):
        if value < edge:
            return idx
    return len(edges)


def discretize_state(obs: NegotiationStateObservation) -> Tuple[int, ...]:
    """Bucket all 8 required state signals into a compact deterministic integer tuple."""
    span = max(obs.initial_asking_price - obs.min_acceptable_price, 1e-6)

    # 1. Current seller price position in [min, ask] -> 3 bins (0..2)
    price_ratio = (obs.current_seller_price - obs.min_acceptable_price) / span
    price_bin = _bucket_ratio(price_ratio, (0.35, 0.72))

    # 2. Buyer latest offer relative to [min, ask] -> 4 bins (0..3)
    if obs.buyer_offer is None:
        offer_bin = 0
    else:
        offer_ratio = (obs.buyer_offer - obs.min_acceptable_price) / span
        offer_bin = _bucket_ratio(offer_ratio, (-0.15, 0.25, 0.65))

    # 3. Estimated WTP relative to asking price -> 2 bins (0..1)
    wtp_ratio = obs.est_buyer_wtp / max(obs.initial_asking_price, 1e-6)
    wtp_bin = _bucket_ratio(wtp_ratio, (0.88,))

    # 4. Estimated buyer desperation -> 2 bins (0..1)
    desp_bin = _bucket_ratio(obs.est_buyer_desperation, (0.48,))

    # 5. Inventory scarcity -> 2 bins (0: scarce <=3, 1: normal/abundant >3)
    inv_bin = 0 if obs.inventory_qty <= 3 else 1

    # 6. Market demand -> 2 bins (0..1)
    demand_bin = _bucket_ratio(obs.market_demand_index, (0.58,))

    # 7. Negotiation round progress -> 3 bins (0: early, 1: mid, 2: late)
    round_progress = obs.current_round / max(obs.max_rounds, 1)
    round_bin = _bucket_ratio(round_progress, (0.35, 0.72))

    # 8. Previous seller action -> 3 compact action regimes (0=NONE/REJECT, 1=HIGH/MED, 2=LOW/CONC)
    raw_prev = action_to_index(obs.previous_action)
    if raw_prev in (1, 6):
        prev_action_bin = 0
    elif raw_prev in (2, 3):
        prev_action_bin = 1
    else:
        prev_action_bin = 2

    return (
        price_bin,
        offer_bin,
        wtp_bin,
        desp_bin,
        inv_bin,
        demand_bin,
        round_bin,
        prev_action_bin,
    )


def state_to_key(state: Tuple[int, ...]) -> str:
    """Serialize discretized state tuple into a stable JSON-safe dictionary key."""
    return "|".join(str(x) for x in state)
