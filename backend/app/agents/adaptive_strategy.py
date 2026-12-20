"""Stage 4 adaptive negotiation strategy with posture tracking, opportunity cost, and RL adviser."""

from dataclasses import dataclass
from typing import Any, Dict, Optional

from app.core.currency import format_inr
from app.agents.memory import StrategicMemoryState, TacticalPosture
from app.game_theory.payoff import expected_seller_payoff, transaction_failure_probability
from app.game_theory.strategy import GameTheoryDecision
from app.negotiation.pricing import compute_counter_price
from app.negotiation.strategy import NegotiationAction, StrategicProposal


def compute_opportunity_cost(
    *,
    initial_asking_price: float,
    min_acceptable_price: float,
    inventory_qty: int,
    demand_index: float,
) -> float:
    """Estimate expected outside-option opportunity cost of locking a low-margin deal now."""
    surplus_span = max(0.0, initial_asking_price - min_acceptable_price)
    scarcity_weight = 0.35 if inventory_qty <= 2 else (0.20 if inventory_qty <= 5 else 0.08)
    demand_weight = 0.5 + max(0.0, min(1.0, demand_index))
    return round(max(15.0, surplus_span * scarcity_weight * demand_weight), 2)


@dataclass
class AgenticDecisionResult:
    """Output of AdaptiveAgenticStrategy pairing proposal with tactical posture and opportunity cost."""

    proposal: StrategicProposal
    posture: TacticalPosture
    posture_reason: str
    opportunity_cost: float
    rl_adviser_adopted: bool = False


