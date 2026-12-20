"""Negotiation lifecycle, history, and analytics FastAPI routes."""

from collections import defaultdict
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import get_negotiation_engine
from app.api.routes.auth import (
    current_account,
    developer,
    is_effective_developer,
    readable,
    require_owner,
)
from app.core.config import Settings, get_settings
from app.database.models import Account, SessionOwner
from app.api.schemas.negotiation import (
    MessageHistoryItem,
    NegotiationAnalyticsResponse,
    NegotiationHistoryResponse,
    NegotiationSessionResponse,
    OfferHistoryItem,
    PlatformAnalyticsResponse,
    PriceProgressionPoint,
    StartNegotiationRequest,
    StrategyComparisonMetric,
    SubmitOfferRequest,
    TurnOfferResponse,
)
from app.core.security import (
    buyer_safe_rationale,
    sanitize_public_doc_ref,
    sanitize_seller_secrets,
)
from app.database.db import get_db
from app.database.models import (
    NegotiationMessage,
    NegotiationSession,
    Offer,
    Product,
    RLTrainingMetadata,
)
from app.negotiation.negotiation_engine import NegotiationEngine

router = APIRouter(tags=["Negotiations"])


def _scrub_trace_floor_refs(
    trace: Dict[str, Any],
    *,
    min_acceptable_price: Optional[float],
) -> Dict[str, Any]:
    """Strip seller secrets and suppress non-ZOPA/floor-equal Nash references in developer traces."""
    cleaned = sanitize_seller_secrets(dict(trace or {}))
    gt = cleaned.get("game_theory")
    if isinstance(gt, dict):
        gt_copy = dict(gt)
        raw_nash = gt_copy.get("nash_price")
        if not gt_copy.get("zopa_exists") or (
            min_acceptable_price is not None
            and raw_nash is not None
            and float(raw_nash) <= float(min_acceptable_price) + 1e-6
        ):
            gt_copy["nash_price"] = None
        cleaned["game_theory"] = gt_copy
    return cleaned


