"""Production inference RL agent strictly separated from offline training."""

from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.negotiation.strategy import RuleBasedNegotiationStrategy, StrategicProposal
from app.reinforcement_learning.actions import get_valid_action_indices, index_to_action
from app.reinforcement_learning.policy import QPolicy
from app.reinforcement_learning.state import (
    NegotiationStateObservation,
    discretize_state,
    state_to_key,
)

logger = get_logger(__name__)


class RLNegotiationAgent:
    """Inference-only RL decision agent using persisted QPolicy with safe fallback."""

    def __init__(self, policy_path: Optional[Path] = None) -> None:
        resolved_path = policy_path or Path(get_settings().RL_POLICY_PATH)
        self.policy_path = resolved_path
        self.policy = QPolicy.load(resolved_path)
        self._fallback = RuleBasedNegotiationStrategy()

    @property
    def is_trained(self) -> bool:
        """Report honestly whether an actual trained policy artifact is loaded."""
        return self.policy.is_trained

    def reload_policy(self) -> None:
        """Reload policy artifact from disk."""
        self.policy = QPolicy.load(self.policy_path)

    def propose(self, observation: NegotiationStateObservation) -> StrategicProposal:
        """Select an inference action without mutating Q-values."""
        state_tuple = discretize_state(observation)
        state_key = state_to_key(state_tuple)
        valid_actions = get_valid_action_indices(
            buyer_offer=observation.buyer_offer,
            min_acceptable_price=observation.min_acceptable_price,
            current_round=observation.current_round,
            max_rounds=observation.max_rounds,
        )

        action_idx, q_vals, seen = self.policy.select_greedy_action(
            state_key=state_key,
            valid_actions=valid_actions,
        )

        if action_idx is not None and seen and q_vals is not None:
            chosen = index_to_action(action_idx)
            metadata: Dict[str, Any] = {
                "rl_used": True,
                "policy_trained": True,
                "state_key": state_key,
                "q_values": {index_to_action(i).value: round(q_vals[i], 4) for i in valid_actions},
            }
            return StrategicProposal(
                action=chosen,
                rationale=(
                    f"Trained Q-learning policy selected {chosen.value} for state '{state_key}' "
                    f"(Q={q_vals[action_idx]:.3f})."
                ),
                confidence=0.88,
                metadata=metadata,
            )

        # Honest deterministic fallback when untrained or unseen state encountered.
        fallback_prop = self._fallback.propose(
            current_seller_price=observation.current_seller_price,
            buyer_offer=observation.buyer_offer,
            min_acceptable_price=observation.min_acceptable_price,
            target_price=max(
                observation.min_acceptable_price,
                observation.initial_asking_price * 0.90,
            ),
            current_round=observation.current_round,
            max_rounds=observation.max_rounds,
        )
        fallback_prop.metadata = {
            "rl_used": False,
            "policy_trained": self.policy.is_trained,
            "state_key": state_key,
            "fallback_reason": "untrained_policy" if not self.policy.is_trained else "unseen_state",
        }
        return fallback_prop
