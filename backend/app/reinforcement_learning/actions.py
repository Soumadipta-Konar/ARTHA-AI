"""Discrete RL action space mapped to NegotiationAction."""

from typing import List, Optional

from app.negotiation.strategy import NegotiationAction

RL_ACTIONS: List[NegotiationAction] = [
    NegotiationAction.ACCEPT,
    NegotiationAction.REJECT,
    NegotiationAction.COUNTER_HIGH,
    NegotiationAction.COUNTER_MEDIUM,
    NegotiationAction.COUNTER_LOW,
    NegotiationAction.MAKE_CONCESSION,
]

NUM_ACTIONS: int = len(RL_ACTIONS)

ACTION_TO_INDEX = {action: idx for idx, action in enumerate(RL_ACTIONS)}


def index_to_action(index: int) -> NegotiationAction:
    """Convert integer action index to NegotiationAction."""
    if index < 0 or index >= NUM_ACTIONS:
        raise IndexError(f"Action index {index} out of range [0, {NUM_ACTIONS - 1}].")
    return RL_ACTIONS[index]


def action_to_index(action: Optional[NegotiationAction]) -> int:
    """Convert NegotiationAction (or None) to integer index (6 reserved for NONE in state)."""
    if action is None:
        return NUM_ACTIONS
    return ACTION_TO_INDEX[action]


def get_valid_action_indices(
    *,
    buyer_offer: Optional[float],
    min_acceptable_price: float,
    current_round: int,
    max_rounds: int,
) -> List[int]:
    """Return permissible action indices enforcing floor-price rules."""
    valid: List[int] = []
    if buyer_offer is not None and buyer_offer >= min_acceptable_price:
        valid.append(ACTION_TO_INDEX[NegotiationAction.ACCEPT])

    valid.append(ACTION_TO_INDEX[NegotiationAction.REJECT])
    if current_round < max_rounds:
        valid.extend(
            [
                ACTION_TO_INDEX[NegotiationAction.COUNTER_HIGH],
                ACTION_TO_INDEX[NegotiationAction.COUNTER_MEDIUM],
                ACTION_TO_INDEX[NegotiationAction.COUNTER_LOW],
                ACTION_TO_INDEX[NegotiationAction.MAKE_CONCESSION],
            ]
        )
    return valid