class AdaptiveAgenticStrategy:
    """Adaptive multi-round negotiation strategy grounded in Game Theory + Strategic Memory."""

    name = "agentic"

    def decide(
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
        concession_velocity: float,
        rejection_streak: int,
        demand_index: float,
        competition_index: float,
        inventory_qty: int,
        current_round: int,
        max_rounds: int,
        gt_decision: GameTheoryDecision,
        rl_proposal: StrategicProposal,
        memory: StrategicMemoryState,
        has_competitor_claim: bool = False,
        verified_alternatives_count: int = 0,
        evidence_available: bool = False,
    ) -> AgenticDecisionResult:
        opp_cost = compute_opportunity_cost(
            initial_asking_price=initial_asking_price,
            min_acceptable_price=min_acceptable_price,
            inventory_qty=inventory_qty,
            demand_index=demand_index,
        )
        raw_nash = gt_decision.snapshot.get("nash_price")
        nash_price: Optional[float] = (
            float(raw_nash)
            if (gt_decision.snapshot.get("zopa_exists") and raw_nash is not None)
            else None
        )
        offer_trend = memory.observed_facts.offer_trend

        # 1. Tough reservation-safe acceptance checks (never fold on a discount in Round 1).
        if buyer_offer is not None and buyer_offer >= min_acceptable_price:
            surplus_to_ask = max(0.0, initial_asking_price - target_price)
            if current_round <= 3:
                high_margin_floor = max(min_acceptable_price, target_price + surplus_to_ask * 0.45)
            else:
                late_ratio = min(1.0, (current_round - 3) / max(1, max_rounds - 4))
                target_span = max(0.0, target_price - min_acceptable_price)
                high_margin_floor = max(
                    min_acceptable_price,
                    target_price - target_span * 0.55 * late_ratio,
                )
            near_nash = (
                bool(gt_decision.snapshot.get("zopa_exists"))
                and nash_price is not None
                and buyer_offer >= nash_price
                and current_round >= 4
            )
            late_viable = (
                current_round >= max_rounds - 1
                and buyer_offer >= min_acceptable_price + min(opp_cost * 0.25, (initial_asking_price - min_acceptable_price) * 0.15)
            )
            if (
                buyer_offer >= current_seller_price
                or (current_round >= 2 and (buyer_offer >= high_margin_floor or near_nash))
                or late_viable
            ):
                nash_note = format_inr(nash_price) if nash_price is not None else "target floor"
                return AgenticDecisionResult(
                    proposal=StrategicProposal(
                        action=NegotiationAction.ACCEPT,
                        proposed_price=round(buyer_offer, 2),
                        rationale=(
                            f"Agentic accept: {format_inr(buyer_offer)} clears Nash ({nash_note}) "
                            f"and opportunity-cost threshold ({format_inr(opp_cost)})."
                        ),
                        confidence=0.95,
                    ),
                    posture="CLOSE_DEAL",
                    posture_reason="Buyer offer satisfies strategic margin and Nash targets.",
                    opportunity_cost=opp_cost,
                )

        # 2. Extreme lowball anchoring & credible refusal.
        if buyer_offer is not None and buyer_offer < min_acceptable_price * 0.65:
            return AgenticDecisionResult(
                proposal=StrategicProposal(
                    action=NegotiationAction.REJECT,
                    proposed_price=current_seller_price,
                    rationale=(
                        f"Credible refusal: {format_inr(buyer_offer)} is far below viable threshold; "
                        f"maintaining firm anchor at {format_inr(current_seller_price)}."
                    ),
                    confidence=0.92,
                ),
                posture="CREDIBLE_REFUSAL",
                posture_reason="Extreme lowball offer rejected to protect price anchor.",
                opportunity_cost=opp_cost,
            )

        # 3. Walkaway warning / refusal against repeated stalling in late rounds.
        if (
            buyer_offer is not None
            and buyer_offer < min_acceptable_price * 0.92
            and rejection_streak >= 2
            and offer_trend in ("stagnant", "falling")
        ):
            posture: TacticalPosture = (
                "WALKAWAY_WARNING" if current_round >= max_rounds - 1 else "CREDIBLE_REFUSAL"
            )
            return AgenticDecisionResult(
                proposal=StrategicProposal(
                    action=NegotiationAction.REJECT,
                    proposed_price=current_seller_price,
                    rationale=(
                        f"Credible refusal after {rejection_streak} rejections with {offer_trend} buyer offers; "
                        f"holding {format_inr(current_seller_price)} rather than conceding without movement."
                    ),
                    confidence=0.88,
                ),
                posture=posture,
                posture_reason=f"Repeated stalling ({offer_trend}) met with firm price defense.",
                opportunity_cost=opp_cost,
            )

        # 4. Early-round anchoring or inquiry evidence defense.
        if buyer_offer is None:
            return AgenticDecisionResult(
                proposal=StrategicProposal(
                    action=NegotiationAction.COUNTER_HIGH,
                    proposed_price=current_seller_price,
                    rationale="No numerical offer provided; defending value with product evidence.",
                    confidence=0.85,
                ),
                posture="EVIDENCE_DEFENSE" if evidence_available else "ANCHOR_FIRM",
                posture_reason="Inquiry turn defended with verified product specifications.",
                opportunity_cost=opp_cost,
            )

        # 5. Evaluate Game Theory baseline proposal vs optional RL adviser.
        gt_prop = gt_decision.proposal
        gt_price = float(gt_prop.proposed_price or current_seller_price)
        gt_fail = float(gt_decision.snapshot.get("failure_probability", 0.35))
        gt_payoff = expected_seller_payoff(
            proposed_price=gt_price,
            min_acceptable_price=min_acceptable_price,
            failure_probability=gt_fail,
            walkaway_cost=opp_cost,
        )

        chosen_prop = gt_prop
        rl_adopted = False
        posture = "CONTROLLED_CONCESSION"
        posture_reason = "Controlled Game-Theory-aligned concession."

        # Opponent adaptation: tough early-round Boulware defense & stagnant-offer pushback.
        if current_round <= 2 and buyer_offer < current_seller_price and not has_competitor_claim:
            firm_floor = max(min_acceptable_price, target_price)
            firm_price = compute_counter_price(
                action=NegotiationAction.COUNTER_HIGH,
                current_seller_price=current_seller_price,
                buyer_offer=max(buyer_offer, firm_floor),
                min_acceptable_price=min_acceptable_price,
                max_concession_per_turn=min(max_concession_per_turn, 0.10),
            )
            chosen_prop = StrategicProposal(
                action=NegotiationAction.COUNTER_HIGH,
                proposed_price=firm_price,
                rationale=(
                    f"Tough early-round anchoring: holding high value at {format_inr(firm_price)} "
                    f"(demand={demand_index:.2f}, urgency={buyer_desperation:.2f})."
                ),
                confidence=0.90,
            )
            posture = "ANCHOR_FIRM"
            posture_reason = "Early-round value defense protects seller margin against premature discounting."
        elif (
            offer_trend in ("stagnant", "falling")
            and buyer_offer < target_price
            and current_round < max_rounds - 1
            and not has_competitor_claim
        ):
            chosen_prop = StrategicProposal(
                action=NegotiationAction.REJECT,
                proposed_price=current_seller_price,
                rationale=(
                    f"Stagnant/falling buyer movement ({offer_trend}); holding {format_inr(current_seller_price)} "
                    "until buyer improves offer."
                ),
                confidence=0.89,
            )
            posture = "CREDIBLE_REFUSAL"
            posture_reason = "Refusing unilateral concessions while buyer stalls."
        elif has_competitor_claim:
            if competition_index >= 0.55 or verified_alternatives_count > 0:
                comp_action = (
                    NegotiationAction.COUNTER_MEDIUM
                    if current_round < max_rounds - 1
                    else NegotiationAction.COUNTER_LOW
                )
                comp_price = compute_counter_price(
                    action=comp_action,
                    current_seller_price=current_seller_price,
                    buyer_offer=buyer_offer,
                    min_acceptable_price=min_acceptable_price,
                    max_concession_per_turn=max_concession_per_turn,
                )
                # Blend toward Nash floor when ZOPA exists so we don't over-concede on competitor pressure
                if nash_price is not None and nash_price > min_acceptable_price:
                    comp_price = round(max(min_acceptable_price, max(comp_price, nash_price * 0.98)), 2)
                chosen_prop = StrategicProposal(
                    action=comp_action,
                    proposed_price=comp_price,
                    rationale=(
                        f"Verified competitive market pressure: measured counter at {format_inr(comp_price)} "
                        "paired with product differentiation."
                    ),
                    confidence=0.84,
                )
                posture = "EVIDENCE_DEFENSE"
                posture_reason = "Verified market competition triggered evidence-backed counteroffer."
            else:
                posture = "EVIDENCE_DEFENSE"
                posture_reason = "Unverified competitor claim countered with evidence and GT pricing."
        elif rl_proposal.metadata.get("rl_used") and rl_proposal.action != NegotiationAction.ACCEPT:
            # Consult RL strictly as an optional strategic adviser gated by expected payoff.
            rl_price = compute_counter_price(
                action=rl_proposal.action,
                current_seller_price=current_seller_price,
                buyer_offer=buyer_offer,
                min_acceptable_price=min_acceptable_price,
                max_concession_per_turn=max_concession_per_turn,
            )
            rl_fail = transaction_failure_probability(
                proposed_price=rl_price,
                est_buyer_wtp=est_buyer_wtp,
                current_buyer_offer=buyer_offer,
                round_number=current_round,
                max_rounds=max_rounds,
                competition_index=competition_index,
                buyer_desperation=buyer_desperation,
            )
            if rl_proposal.action == NegotiationAction.REJECT:
                rl_fail = min(0.98, rl_fail + 0.18 + 0.04 * current_round)
            rl_payoff = expected_seller_payoff(
                proposed_price=rl_price,
                min_acceptable_price=min_acceptable_price,
                failure_probability=rl_fail,
                walkaway_cost=opp_cost,
            )
            # Adopt RL adviser only if it matches or beats GT expected payoff and respects floor
            if rl_payoff >= gt_payoff * 0.99 and rl_price >= min_acceptable_price:
                chosen_prop = StrategicProposal(
                    action=rl_proposal.action,
                    proposed_price=rl_price,
                    rationale=(
                        f"Agentic (GT + RL Adviser): {rl_proposal.action.value} at {format_inr(rl_price)} "
                        f"(E[payoff]={format_inr(rl_payoff)} vs GT={format_inr(gt_payoff)})."
                    ),
                    confidence=rl_proposal.confidence,
                    metadata={**rl_proposal.metadata, "rl_adviser_adopted": True},
                )
                rl_adopted = True
                posture = (
                    "EVIDENCE_DEFENSE"
                    if evidence_available and concession_velocity < 0.03
                    else "CONTROLLED_CONCESSION"
                )
                posture_reason = "RL adviser action passed GT expected-payoff and margin gates."

        if chosen_prop.action == NegotiationAction.REJECT and posture == "CONTROLLED_CONCESSION":
            posture = "CREDIBLE_REFUSAL"
            posture_reason = "Expected payoff favored holding firm rather than conceding."

        return AgenticDecisionResult(
            proposal=chosen_prop,
            posture=posture,
            posture_reason=posture_reason,
            opportunity_cost=opp_cost,
            rl_adviser_adopted=rl_adopted,
        )
