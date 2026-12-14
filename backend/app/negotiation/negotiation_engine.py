"""Core NegotiationEngine orchestrating turn evaluation, validation, and persistence."""

import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.models import Offer
from app.negotiation.decision_validator import DecisionValidator
from app.negotiation.session_manager import SessionBundle, SessionManager
from app.negotiation.strategy import (
    FixedPriceStrategy,
    NegotiationAction,
    RuleBasedNegotiationStrategy,
    StrategicProposal,
    TurnResult,
    ValidatedDecision,
)

logger = get_logger(__name__)


class NegotiationEngine:
    """Executes turn-by-turn buyer-seller negotiation with strict financial guardrails."""

    def __init__(
        self,
        *,
        session_manager: Optional[SessionManager] = None,
        validator: Optional[DecisionValidator] = None,
        seller_agent: Optional[Any] = None,
        response_generator: Optional[Any] = None,
    ) -> None:
        self.session_manager = session_manager or SessionManager()
        self.validator = validator or DecisionValidator()
        self.seller_agent = seller_agent
        self.response_generator = response_generator
        self._rule_strategy = RuleBasedNegotiationStrategy()
        self._fixed_strategy = FixedPriceStrategy()

    def start_negotiation(
        self,
        db: Session,
        *,
        product_id: uuid.UUID,
        strategy: str = "hybrid",
    ):
        """Initialize and persist a new negotiation session."""
        return self.session_manager.start_session(
            db,
            product_id=product_id,
            strategy=strategy,
        )

    def process_turn(
        self,
        db: Session,
        *,
        session_id: uuid.UUID,
        buyer_message: str,
        buyer_offer: Optional[float] = None,
    ) -> TurnResult:
        """Execute one complete negotiation turn and commit atomically."""
        if buyer_offer is not None and buyer_offer <= 0:
            raise ValueError("Buyer offer must be a positive amount.")

        bundle = self.session_manager.get_session_bundle(db, session_id)
        session = bundle.session

        if session.status != "ACTIVE":
            raise ValueError(
                f"Negotiation session {session_id} is already closed with status '{session.status}'."
            )

        next_round = session.current_round + 1
        if next_round > session.max_rounds:
            raise ValueError(
                f"Negotiation session {session_id} has exceeded max rounds ({session.max_rounds})."
            )

        offer_history = list(
            db.scalars(
                select(Offer)
                .where(Offer.session_id == session.id)
                .order_by(Offer.round_number, Offer.created_at)
            ).all()
        )

        # Delegate to Multi-Agent SellerAgent when attached (Phase 7), else run Phase 3 baseline.
        market_context = None
        allow_bluffing = bool(bundle.seller_config.allow_bluffing)
        if self.seller_agent is not None:
            agent_output = self.seller_agent.evaluate_turn(
                db=db,
                bundle=bundle,
                buyer_message=buyer_message,
                buyer_offer=buyer_offer,
                next_round=next_round,
                offer_history=offer_history,
            )
            proposal: StrategicProposal = agent_output["proposal"]
            est_wtp: Optional[float] = agent_output.get("est_buyer_wtp")
            est_desperation: float = float(agent_output.get("est_buyer_desperation", 0.3))
            gt_snapshot: Dict[str, Any] = agent_output.get("game_theory_snapshot", {})
            rag_chunks: List[Dict[str, Any]] = agent_output.get("retrieved_doc_refs", [])
            extra_trace: Dict[str, Any] = agent_output.get("decision_trace", {})
            market_context = agent_output.get("market_context")
            allow_bluffing = bool(agent_output.get("allow_bluffing", allow_bluffing))
        else:
            proposal = self._baseline_propose(
                bundle=bundle,
                buyer_offer=buyer_offer,
                next_round=next_round,
            )
            est_wtp = self._estimate_simple_wtp(
                buyer_offer=buyer_offer,
                asking_price=float(session.initial_asking_price),
                prev_wtp=session.est_buyer_wtp,
            )
            est_desperation = round(min(0.95, 0.25 + 0.08 * next_round), 4)
            gt_snapshot = {}
            rag_chunks = []
            extra_trace = {"mode": session.active_strategy}

        decision = self.validator.validate(
            proposal=proposal,
            current_seller_price=float(session.current_seller_price),
            buyer_offer=buyer_offer,
            min_acceptable_price=float(bundle.seller_config.min_acceptable_price),
            max_concession_per_turn=float(bundle.seller_config.max_concession_per_turn),
            current_round=next_round,
            max_rounds=session.max_rounds,
        )

        seller_reply = self._generate_reply(
            bundle=bundle,
            decision=decision,
            buyer_message=buyer_message,
            buyer_offer=buyer_offer,
            rag_chunks=rag_chunks,
            market_context=market_context,
            allow_bluffing=allow_bluffing,
        )

        decision_trace = {
            "round": next_round,
            "strategy": session.active_strategy,
            "proposed_action": proposal.action.value,
            "validated_action": decision.action.value,
            "validated_price": decision.final_price,
            "was_overridden": decision.was_overridden,
            "override_reason": decision.override_reason,
            "rationale": decision.rationale,
            **extra_trace,
        }

        updated = self.session_manager.record_turn(
            db,
            bundle=bundle,
            round_number=next_round,
            buyer_message=buyer_message,
            buyer_offer=buyer_offer,
            seller_action=decision.action.value,
            seller_price=decision.final_price,
            new_status=decision.session_status,
            seller_reply=seller_reply,
            est_buyer_wtp=est_wtp,
            est_buyer_desperation=est_desperation,
            game_theory_snapshot=gt_snapshot,
            retrieved_doc_refs=rag_chunks,
            decision_trace=decision_trace,
        )

        logger.info(
            "Session %s round %d: action=%s price=%.2f status=%s",
            updated.id,
            next_round,
            decision.action.value,
            decision.final_price,
            decision.session_status,
        )

        return TurnResult(
            session_id=str(updated.id),
            round_number=next_round,
            status=updated.status,
            buyer_offer=buyer_offer,
            seller_action=decision.action.value,
            seller_price=decision.final_price,
            agreed_price=updated.agreed_price,
            seller_message=seller_reply,
            rationale=decision.rationale,
            retrieved_doc_refs=rag_chunks,
            decision_trace=decision_trace,
        )

    def _baseline_propose(
        self,
        *,
        bundle: SessionBundle,
        buyer_offer: Optional[float],
        next_round: int,
    ) -> StrategicProposal:
        strategy_name = bundle.session.active_strategy
        strategy = (
            self._fixed_strategy
            if strategy_name == "fixed_price"
            else self._rule_strategy
        )
        return strategy.propose(
            current_seller_price=float(bundle.session.current_seller_price),
            buyer_offer=buyer_offer,
            min_acceptable_price=float(bundle.seller_config.min_acceptable_price),
            target_price=float(bundle.seller_config.target_price),
            current_round=next_round,
            max_rounds=bundle.session.max_rounds,
        )

    @staticmethod
    def _estimate_simple_wtp(
        *,
        buyer_offer: Optional[float],
        asking_price: float,
        prev_wtp: Optional[float],
    ) -> Optional[float]:
        if buyer_offer is None:
            return prev_wtp
        inferred = min(asking_price * 1.05, buyer_offer * 1.18)
        if prev_wtp is None:
            return round(inferred, 2)
        return round(max(prev_wtp, inferred), 2)

    def _generate_reply(
        self,
        *,
        bundle: SessionBundle,
        decision: ValidatedDecision,
        buyer_message: str,
        buyer_offer: Optional[float],
        rag_chunks: List[Dict[str, Any]],
        market_context: Optional[Any] = None,
        allow_bluffing: bool = False,
    ) -> str:
        if self.response_generator is not None:
            return self.response_generator.generate(
                product=bundle.product,
                decision=decision,
                buyer_message=buyer_message,
                buyer_offer=buyer_offer,
                rag_chunks=rag_chunks,
                round_number=bundle.session.current_round + 1,
                max_rounds=bundle.session.max_rounds,
                market_context=market_context,
                allow_bluffing=allow_bluffing,
            )
        return self._template_reply(bundle.product.name, decision, buyer_offer)

    @staticmethod
    def _template_reply(
        product_name: str,
        decision: ValidatedDecision,
        buyer_offer: Optional[float],
    ) -> str:
        price_str = f"${decision.final_price:,.2f}"
        if decision.session_status == "ACCEPTED":
            return f"Deal locked. I accept {price_str} for the {product_name}. Transferring encrypted escrow details."
        if decision.session_status == "FAILED":
            return f"We've hit the final cycle without matching terms. {product_name} remains off the table at {price_str}."
        if decision.action == NegotiationAction.REJECT:
            offer_note = f"${buyer_offer:,.2f}" if buyer_offer is not None else "that pitch"
            return f"{offer_note} doesn't clear syndicate minimums for the {product_name}. My firm figure remains {price_str}."
        if decision.action == NegotiationAction.MAKE_CONCESSION:
            return f"You're persistent. I'll make a final strategic concession on the {product_name} down to {price_str}."
        return f"Counteroffer for the {product_name}: {price_str}. Hardware of this grade doesn't move cheaper."