def _to_session_response(
    session: NegotiationSession,
    *,
    owned: bool,
    is_dev: bool = False,
) -> NegotiationSessionResponse:
    return NegotiationSessionResponse(
        session_id=session.id,
        product_id=session.product_id,
        product_sku=session.product.sku,
        product_name=session.product.name,
        status=session.status,
        active_strategy=session.active_strategy if is_dev else "standard",
        current_round=session.current_round,
        max_rounds=session.max_rounds,
        initial_asking_price=float(session.initial_asking_price),
        current_seller_price=float(session.current_seller_price),
        current_buyer_offer=(
            float(session.current_buyer_offer)
            if session.current_buyer_offer is not None
            else None
        ),
        agreed_price=(
            float(session.agreed_price) if session.agreed_price is not None else None
        ),
        owned=owned,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.post(
    "/negotiations/start",
    response_model=NegotiationSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_negotiation(
    payload: StartNegotiationRequest,
    account: Account = Depends(current_account),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: NegotiationEngine = Depends(get_negotiation_engine),
) -> NegotiationSessionResponse:
    """Start a new negotiation session for an active product."""
    is_dev = is_effective_developer(db, account, settings)
    effective_strategy = payload.strategy if is_dev else "agentic"
    session = engine.start_negotiation(
        db,
        product_id=payload.product_id,
        owner_id=account.id,
        strategy=effective_strategy,
    )

    loaded = db.scalar(
        select(NegotiationSession)
        .options(joinedload(NegotiationSession.product))
        .where(NegotiationSession.id == session.id)
    )
    assert loaded is not None
    return _to_session_response(loaded, owned=True, is_dev=is_dev)


@router.post("/negotiations/{session_id}/offer", response_model=TurnOfferResponse, dependencies=[Depends(require_owner)])
def submit_offer(
    session_id: UUID,
    payload: SubmitOfferRequest,
    account: Account = Depends(current_account),
    idempotency_key_header: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: NegotiationEngine = Depends(get_negotiation_engine),
) -> TurnOfferResponse:
    """Submit a buyer message and optional offer for the next negotiation round."""
    effective_idem = idempotency_key_header or payload.idempotency_key
    is_dev = is_effective_developer(db, account, settings)
    turn = engine.process_turn(
        db,
        session_id=session_id,
        buyer_message=payload.message,
        buyer_offer=payload.offer_amount,
        idempotency_key=effective_idem,
    )

    sanitized_refs = [
        sanitize_seller_secrets(ref) if is_dev else sanitize_public_doc_ref(ref)
        for ref in turn.retrieved_doc_refs
    ]
    return TurnOfferResponse(
        session_id=UUID(turn.session_id),
        round_number=turn.round_number,
        status=turn.status,
        buyer_offer=turn.buyer_offer,
        seller_action=turn.seller_action,
        seller_price=turn.seller_price,
        agreed_price=turn.agreed_price,
        seller_message=turn.seller_message,
        rationale=turn.rationale if is_dev else buyer_safe_rationale(turn.status, turn.seller_action),
        retrieved_doc_refs=sanitized_refs,
        trace_id=turn.trace_id,
        response_source=turn.response_source if is_dev else "assistant",
        fallback_used=turn.fallback_used if is_dev else False,
    )


@router.get("/negotiations", response_model=List[NegotiationSessionResponse])
def list_negotiation_sessions(
    account: Account = Depends(current_account),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> List[NegotiationSessionResponse]:
    """List recent negotiation sessions ordered by last activity (secret-free)."""
    is_dev = is_effective_developer(db, account, settings)
    query = select(NegotiationSession, SessionOwner.account_id).outerjoin(SessionOwner)
    if not is_dev:
        query = query.where(SessionOwner.account_id == account.id)
    sessions = list(
        db.execute(
            query
            .options(joinedload(NegotiationSession.product))
            .order_by(NegotiationSession.updated_at.desc())
            .limit(limit)
        ).all()
    )
    return [_to_session_response(s, owned=owner == account.id, is_dev=is_dev) for s, owner in sessions]


@router.get("/negotiations/{session_id}", response_model=NegotiationSessionResponse)
def get_negotiation_session(
    session_id: UUID,
    account: Account = Depends(readable),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NegotiationSessionResponse:
    """Retrieve current sanitized state of a negotiation session."""
    is_dev = is_effective_developer(db, account, settings)
    session = db.scalar(
        select(NegotiationSession)
        .options(joinedload(NegotiationSession.product))
        .where(NegotiationSession.id == session_id)
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Negotiation session {session_id} not found.",
        )
    owner = db.get(SessionOwner, session_id)
    return _to_session_response(
        session,
        owned=owner is not None and owner.account_id == account.id,
        is_dev=is_dev,
    )


@router.get("/negotiations/{session_id}/history", response_model=NegotiationHistoryResponse)
def get_negotiation_history(
    session_id: UUID,
    account: Account = Depends(readable),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NegotiationHistoryResponse:
    """Retrieve full chronological offers and chat messages for a session."""
    is_dev = is_effective_developer(db, account, settings)
    session = db.scalar(
        select(NegotiationSession)
        .options(
            joinedload(NegotiationSession.offers),
            joinedload(NegotiationSession.messages),
        )
        .where(NegotiationSession.id == session_id)
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Negotiation session {session_id} not found.",
        )

    offers = [
        OfferHistoryItem(
            round_number=o.round_number,
            actor=o.actor,
            amount=float(o.amount) if o.amount is not None else None,
            action_taken=o.action_taken,
            created_at=o.created_at,
        )
        for o in session.offers
    ]
    messages = [
        MessageHistoryItem(
            round_number=m.round_number,
            sender=m.sender,
            content=m.content,
            retrieved_doc_refs=[
                sanitize_seller_secrets(r) if is_dev else sanitize_public_doc_ref(r)
                for r in (m.retrieved_doc_refs or [])
            ],
            created_at=m.created_at,
        )
        for m in session.messages
    ]

    return NegotiationHistoryResponse(
        session_id=session.id,
        status=session.status,
        offers=offers,
        messages=messages,
    )


@router.get("/negotiations/{session_id}/trace")
def get_negotiation_trace(
    session_id: UUID,
    account: Account = Depends(readable),
    role: str = Query(default="buyer", pattern="^(buyer|developer)$"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Return role-filtered evidence or developer LangGraph execution trace."""
    if role == "developer":
        developer(account, db, settings)
    session = db.scalar(
        select(NegotiationSession)
        .options(
            joinedload(NegotiationSession.product).joinedload(Product.seller_config),
            joinedload(NegotiationSession.offers),
            joinedload(NegotiationSession.messages),
        )
        .where(NegotiationSession.id == session_id)
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Negotiation session {session_id} not found.",
        )

    min_floor = (
        float(session.product.seller_config.min_acceptable_price)
        if session.product and session.product.seller_config
        else None
    )
    raw_trace = _scrub_trace_floor_refs(
        dict(session.last_decision_trace or {}),
        min_acceptable_price=min_floor,
    )
    seen_chunks = set()
    retrieved_docs: List[Dict[str, Any]] = []
    for msg in session.messages:
        for ref in msg.retrieved_doc_refs or []:
            cid = ref.get("chunk_id") or f"{ref.get('doc_key')}:{ref.get('section')}"
            if cid in seen_chunks:
                continue
            seen_chunks.add(cid)
            retrieved_docs.append(
                sanitize_seller_secrets(dict(ref))
                if role == "developer"
                else sanitize_public_doc_ref(dict(ref))
            )

    offer_timeline = [
        {
            "round_number": o.round_number,
            "actor": o.actor,
            "amount": float(o.amount) if o.amount is not None else None,
            "action_taken": o.action_taken,
            "created_at": o.created_at.isoformat(),
        }
        for o in session.offers
    ]

    if role == "buyer":
        return {
            "session_id": str(session.id),
            "role": "buyer",
            "status": session.status,
            "active_strategy": "standard",
            "guardrail_verified": True,
            "rag_chunks_count": len(retrieved_docs),
            "retrieved_doc_refs": retrieved_docs,
            "offer_timeline": offer_timeline,
        }

    return {
        "session_id": str(session.id),
        "role": "developer",
        "status": session.status,
        "active_strategy": session.active_strategy,
        "guardrail_verified": True,
        "decision_trace": raw_trace,
        "strategic_memory": sanitize_seller_secrets(dict(session.strategic_memory or {})),
        "retrieved_doc_refs": retrieved_docs,
        "offer_timeline": offer_timeline,
    }


@router.get("/negotiations/{session_id}/analytics", response_model=NegotiationAnalyticsResponse, dependencies=[Depends(developer)])
def get_negotiation_analytics(
    session_id: UUID,
    db: Session = Depends(get_db),
) -> NegotiationAnalyticsResponse:
    """Return price progression, behavioral estimates, and post-game XAI trace (secret-free)."""
    session = db.scalar(
        select(NegotiationSession)
        .options(
            joinedload(NegotiationSession.product).joinedload(Product.seller_config),
            joinedload(NegotiationSession.offers),
            joinedload(NegotiationSession.messages),
        )
        .where(NegotiationSession.id == session_id)
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Negotiation session {session_id} not found.",
        )

    # Build round-indexed progression starting at Round 0 asking price.
    rounds_map: Dict[int, PriceProgressionPoint] = {
        0: PriceProgressionPoint(
            round_number=0,
            buyer_offer=None,
            seller_price=float(session.initial_asking_price),
            seller_action="OPEN_ASK",
            nash_price=None,
        )
    }

    min_floor = (
        float(session.product.seller_config.min_acceptable_price)
        if session.product and session.product.seller_config
        else None
    )
    for offer in session.offers:
        pt = rounds_map.setdefault(
            offer.round_number,
            PriceProgressionPoint(round_number=offer.round_number),
        )
        if offer.actor == "buyer" and offer.amount is not None:
            pt.buyer_offer = float(offer.amount)
        elif offer.actor == "seller":
            pt.seller_price = float(offer.amount) if offer.amount is not None else None
            pt.seller_action = offer.action_taken
            snap = offer.game_theory_snapshot or {}
            raw_nash = snap.get("nash_price")
            if (
                snap.get("zopa_exists") is True
                and raw_nash is not None
                and (min_floor is None or float(raw_nash) > min_floor + 1e-6)
            ):
                pt.nash_price = float(raw_nash)

    progression = [rounds_map[r] for r in sorted(rounds_map.keys())]

    seen_chunks = set()
    retrieved_docs: List[Dict[str, Any]] = []
    for msg in session.messages:
        for ref in msg.retrieved_doc_refs or []:
            cid = ref.get("chunk_id") or f"{ref.get('doc_key')}:{ref.get('section')}"
            if cid in seen_chunks:
                continue
            seen_chunks.add(cid)
            retrieved_docs.append(sanitize_seller_secrets(dict(ref)))

    return NegotiationAnalyticsResponse(
        session_id=session.id,
        product_name=session.product.name,
        product_sku=session.product.sku,
        status=session.status,
        active_strategy=session.active_strategy,
        current_round=session.current_round,
        max_rounds=session.max_rounds,
        initial_asking_price=float(session.initial_asking_price),
        final_or_current_price=float(session.current_seller_price),
        agreed_price=float(session.agreed_price) if session.agreed_price is not None else None,
        est_buyer_wtp=session.est_buyer_wtp,
        est_buyer_desperation=float(session.est_buyer_desperation),
        price_progression=progression,
        last_decision_trace=_scrub_trace_floor_refs(
            dict(session.last_decision_trace or {}),
            min_acceptable_price=min_floor,
        ),
        strategic_memory=sanitize_seller_secrets(dict(session.strategic_memory or {})),
        retrieved_documents=retrieved_docs,
    )


@router.get("/analytics/summary", response_model=PlatformAnalyticsResponse, dependencies=[Depends(developer)])
def get_platform_analytics(db: Session = Depends(get_db)) -> PlatformAnalyticsResponse:
    """Return global marketplace performance and real RL training metrics (secret-free)."""
    sessions = list(
        db.scalars(
            select(NegotiationSession).options(
                joinedload(NegotiationSession.product).joinedload(Product.seller_config)
            )
        ).all()
    )

    total = len(sessions)
    accepted = [s for s in sessions if s.status == "ACCEPTED"]
    failed = [s for s in sessions if s.status == "FAILED"]
    active = [s for s in sessions if s.status == "ACTIVE"]

    closed_count = len(accepted) + len(failed)
    success_rate = round(len(accepted) / closed_count, 4) if closed_count > 0 else 0.0

    def _session_profit(s: NegotiationSession) -> float:
        if s.status != "ACCEPTED" or s.agreed_price is None:
            return 0.0
        cost = float(s.product.seller_config.cost_basis) if s.product and s.product.seller_config else 0.0
        return round(float(s.agreed_price) - cost, 2)

    total_profit = round(sum(_session_profit(s) for s in accepted), 2)
    avg_price = (
        round(sum(float(s.agreed_price) for s in accepted if s.agreed_price is not None) / len(accepted), 2)
        if accepted
        else 0.0
    )
    avg_rounds = (
        round(sum(s.current_round for s in sessions) / total, 2)
        if total > 0
        else 0.0
    )

    by_strat: Dict[str, List[NegotiationSession]] = defaultdict(list)
    for s in sessions:
        by_strat[s.active_strategy].append(s)

    breakdown: List[StrategyComparisonMetric] = []
    for strat_name, items in sorted(by_strat.items()):
        acc = [i for i in items if i.status == "ACCEPTED"]
        fail = [i for i in items if i.status == "FAILED"]
        denom = len(acc) + len(fail)
        breakdown.append(
            StrategyComparisonMetric(
                strategy=strat_name,
                sessions_count=len(items),
                accepted_count=len(acc),
                success_rate=round(len(acc) / denom, 4) if denom > 0 else 0.0,
                avg_selling_price=(
                    round(sum(float(i.agreed_price) for i in acc if i.agreed_price is not None) / len(acc), 2)
                    if acc
                    else 0.0
                ),
                avg_rounds=round(sum(i.current_round for i in items) / len(items), 2),
                total_realized_profit=round(sum(_session_profit(i) for i in acc), 2),
            )
        )

    rl_runs = db.scalars(
        select(RLTrainingMetadata).order_by(RLTrainingMetadata.trained_at.desc()).limit(5)
    ).all()
    rl_payload = [
        {
            "run_name": r.run_name,
            "algorithm": r.algorithm,
            "episodes": r.episodes,
            "random_seed": r.random_seed,
            "final_avg_reward": r.final_avg_reward,
            "success_rate": r.success_rate,
            "hyperparameters": r.hyperparameters,
            "evaluation_summary": r.evaluation_summary,
            "trained_at": r.trained_at.isoformat(),
        }
        for r in rl_runs
    ]

    return PlatformAnalyticsResponse(
        total_sessions=total,
        accepted_sessions=len(accepted),
        failed_sessions=len(failed),
        active_sessions=len(active),
        transaction_success_rate=success_rate,
        total_realized_profit=total_profit,
        avg_selling_price=avg_price,
        avg_rounds=avg_rounds,
        strategy_breakdown=breakdown,
        rl_training_runs=rl_payload,
    )
