"""Simulated bilateral negotiation environment for offline RL training and evaluation."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.negotiation.pricing import calculate_profit_ratio, compute_counter_price
from app.negotiation.strategy import NegotiationAction
from app.reinforcement_learning.actions import get_valid_action_indices, index_to_action
from app.reinforcement_learning.reward import RewardConfig, compute_step_reward
from app.reinforcement_learning.state import (
    NegotiationStateObservation,
    discretize_state,
    state_to_key,
)


@dataclass(frozen=True)
class BuyerPersona:
    """Parameterized simulated buyer archetype."""

    name: str
    wtp_min_ratio: float
    wtp_max_ratio: float
    initial_offer_ratio: float
    concession_speed: float
    desperation_base: float
    patience: float  # Higher patience -> lower walkout sensitivity


BUYER_PERSONAS: Dict[str, BuyerPersona] = {
    "bargain_hunter": BuyerPersona(
        name="bargain_hunter",
        wtp_min_ratio=0.78,
        wtp_max_ratio=0.90,
        initial_offer_ratio=0.62,
        concession_speed=0.20,
        desperation_base=0.20,
        patience=0.78,
    ),
    "urgent_desperate": BuyerPersona(
        name="urgent_desperate",
        wtp_min_ratio=0.88,
        wtp_max_ratio=1.02,
        initial_offer_ratio=0.76,
        concession_speed=0.42,
        desperation_base=0.72,
        patience=0.62,
    ),
    "aggressive_anchorer": BuyerPersona(
        name="aggressive_anchorer",
        wtp_min_ratio=0.76,
        wtp_max_ratio=0.88,
        initial_offer_ratio=0.56,
        concession_speed=0.25,
        desperation_base=0.28,
        patience=0.45,
    ),
    "fair_analytical": BuyerPersona(
        name="fair_analytical",
        wtp_min_ratio=0.84,
        wtp_max_ratio=0.96,
        initial_offer_ratio=0.72,
        concession_speed=0.32,
        desperation_base=0.42,
        patience=0.74,
    ),
}


class NegotiationEnv:
    """Episodic negotiation simulator for training and comparing seller agents."""

    def __init__(
        self,
        *,
        seed: int = 42,
        max_rounds: int = 8,
        reward_config: RewardConfig = RewardConfig(),
    ) -> None:
        self.rng = np.random.default_rng(seed)
        self.max_rounds = max_rounds
        self.reward_config = reward_config

        self.persona: BuyerPersona = BUYER_PERSONAS["fair_analytical"]
        self.asking_price: float = 1000.0
        self.min_acceptable_price: float = 740.0
        self.max_concession_per_turn: float = 0.25
        self.current_seller_price: float = 1000.0
        self.buyer_true_wtp: float = 920.0
        self.est_buyer_wtp: float = 880.0
        self.buyer_offer: Optional[float] = None
        self.buyer_desperation: float = 0.35
        self.inventory_qty: int = 4
        self.demand_index: float = 0.6
        self.current_round: int = 0
        self.previous_action: Optional[NegotiationAction] = None
        self.done: bool = False
        self.consecutive_rejects: int = 0

    def reset(
        self,
        *,
        persona_name: Optional[str] = None,
        asking_price: Optional[float] = None,
        min_acceptable_price: Optional[float] = None,
    ) -> Tuple[str, NegotiationStateObservation]:
        """Initialize a fresh simulated negotiation episode."""
        if persona_name is None:
            persona_name = str(self.rng.choice(list(BUYER_PERSONAS.keys())))
        self.persona = BUYER_PERSONAS[persona_name]

        base_ask = asking_price if asking_price is not None else float(self.rng.uniform(1800.0, 7500.0))
        self.asking_price = round(base_ask, 2)
        min_ratio = float(self.rng.uniform(0.71, 0.78))
        self.min_acceptable_price = round(
            min_acceptable_price if min_acceptable_price is not None else self.asking_price * min_ratio,
            2,
        )
        self.current_seller_price = self.asking_price
        self.inventory_qty = int(self.rng.integers(1, 10))
        self.demand_index = round(float(self.rng.uniform(0.35, 0.90)), 3)

        wtp_ratio = float(self.rng.uniform(self.persona.wtp_min_ratio, self.persona.wtp_max_ratio))
        self.buyer_true_wtp = round(self.asking_price * wtp_ratio, 2)

        init_offer_ratio = self.persona.initial_offer_ratio + float(self.rng.uniform(-0.04, 0.04))
        self.buyer_offer = round(max(100.0, self.asking_price * init_offer_ratio), 2)
        self.buyer_desperation = round(
            max(0.05, min(0.95, self.persona.desperation_base + float(self.rng.uniform(-0.08, 0.08)))),
            3,
        )
        self.est_buyer_wtp = round(min(self.asking_price * 1.05, self.buyer_offer * 1.18), 2)
        self.current_round = 1
        self.previous_action = None
        self.done = False
        self.consecutive_rejects = 0

        obs = self._build_observation()
        return state_to_key(discretize_state(obs)), obs

    def valid_actions(self) -> List[int]:
        """Return valid RL action indices for the current environment state."""
        return get_valid_action_indices(
            buyer_offer=self.buyer_offer,
            min_acceptable_price=self.min_acceptable_price,
            current_round=self.current_round,
            max_rounds=self.max_rounds,
        )

    def step(self, action_idx: int) -> Tuple[str, float, bool, Dict[str, Any]]:
        """Advance simulation by one seller decision and simulated buyer reaction."""
        if self.done:
            raise RuntimeError("Cannot call step() on finished episode; call reset() first.")

        action = index_to_action(action_idx)
        prev_seller_price = self.current_seller_price

        # Invalid ACCEPT safety check
        if action == NegotiationAction.ACCEPT and (
            self.buyer_offer is None or self.buyer_offer < self.min_acceptable_price
        ):
            action = NegotiationAction.REJECT

        new_seller_price = compute_counter_price(
            action=action,
            current_seller_price=self.current_seller_price,
            buyer_offer=self.buyer_offer,
            min_acceptable_price=self.min_acceptable_price,
            max_concession_per_turn=self.max_concession_per_turn,
        )
        self.current_seller_price = new_seller_price
        self.previous_action = action

        if action == NegotiationAction.REJECT:
            self.consecutive_rejects += 1
        else:
            self.consecutive_rejects = 0

        deal_accepted = False
        deal_failed = False
        agreed_price = 0.0

        # Case 1: Seller accepts current buyer offer.
        if action == NegotiationAction.ACCEPT and self.buyer_offer is not None:
            deal_accepted = True
            agreed_price = self.buyer_offer
            self.done = True
        else:
            # Case 2: Simulated buyer evaluates seller counteroffer.
            accept_threshold = self.buyer_true_wtp * min(
                1.0, 0.78 + 0.035 * self.current_round + 0.08 * self.buyer_desperation
            )
            if new_seller_price <= accept_threshold and new_seller_price <= self.buyer_true_wtp * 1.0:
                deal_accepted = True
                agreed_price = new_seller_price
                self.done = True
            else:
                # Check walkout risk or round exhaustion.
                overask_ratio = max(0.0, (new_seller_price - self.buyer_true_wtp) / max(self.buyer_true_wtp, 1.0))
                walkout_prob = (
                    0.01
                    + 0.16 * overask_ratio
                    + 0.04 * max(0, self.consecutive_rejects - 1)
                    + (0.08 if self.current_round >= self.max_rounds - 1 else 0.0)
                ) * (1.10 - self.persona.patience)
                walkout_prob = max(0.0, min(0.75, walkout_prob))

                if self.current_round >= self.max_rounds or float(self.rng.random()) < walkout_prob:
                    deal_failed = True
                    self.done = True
                else:
                    # Buyer advances counteroffer toward min(new_seller_price, buyer_true_wtp).
                    target_cap = min(new_seller_price, self.buyer_true_wtp)
                    if self.buyer_offer is not None and target_cap > self.buyer_offer:
                        step_frac = self.persona.concession_speed * float(self.rng.uniform(0.75, 1.25))
                        next_offer = self.buyer_offer + step_frac * (target_cap - self.buyer_offer)
                        self.buyer_offer = round(min(self.buyer_true_wtp, next_offer), 2)
                    self.buyer_desperation = round(min(0.95, self.buyer_desperation + 0.06), 3)
                    if self.buyer_offer is not None:
                        self.est_buyer_wtp = round(
                            max(self.est_buyer_wtp, min(self.asking_price * 1.05, self.buyer_offer * 1.15)),
                            2,
                        )
                    self.current_round += 1

        reward = compute_step_reward(
            deal_accepted=deal_accepted,
            deal_failed=deal_failed,
            agreed_price=agreed_price,
            min_acceptable_price=self.min_acceptable_price,
            initial_asking_price=self.asking_price,
            prev_seller_price=prev_seller_price,
            new_seller_price=new_seller_price,
            buyer_desperation=self.buyer_desperation,
            config=self.reward_config,
        )

        obs = self._build_observation()
        next_key = state_to_key(discretize_state(obs))
        profit_ratio = (
            calculate_profit_ratio(agreed_price, self.min_acceptable_price, self.asking_price)
            if deal_accepted
            else 0.0
        )

        info = {
            "deal_accepted": deal_accepted,
            "deal_failed": deal_failed,
            "agreed_price": agreed_price if deal_accepted else None,
            "profit": round(agreed_price - self.min_acceptable_price, 2) if deal_accepted else 0.0,
            "profit_ratio": profit_ratio,
            "rounds": self.current_round,
            "persona": self.persona.name,
            "action": action.value,
            "valid_actions": self.valid_actions(),
        }
        return next_key, reward, self.done, info

    def _build_observation(self) -> NegotiationStateObservation:
        return NegotiationStateObservation(
            current_seller_price=self.current_seller_price,
            initial_asking_price=self.asking_price,
            min_acceptable_price=self.min_acceptable_price,
            buyer_offer=self.buyer_offer,
            est_buyer_wtp=self.est_buyer_wtp,
            est_buyer_desperation=self.buyer_desperation,
            inventory_qty=self.inventory_qty,
            market_demand_index=self.demand_index,
            current_round=self.current_round,
            max_rounds=self.max_rounds,
            previous_action=self.previous_action,
        )
