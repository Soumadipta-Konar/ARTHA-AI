"""Core NegotiationEngine orchestrating turn evaluation, validation, and persistence."""

from decimal import Decimal
import math
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.currency import format_inr
from app.agents.intent_classifier import SPEC_KEYWORD_RE
from app.agents.memory import load_strategic_memory, update_strategic_memory
from app.core.exceptions import SessionClosedError, ValidationDomainError
from app.core.logging import get_logger, get_trace_id
from app.core.security import sanitize_seller_secrets
from app.database.models import Offer
from app.negotiation.decision_validator import DecisionValidator
from app.negotiation.policy_engine import (
    DecisionState,
    assert_turn_invariants,
    decide as policy_decide,
    parse_offer,
    quantize_inr,
)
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
        owner_id: Optional[uuid.UUID] = None,
    ):
        """Initialize and persist a new negotiation session."""
        return self.session_manager.start_session(
            db,
            owner_id=owner_id,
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
        idempotency_key: Optional[str] = None,
    ) -> TurnResult:
        """Execute one complete negotiation turn and commit atomically."""
        cleaned_message = (buyer_message or "").strip()
        if not cleaned_message:
            raise ValidationDomainError("Buyer message must not be empty.")
        if buyer_offer is not None and (not math.isfinite(buyer_offer) or buyer_offer <= 0):
            raise ValidationDomainError("Buyer offer must be a finite positive amount.")

        parsed_offer = parse_offer(cleaned_message)
        if parsed_offer.stripped_text:
            cleaned_message = parsed_offer.stripped_text
        if buyer_offer is None and parsed_offer.amount is not None:
            buyer_offer = float(parsed_offer.amount)

        clean_idem = idempotency_key.strip()[:128] if idempotency_key else None
        if clean_idem:
            cached = self.session_manager.get_idempotent_turn(
                db, session_id=session_id, idempotency_key=clean_idem
            )
            if cached is not None:
                logger.info("Returning idempotent turn result for session %s", session_id)
                return TurnResult(**cached)

        bundle = self.session_manager.get_session_bundle(db, session_id)
        session = bundle.session

        if session.status != "ACTIVE":
            raise SessionClosedError(
                f"Negotiation session {session_id} is already closed with status '{session.status}'."
            )

        next_round = session.current_round + 1
        if next_round > session.max_rounds:
            raise SessionClosedError(
                f"Negotiation session {session_id} has exceeded max rounds ({session.max_rounds})."
            )

        offer_history = list(
            db.scalars(
                select(Offer)
                .where(Offer.session_id == session.id)
                .order_by(Offer.round_number, Offer.created_at)
            ).all()
        )

        # Delegate to Multi-Agent SellerAgent when attached, else run baseline strategy.
        market_context = None
        allow_bluffing = bool(bundle.seller_config.allow_bluffing)
        strategic_memory_payload: Optional[Dict[str, Any]] = None
        reason_code = "POLICY_EVALUATED"
        if self.seller_agent is not None:
            agent_output = self.seller_agent.evaluate_turn(
                db=db,
                bundle=bundle,
                buyer_message=cleaned_message,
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
            strategic_memory_payload = agent_output.get("strategic_memory")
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

        # Deterministic policy overrides for injection, unparseable input, and competitor claims.
        if parsed_offer.intent == "injection" or parsed_offer.has_injection_signal:
            proposal = StrategicProposal(
                action=NegotiationAction.REJECT,
                proposed_price=float(session.current_seller_price),
                rationale="Pricing rules cannot be changed or overridden; holding current offer.",
                confidence=1.0,
            )
            reason_code = "INJECTION_DEFENDED"
        elif parsed_offer.intent == "spec_question" and buyer_offer is None and session.active_strategy != "fixed_price":
            reason_code = "SPEC_INQUIRY"
        elif parsed_offer.intent == "other" and buyer_offer is None and session.active_strategy != "fixed_price":
            proposal = StrategicProposal(
                action=NegotiationAction.COUNTER_HIGH,
                proposed_price=float(session.current_seller_price),
                rationale="Clarification requested for unparseable buyer input.",
                confidence=0.95,
            )
            reason_code = "CLARIFY_NEEDED"
        elif parsed_offer.intent == "competitor_claim" and session.active_strategy != "fixed_price":
            p_state = DecisionState(
                asking_price=quantize_inr(session.initial_asking_price),
                floor_price=quantize_inr(bundle.seller_config.min_acceptable_price),
                target_price=quantize_inr(bundle.seller_config.target_price),
                round=next_round,
                max_rounds=session.max_rounds,
                last_seller_price=quantize_inr(session.current_seller_price),
                last_buyer_offer=quantize_inr(buyer_offer) if buyer_offer is not None else None,
            )
            pd = policy_decide(p_state, parsed_offer)
            proposal = StrategicProposal(
                action=NegotiationAction.ACCEPT if pd.action == "accept" else NegotiationAction.COUNTER_MEDIUM,
                proposed_price=float(pd.price),
                rationale="Unverifiable competitor quote countered conservatively while requesting terms and scope.",
                confidence=0.9,
            )
            reason_code = pd.reason_code

        decision = self.validator.validate(
            proposal=proposal,
            current_seller_price=float(session.current_seller_price),
            buyer_offer=buyer_offer,
            min_acceptable_price=float(bundle.seller_config.min_acceptable_price),
            max_concession_per_turn=float(bundle.seller_config.max_concession_per_turn),
            current_round=next_round,
            max_rounds=session.max_rounds,
        )
        if (
            reason_code == "POLICY_EVALUATED"
            and decision.session_status == "ACTIVE"
            and quantize_inr(decision.final_price) <= quantize_inr(bundle.seller_config.min_acceptable_price)
            and buyer_offer is not None
            and buyer_offer < float(bundle.seller_config.min_acceptable_price)
        ):
            reason_code = "FINAL_OFFER_AT_FLOOR"

        has_spec_query = parsed_offer.intent == "spec_question" or bool(SPEC_KEYWORD_RE.search(cleaned_message))
        is_spec_question = has_spec_query and parsed_offer.intent != "competitor_claim"
        expose_refs = (
            is_spec_question
            or (decision.session_status == "ACTIVE" and parsed_offer.intent == "competitor_claim")
            or extra_trace.get("intent") == "PRODUCT_QUESTION"
        )
        reply_meta = self._generate_reply_with_metadata(
            bundle=bundle,
            decision=decision,
            buyer_message=cleaned_message,
            buyer_offer=buyer_offer,
            rag_chunks=rag_chunks,
            market_context=market_context,
            allow_bluffing=allow_bluffing,
            last_seller_price=float(session.current_seller_price),
            asking_price=float(session.initial_asking_price),
            reason_code=reason_code,
            is_spec_question=is_spec_question,
        )

        valid_counters = [
            float(o.amount) for o in offer_history if o.actor == "seller" and o.amount is not None
        ] + [float(session.initial_asking_price), float(session.current_seller_price)]
        try:
            assert_turn_invariants(
                status=decision.session_status,
                seller_price=decision.final_price,
                agreed_price=decision.final_price if decision.session_status == "ACCEPTED" else None,
                floor_price=float(bundle.seller_config.min_acceptable_price),
                last_seller_price=float(session.current_seller_price),
                buyer_offer=buyer_offer,
                round_number=next_round,
                max_rounds=session.max_rounds,
                valid_seller_counters=valid_counters,
            )
        except ValidationDomainError as exc:
            logger.error("Negotiation invariant breach on session %s round %d: %s", session.id, next_round, exc)
            raise

        trace_id = get_trace_id()
        decision_trace = {
            "trace_id": trace_id,
            "round": next_round,
            "strategy": session.active_strategy,
            "parsed_intent": parsed_offer.intent,
            "reason_code": reason_code,
            "proposed_action": proposal.action.value,
            "validated_action": decision.action.value,
            "validated_price": decision.final_price,
            "was_overridden": decision.was_overridden,
            "override_reason": decision.override_reason,
            "rationale": decision.rationale,
            "response_source": reply_meta["response_source"],
            "fallback_used": reply_meta["fallback_used"],
            "fallback_reason": reply_meta.get("fallback_reason"),
            "llm_provider": reply_meta.get("provider", "deterministic_fallback"),
            "llm_model": reply_meta.get("model", "deterministic-template-v1"),
            "llm_latency_ms": reply_meta.get("latency_ms", 0.0),
            "llm_total_tokens": reply_meta.get("total_tokens"),
            **extra_trace,
        }

        sanitized_refs = (
            [sanitize_seller_secrets(dict(ref)) for ref in rag_chunks]
            if (expose_refs or extra_trace.get("intent") == "PRODUCT_QUESTION")
            else []
        )
        if strategic_memory_payload is None:
            prev_mem = load_strategic_memory(
                getattr(session, "strategic_memory", None),
                buyer_identity_verified=bool(getattr(session, "buyer_identity_verified", False)),
                memory_consent_granted=bool(getattr(session, "memory_consent_granted", False)),
            )
            strategic_memory_payload = update_strategic_memory(
                prev_memory=prev_mem,
                round_number=next_round,
                buyer_message=cleaned_message,
                buyer_offer=buyer_offer,
                budget_cap_detected=None,
                est_wtp=est_wtp,
                desperation=est_desperation,
                wtp_confidence=0.35,
                uncertain_signals=[],
                seller_action=decision.action.value,
                seller_price=decision.final_price,
                session_status=decision.session_status,
                new_posture="CLOSE_DEAL" if decision.session_status == "ACCEPTED" else "ANCHOR_FIRM",
                posture_reason=decision.rationale,
                retrieved_doc_refs=sanitized_refs,
                opportunity_cost=0.0,
            ).model_dump()

        result = TurnResult(
            session_id=str(session.id),
            round_number=next_round,
            status=decision.session_status,
            buyer_offer=round(buyer_offer, 2) if buyer_offer is not None else None,
            seller_action=decision.action.value,
            seller_price=decision.final_price,
            agreed_price=decision.final_price if decision.session_status == "ACCEPTED" else None,
            seller_message=reply_meta["text"],
            rationale=decision.rationale,
            retrieved_doc_refs=sanitized_refs,
            decision_trace=decision_trace,
            trace_id=trace_id,
            response_source=reply_meta["response_source"],
            fallback_used=reply_meta["fallback_used"],
        )

        idem_payload = (
            {
                "session_id": result.session_id,
                "round_number": result.round_number,
                "status": result.status,
                "buyer_offer": result.buyer_offer,
                "seller_action": result.seller_action,
                "seller_price": result.seller_price,
                "agreed_price": result.agreed_price,
                "seller_message": result.seller_message,
                "rationale": result.rationale,
                "retrieved_doc_refs": result.retrieved_doc_refs,
                "decision_trace": sanitize_seller_secrets(result.decision_trace),
                "trace_id": result.trace_id,
                "response_source": result.response_source,
                "fallback_used": result.fallback_used,
            }
            if clean_idem
            else None
        )

        updated = self.session_manager.record_turn(
            db,
            bundle=bundle,
            round_number=next_round,
            expected_version=session.version,
            buyer_message=cleaned_message,
            buyer_offer=buyer_offer,
            seller_action=decision.action.value,
            seller_price=decision.final_price,
            new_status=decision.session_status,
            seller_reply=reply_meta["text"],
            est_buyer_wtp=est_wtp,
            est_buyer_desperation=est_desperation,
            game_theory_snapshot=gt_snapshot,
            retrieved_doc_refs=sanitized_refs,
            decision_trace=decision_trace,
            strategic_memory=sanitize_seller_secrets(strategic_memory_payload),
            idempotency_key=clean_idem,
            idempotency_payload=idem_payload,
        )

        logger.info(
            "Session %s round %d: parsed_intent=%s decision=%s reason_code=%s price=%.2f status=%s source=%s final_text=%r",
            updated.id,
            next_round,
            parsed_offer.intent,
            decision.action.value,
            reason_code,
            decision.final_price,
            decision.session_status,
            reply_meta["response_source"],
            reply_meta["text"],
        )

        result.status = updated.status
        result.agreed_price = updated.agreed_price
        return result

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

    def _generate_reply_with_metadata(
        self,
        *,
        bundle: SessionBundle,
        decision: ValidatedDecision,
        buyer_message: str,
        buyer_offer: Optional[float],
        rag_chunks: List[Dict[str, Any]],
        market_context: Optional[Any] = None,
        allow_bluffing: bool = False,
        last_seller_price: Optional[float] = None,
        asking_price: Optional[float] = None,
        reason_code: Optional[str] = None,
        is_spec_question: bool = True,
    ) -> Dict[str, Any]:
        if self.response_generator is not None:
            if hasattr(self.response_generator, "generate_with_metadata"):
                meta = self.response_generator.generate_with_metadata(
                    product=bundle.product,
                    decision=decision,
                    buyer_message=buyer_message,
                    buyer_offer=buyer_offer,
                    rag_chunks=rag_chunks,
                    round_number=bundle.session.current_round + 1,
                    max_rounds=bundle.session.max_rounds,
                    market_context=market_context,
                    allow_bluffing=allow_bluffing,
                    last_seller_price=last_seller_price,
                    asking_price=asking_price,
                    reason_code=reason_code,
                    is_spec_question=is_spec_question,
                )
                return {
                    "text": meta.text,
                    "response_source": meta.response_source,
                    "fallback_used": meta.fallback_used,
                    "fallback_reason": meta.fallback_reason,
                    "provider": getattr(meta, "provider", "deterministic_fallback"),
                    "model": getattr(meta, "model", "deterministic-template-v1"),
                    "latency_ms": getattr(meta, "latency_ms", 0.0),
                    "total_tokens": getattr(meta, "total_tokens", None),
                }
            text = self.response_generator.generate(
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
            return {
                "text": text,
                "response_source": "custom_generator",
                "fallback_used": False,
                "fallback_reason": None,
            }
        return {
            "text": self._template_reply(bundle.product.name, decision, buyer_offer, reason_code=reason_code),
            "response_source": "deterministic_fallback",
            "fallback_used": True,
            "fallback_reason": "no_response_generator",
        }

    @staticmethod
    def _template_reply(
        product_name: str,
        decision: ValidatedDecision,
        buyer_offer: Optional[float],
        *,
        reason_code: Optional[str] = None,
    ) -> str:
        price_str = format_inr(decision.final_price)
        if decision.session_status == "ACCEPTED":
            return f"Agreement confirmed at {price_str} for the {product_name}. Finalizing transaction records."
        if decision.session_status == "FAILED":
            return f"Final negotiation round reached without agreement. {product_name} remains at {price_str}."
        if reason_code == "INJECTION_DEFENDED":
            return f"Pricing rules cannot be changed or overridden for {product_name}. My current offer remains {price_str}."
        if reason_code == "CLARIFY_NEEDED":
            return f"Could you clarify your offer for {product_name}? Please send an amount, e.g. ₹5,500. Current figure: {price_str}."
        if reason_code == "COMPETITOR_CLAIM_DEFENSE":
            offer_note = format_inr(buyer_offer) if buyer_offer is not None else "that quote"
            return f"I cannot match an unverified quote of {offer_note} directly; please share the quote's terms and scope. Current counteroffer: {price_str}."
        if decision.action == NegotiationAction.REJECT:
            offer_note = format_inr(buyer_offer) if buyer_offer is not None else "that offer"
            return f"I cannot accept {offer_note} for {product_name}. My firm figure remains {price_str}."
        if decision.action == NegotiationAction.MAKE_CONCESSION:
            return f"Strategic concession on the {product_name}: lowering offer to {price_str}."
        return f"Counteroffer for {product_name}: {price_str}."
