"""Sequential bargaining concession curves and failure-scenario modeling.

Assumptions & Limitations:
1. Concession curves interpolate between initial asking price and reservation/Nash target
   as a monotonic function of normalized round progress tau = t / T_max.
2. Boulware (beta_curve < 1) concedes slowly until late rounds; Conceder (beta_curve > 1)
   concedes early; Linear uses beta_curve = 1.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

from app.game_theory.payoff import expected_seller_payoff, transaction_failure_probability


CURVE_EXPONENTS: Dict[str, float] = {
    "boulware": 2.2,
    "linear": 1.0,
    "conceder": 0.45,
    "adaptive_nash": 1.35,
}


@dataclass(frozen=True)
class FailureScenario:
    """Simulated market/buyer risk scenario for sensitivity analysis."""

    label: str
    competition_index: float
    buyer_desperation: float
    failure_probability: float
    expected_payoff: float


class SequentialBargainingModel:
    """Models time-dependent alternating-offer concessions and walkout risk."""

    def concession_fraction(
        self,
        *,
        current_round: int,
        max_rounds: int,
        curve: str = "adaptive_nash",
        demand_index: float = 0.6,
        competition_index: float = 0.4,
    ) -> float:
        """Return cumulative concession fraction in [0, 1] from initial ask toward target."""
        tau = max(0.0, min(1.0, current_round / max(max_rounds, 1)))
        exponent = CURVE_EXPONENTS.get(curve, 1.0)
        if curve == "adaptive_nash":
            # Higher competition shifts toward faster concessions; higher demand holds firmer.
            exponent = max(0.5, min(2.6, exponent + 0.8 * (demand_index - competition_index)))
        return round(tau ** exponent, 4)

    def compute_scheduled_price(
        self,
        *,
        initial_asking_price: float,
        target_floor_price: float,
        min_acceptable_price: float,
        current_round: int,
        max_rounds: int,
        curve: str = "adaptive_nash",
        demand_index: float = 0.6,
        competition_index: float = 0.4,
    ) -> float:
        """Compute sequential target price at round `current_round`, bounded by floor."""
        effective_target = max(min_acceptable_price, target_floor_price)
        frac = self.concession_fraction(
            current_round=current_round,
            max_rounds=max_rounds,
            curve=curve,
            demand_index=demand_index,
            competition_index=competition_index,
        )
        scheduled = initial_asking_price - frac * max(0.0, initial_asking_price - effective_target)
        return round(max(min_acceptable_price, scheduled), 2)

    def simulate_failure_scenarios(
        self,
        *,
        proposed_price: float,
        min_acceptable_price: float,
        est_buyer_wtp: float,
        current_buyer_offer: Optional[float],
        round_number: int,
        max_rounds: int,
    ) -> List[FailureScenario]:
        """Evaluate transaction failure probability under low/baseline/high risk regimes."""
        regimes = [
            ("Urgent Buyer / Low Competition", 0.20, 0.80),
            ("Balanced Market", 0.50, 0.40),
            ("Impatient Buyer / Fierce Competition", 0.85, 0.15),
        ]
        scenarios: List[FailureScenario] = []
        for label, comp, desp in regimes:
            p_fail = transaction_failure_probability(
                proposed_price=proposed_price,
                est_buyer_wtp=est_buyer_wtp,
                current_buyer_offer=current_buyer_offer,
                round_number=round_number,
                max_rounds=max_rounds,
                competition_index=comp,
                buyer_desperation=desp,
            )
            exp_payoff = expected_seller_payoff(
                proposed_price=proposed_price,
                min_acceptable_price=min_acceptable_price,
                failure_probability=p_fail,
            )
            scenarios.append(
                FailureScenario(
                    label=label,
                    competition_index=comp,
                    buyer_desperation=desp,
                    failure_probability=p_fail,
                    expected_payoff=exp_payoff,
                )
            )
        return scenarios
