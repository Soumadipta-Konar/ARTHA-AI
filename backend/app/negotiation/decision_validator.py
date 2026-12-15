"""Hard financial guardrails validating seller actions and final prices."""

from typing import Optional

from app.negotiation.pricing import compute_counter_price
from app.negotiation.strategy import (
    NegotiationAction,
    StrategicProposal,
    ValidatedDecision,
)


class DecisionValidator:
    """Ensures every negotiation turn obeys floor price, concession, and round limits."""

    def validate(
        self,
        *,
        proposal: StrategicProposal,
        current_seller_price: float,
        buyer_offer: Optional[float],
        min_acceptable_price: float,
        max_concession_per_turn: float,
        current_round: int,
        max_rounds: int,
    ) -> ValidatedDecision:
        action = proposal.action
        was_overridden = False
        override_reason: Optional[str] = None

        # Guardrail 1: Never accept without a valid offer >= min_acceptable_price.
        if action == NegotiationAction.ACCEPT:
            if buyer_offer is None or buyer_offer < min_acceptable_price:
                was_overridden = True
                override_reason = (
                    "Blocked ACCEPT below min_acceptable_price; converted to defensive counter/reject."
                )
                action = (
                    NegotiationAction.REJECT
                    if current_round >= max_rounds
                    else NegotiationAction.COUNTER_LOW
                )

        # Guardrail 2: Final round termination logic.
        if current_round >= max_rounds and action != NegotiationAction.ACCEPT:
            if buyer_offer is not None and buyer_offer >= min_acceptable_price and proposal.action == NegotiationAction.MAKE_CONCESSION:
                return ValidatedDecision(
                    action=NegotiationAction.ACCEPT,
                    final_price=round(buyer_offer, 2),
                    session_status="ACCEPTED",
                    rationale="Accepted permissible final-round offer.",
                    was_overridden=True,
                    override_reason="Final round concession converted to ACCEPT.",
                )

            final_price = compute_counter_price(
                action=NegotiationAction.REJECT,
                current_seller_price=current_seller_price,
                buyer_offer=buyer_offer,
                min_acceptable_price=min_acceptable_price,
                max_concession_per_turn=max_concession_per_turn,
            )
            return ValidatedDecision(
                action=NegotiationAction.REJECT,
                final_price=final_price,
                session_status="FAILED",
                rationale=(
                    proposal.rationale
                    or "Maximum negotiation rounds reached without acceptable agreement."
                ),
                was_overridden=was_overridden,
                override_reason=override_reason,
            )

        if action == NegotiationAction.ACCEPT and buyer_offer is not None:
            return ValidatedDecision(
                action=NegotiationAction.ACCEPT,
                final_price=round(buyer_offer, 2),
                session_status="ACCEPTED",
                rationale=proposal.rationale or "Offer accepted above seller floor.",
                was_overridden=was_overridden,
                override_reason=override_reason,
            )

        final_price = compute_counter_price(
            action=action,
            current_seller_price=current_seller_price,
            buyer_offer=buyer_offer,
            min_acceptable_price=min_acceptable_price,
            max_concession_per_turn=max_concession_per_turn,
            proposed_price=proposal.proposed_price,
        )

        # Guardrail 3: Explicit floor, concession, and ceiling assertions.
        if final_price < min_acceptable_price:
            final_price = round(min_acceptable_price, 2)
            was_overridden = True
            override_reason = "Clamped counteroffer up to min_acceptable_price."
        elif (
            proposal.proposed_price is not None
            and abs(final_price - round(float(proposal.proposed_price), 2)) > 0.01
        ):
            was_overridden = True
            override_reason = (
                override_reason
                or "Clamped proposed price to enforce floor, ceiling, or max_concession_per_turn."
            )

        return ValidatedDecision(
            action=action,
            final_price=final_price,
            session_status="ACTIVE",
            rationale=proposal.rationale,
            was_overridden=was_overridden,
            override_reason=override_reason,
        )
