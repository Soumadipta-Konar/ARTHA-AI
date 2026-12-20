"""Expected payoff and transaction failure probability models.

Assumptions & Limitations:
1. Transaction failure probability is modeled via a bounded logistic risk function
   combining buyer WTP exceedance, round urgency, and external competition.
2. Walkaway opportunity cost captures time/attention loss on failed negotiations.
"""

import math
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional


@dataclass(frozen=True)
class PayoffEvaluation:
    """Payoff breakdown for a candidate seller counteroffer."""

    candidate_price: float
    failure_probability: float
    completion_probability: float
    gross_surplus: float
    expected_payoff: float


def transaction_failure_probability(
    *,
    proposed_price: float,
    est_buyer_wtp: float,
    current_buyer_offer: Optional[float],
    round_number: int,
    max_rounds: int,
    competition_index: float = 0.5,
    buyer_desperation: float = 0.3,
) -> float:
    """Estimate probability in [0.01, 0.99] that proposing `proposed_price` triggers walkout."""
    # Positive gap above estimated WTP sharply raises rejection/walkout risk.
    wtp_gap_ratio = (proposed_price - est_buyer_wtp) / max(est_buyer_wtp, 1.0)

    # Large distance from buyer's anchor also increases friction.
    if current_buyer_offer is not None and current_buyer_offer > 0:
        offer_gap_ratio = max(0.0, (proposed_price - current_buyer_offer) / proposed_price)
    else:
        offer_gap_ratio = 0.25

    round_pressure = max(0.0, (round_number - 1) / max(max_rounds, 1))
    competition_effect = max(0.0, min(1.0, competition_index))
    desperation_relief = max(0.0, min(1.0, buyer_desperation))

    logit = (
        -1.35
        + 4.5 * wtp_gap_ratio
        + 1.4 * offer_gap_ratio
        + 1.1 * round_pressure
        + 1.0 * competition_effect
        - 1.3 * desperation_relief
    )
    logit = max(-20.0, min(20.0, logit))
    prob = 1.0 / (1.0 + math.exp(-logit))
    return round(max(0.01, min(0.99, prob)), 4)


def expected_seller_payoff(
    *,
    proposed_price: float,
    min_acceptable_price: float,
    failure_probability: float,
    walkaway_cost: float = 0.0,
) -> float:
    """Compute E[Pi(p)] = (1 - P_fail) * (p - P_min) - P_fail * walkaway_cost."""
    if proposed_price < min_acceptable_price:
        return round(-abs(min_acceptable_price - proposed_price) - walkaway_cost, 2)
    gross_surplus = proposed_price - min_acceptable_price
    p_fail = max(0.0, min(1.0, failure_probability))
    expected = (1.0 - p_fail) * gross_surplus - p_fail * max(0.0, walkaway_cost)
    return round(expected, 2)


def evaluate_payoff_candidates(
    *,
    candidate_prices: Iterable[float],
    min_acceptable_price: float,
    est_buyer_wtp: float,
    current_buyer_offer: Optional[float],
    round_number: int,
    max_rounds: int,
    competition_index: float = 0.5,
    buyer_desperation: float = 0.3,
    walkaway_cost: float = 25.0,
) -> List[PayoffEvaluation]:
    """Evaluate expected seller payoff across multiple candidate prices."""
    results: List[PayoffEvaluation] = []
    for price in candidate_prices:
        p_fail = transaction_failure_probability(
            proposed_price=price,
            est_buyer_wtp=est_buyer_wtp,
            current_buyer_offer=current_buyer_offer,
            round_number=round_number,
            max_rounds=max_rounds,
            competition_index=competition_index,
            buyer_desperation=buyer_desperation,
        )
        exp_payoff = expected_seller_payoff(
            proposed_price=price,
            min_acceptable_price=min_acceptable_price,
            failure_probability=p_fail,
            walkaway_cost=walkaway_cost,
        )
        results.append(
            PayoffEvaluation(
                candidate_price=round(price, 2),
                failure_probability=p_fail,
                completion_probability=round(1.0 - p_fail, 4),
                gross_surplus=round(price - min_acceptable_price, 2),
                expected_payoff=exp_payoff,
            )
        )
    return sorted(results, key=lambda item: item.expected_payoff, reverse=True)


def summarize_payoff_map(evaluations: List[PayoffEvaluation]) -> Dict[str, float]:
    """Return compact summary metrics of the best evaluated payoff."""
    if not evaluations:
        return {"best_price": 0.0, "best_expected_payoff": 0.0, "best_failure_prob": 1.0}
    top = evaluations[0]
    return {
        "best_price": top.candidate_price,
        "best_expected_payoff": top.expected_payoff,
        "best_failure_prob": top.failure_probability,
    }
