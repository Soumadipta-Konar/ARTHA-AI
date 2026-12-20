"""Game-theoretic strategic decision selector and cross-strategy comparison."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.core.currency import format_inr
from app.game_theory.bargaining import SequentialBargainingModel
from app.game_theory.equilibrium import compute_bargaining_power, solve_nash_bargaining
from app.game_theory.payoff import expected_seller_payoff, transaction_failure_probability
from app.game_theory.utility import buyer_utility, seller_utility
from app.negotiation.pricing import compute_counter_price
from app.negotiation.strategy import NegotiationAction, StrategicProposal


@dataclass
class GameTheoryDecision:
    """Output of GameTheoryStrategy combining proposal and explainable math snapshot."""

    proposal: StrategicProposal
    snapshot: Dict[str, Any]


class GameTheoryStrategy:
    """Selects optimal bargaining actions via Nash equilibrium + expected payoff maximization."""

    name = "game_theory"

    def __init__(self, curve: str = "adaptive_nash") -> None:
        self.curve = curve
        self.sequential_model = SequentialBargainingModel()

    def evaluate(
        self,
        *,
        initial_asking_price: float,
        current_seller_price: float,
        min_acceptable_price: float,
        target_price: float,
        max_concession_per_turn: float,
        buyer_offer: Optional[float],
        est_buyer_wtp: float,
        buyer_desperation: float,
        demand_index: float,
        competition_index: float,
        inventory_qty: int,
        current_round: int,
        max_rounds: int,
    ) -> GameTheoryDecision:
        anchor_low = buyer_offer if buyer_offer is not None else min_acceptable_price * 0.8
        beta = compute_bargaining_power(
            demand_index=demand_index,
            competition_index=competition_index,
            inventory_qty=inventory_qty,
            buyer_desperation=buyer_desperation,
        )

        nash = solve_nash_bargaining(
            min_acceptable_price=min_acceptable_price,
            ask_price=initial_asking_price,
            est_buyer_wtp=est_buyer_wtp,
            anchor_low_price=anchor_low,
            seller_bargaining_power=beta,
            round_number=current_round,
        )

        scheduled_price = self.sequential_model.compute_scheduled_price(
            initial_asking_price=initial_asking_price,
            target_floor_price=max(
                min_acceptable_price,
                nash.nash_price if (nash.zopa_exists and nash.nash_price is not None) else target_price,
            ),
            min_acceptable_price=min_acceptable_price,
            current_round=current_round,
            max_rounds=max_rounds,
            curve=self.curve,
            demand_index=demand_index,
            competition_index=competition_index,
        )

        # Immediate acceptance checks grounded in Nash equilibrium & sequential target.
        if buyer_offer is not None and buyer_offer >= min_acceptable_price:
            if (
                buyer_offer >= current_seller_price
                or (
                    nash.zopa_exists
                    and nash.nash_price is not None
                    and buyer_offer >= nash.nash_price
                    and current_round >= 2
                )
                or (buyer_offer >= scheduled_price)
                or (current_round >= max_rounds - 1 and buyer_offer >= min_acceptable_price * 1.02)
            ):
                u_s = seller_utility(
                    buyer_offer, min_acceptable_price, initial_asking_price, round_number=current_round
                )
                u_b = buyer_utility(
                    buyer_offer, est_buyer_wtp, anchor_low, round_number=current_round
                )
                nash_note = (
                    format_inr(nash.nash_price)
                    if (nash.zopa_exists and nash.nash_price is not None)
                    else "sequential target"
                )
                proposal = StrategicProposal(
                    action=NegotiationAction.ACCEPT,
                    proposed_price=round(buyer_offer, 2),
                    rationale=(
                        f"Buyer offer {format_inr(buyer_offer)} meets/exceeds Nash bargaining price "
                        f"{nash_note} (beta={beta:.2f})."
                    ),
                    confidence=0.95,
                )
                return GameTheoryDecision(
                    proposal=proposal,
                    snapshot=self._build_snapshot(
                        nash=nash,
                        scheduled_price=scheduled_price,
                        chosen_price=round(buyer_offer, 2),
                        failure_prob=0.0,
                        expected_payoff=round(buyer_offer - min_acceptable_price, 2),
                        seller_u=u_s,
                        buyer_u=u_b,
                    ),
                )

        # Evaluate discrete counter/reject actions via expected seller payoff.
        candidate_actions = [
            NegotiationAction.REJECT,
            NegotiationAction.COUNTER_HIGH,
            NegotiationAction.COUNTER_MEDIUM,
            NegotiationAction.COUNTER_LOW,
            NegotiationAction.MAKE_CONCESSION,
        ]

        best_action = NegotiationAction.COUNTER_MEDIUM
        best_price = scheduled_price
        best_payoff = float("-inf")
        best_fail_prob = 0.5

        for act in candidate_actions:
            cand_price = compute_counter_price(
                action=act,
                current_seller_price=current_seller_price,
                buyer_offer=buyer_offer,
                min_acceptable_price=min_acceptable_price,
                max_concession_per_turn=max_concession_per_turn,
            )
            # Blend slightly toward sequential target for non-REJECT actions.
            if act != NegotiationAction.REJECT:
                cand_price = round(
                    max(min_acceptable_price, min(current_seller_price, 0.7 * cand_price + 0.3 * scheduled_price)),
                    2,
                )
            p_fail = transaction_failure_probability(
                proposed_price=cand_price,
                est_buyer_wtp=est_buyer_wtp,
                current_buyer_offer=buyer_offer,
                round_number=current_round,
                max_rounds=max_rounds,
                competition_index=competition_index,
                buyer_desperation=buyer_desperation,
            )
            # Refusing to concede (REJECT) raises buyer walkout friction relative to making an offer.
            if act == NegotiationAction.REJECT:
                p_fail = round(min(0.98, p_fail + 0.18 + 0.04 * current_round), 4)

            walkaway_opportunity_cost = max(25.0, 0.20 * max(0.0, initial_asking_price - min_acceptable_price))
            exp_payoff = expected_seller_payoff(
                proposed_price=cand_price,
                min_acceptable_price=min_acceptable_price,
                failure_probability=p_fail,
                walkaway_cost=walkaway_opportunity_cost,
            )
            if exp_payoff > best_payoff:
                best_payoff = exp_payoff
                best_action = act
                best_price = cand_price
                best_fail_prob = p_fail

        u_s = seller_utility(
            best_price, min_acceptable_price, initial_asking_price, round_number=current_round
        )
        u_b = buyer_utility(
            best_price, est_buyer_wtp, anchor_low, round_number=current_round
        )
        nash_note = (
            format_inr(nash.nash_price)
            if (nash.zopa_exists and nash.nash_price is not None)
            else "N/A (no ZOPA)"
        )
        proposal = StrategicProposal(
            action=best_action,
            proposed_price=best_price,
            rationale=(
                f"Game Theory ({self.curve}) selected {best_action.value} at {format_inr(best_price)} "
                f"(Nash={nash_note}, E[payoff]={format_inr(best_payoff)}, P_fail={best_fail_prob:.2f})."
            ),
            confidence=round(max(0.5, 1.0 - best_fail_prob), 2),
        )
        return GameTheoryDecision(
            proposal=proposal,
            snapshot=self._build_snapshot(
                nash=nash,
                scheduled_price=scheduled_price,
                chosen_price=best_price,
                failure_prob=best_fail_prob,
                expected_payoff=best_payoff,
                seller_u=u_s,
                buyer_u=u_b,
            ),
        )

    def _build_snapshot(
        self,
        *,
        nash,
        scheduled_price: float,
        chosen_price: float,
        failure_prob: float,
        expected_payoff: float,
        seller_u: float,
        buyer_u: float,
    ) -> Dict[str, Any]:
        return {
            "curve": self.curve,
            "zopa_exists": nash.zopa_exists,
            "nash_price": nash.nash_price if nash.zopa_exists else None,
            "bargaining_power": nash.seller_bargaining_power,
            "sequential_target_price": scheduled_price,
            "chosen_price": chosen_price,
            "failure_probability": failure_prob,
            "expected_payoff": expected_payoff,
            "seller_utility": seller_u,
            "buyer_utility": buyer_u,
        }


def compare_bargaining_strategies(
    *,
    initial_asking_price: float,
    current_seller_price: float,
    min_acceptable_price: float,
    target_price: float,
    max_concession_per_turn: float,
    buyer_offer: Optional[float],
    est_buyer_wtp: float,
    buyer_desperation: float,
    demand_index: float,
    competition_index: float,
    inventory_qty: int,
    current_round: int,
    max_rounds: int,
) -> List[Dict[str, Any]]:
    """Compare Boulware, Linear, Conceder, and Adaptive Nash strategies on identical state."""
    curves = ["boulware", "linear", "conceder", "adaptive_nash"]
    comparisons: List[Dict[str, Any]] = []
    for curve in curves:
        strat = GameTheoryStrategy(curve=curve)
        decision = strat.evaluate(
            initial_asking_price=initial_asking_price,
            current_seller_price=current_seller_price,
            min_acceptable_price=min_acceptable_price,
            target_price=target_price,
            max_concession_per_turn=max_concession_per_turn,
            buyer_offer=buyer_offer,
            est_buyer_wtp=est_buyer_wtp,
            buyer_desperation=buyer_desperation,
            demand_index=demand_index,
            competition_index=competition_index,
            inventory_qty=inventory_qty,
            current_round=current_round,
            max_rounds=max_rounds,
        )
        comparisons.append(
            {
                "strategy": curve,
                "action": decision.proposal.action.value,
                "proposed_price": decision.proposal.proposed_price,
                **decision.snapshot,
            }
        )
    return comparisons
