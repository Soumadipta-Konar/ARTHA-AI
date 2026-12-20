"""Session lifecycle, optimistic concurrency, idempotency, and atomic persistence."""

import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.currency import format_inr
from app.core.exceptions import (
    ConcurrentModificationError,
    OutOfStockError,
    ResourceNotFoundError,
    ValidationDomainError,
)
from app.database.models import (
    Inventory,
    NegotiationMessage,
    NegotiationSession,
    Offer,
    Product,
    SellerConfiguration,
    SessionOwner,
    TurnIdempotency,
)


@dataclass
class SessionBundle:
    """Loaded negotiation session along with product, inventory, and seller config."""

    session: NegotiationSession
    product: Product
    inventory: Inventory
    seller_config: SellerConfiguration


class SessionManager:
    """Handles creation, retrieval, concurrency locks, and atomic turn commits."""

    def start_session(
        self,
        db: Session,
        *,
        product_id: uuid.UUID,
        strategy: str = "rule_based",
        owner_id: Optional[uuid.UUID] = None,
    ) -> NegotiationSession:
        product = db.scalar(
            select(Product)
            .options(joinedload(Product.inventory), joinedload(Product.seller_config))
            .where(Product.id == product_id, Product.is_active.is_(True))
        )
        if product is None:
            raise ResourceNotFoundError(f"Active product {product_id} not found.")
        if product.inventory is None or product.inventory.quantity_available <= 0:
            raise OutOfStockError(f"Product {product.sku} is currently out of stock.")
        if product.seller_config is None:
            raise ValidationDomainError(f"Seller configuration missing for product {product.sku}.")

        asking_price = round(float(product.list_asking_price), 2)
        session = NegotiationSession(
            product_id=product.id,
            status="ACTIVE",
            active_strategy=strategy,
            current_round=0,
            max_rounds=product.seller_config.max_rounds,
            initial_asking_price=asking_price,
            current_seller_price=asking_price,
            est_buyer_desperation=0.3,
            version=1,
            last_decision_trace={"event": "SESSION_STARTED", "strategy": strategy},
        )
        try:
            db.add(session)
            db.flush()
            if owner_id is not None:
                db.add(SessionOwner(session_id=session.id, account_id=owner_id))

            greeting = (
                f"Negotiation session opened for {product.name} ({product.sku}). "
                f"Current asking price is {format_inr(asking_price)}. Submit your offer or specification question."
            )
            db.add(
                NegotiationMessage(
                    session_id=session.id,
                    round_number=0,
                    sender="seller",
                    content=greeting,
                    retrieved_doc_refs=[],
                )
            )
            db.commit()
            db.refresh(session)
            return session
        except Exception:
            db.rollback()
            raise

    def get_session_bundle(self, db: Session, session_id: uuid.UUID) -> SessionBundle:
        session = db.scalar(
            select(NegotiationSession)
            .options(
                joinedload(NegotiationSession.product).joinedload(Product.inventory),
                joinedload(NegotiationSession.product).joinedload(Product.seller_config),
            )
            .where(NegotiationSession.id == session_id)
        )
        if session is None:
            raise ResourceNotFoundError(f"Negotiation session {session_id} not found.")
        product = session.product
        if product.inventory is None or product.seller_config is None:
            raise ValidationDomainError(
                f"Incomplete inventory/seller configuration for product {product.sku}."
            )
        return SessionBundle(
            session=session,
            product=product,
            inventory=product.inventory,
            seller_config=product.seller_config,
        )

    def get_idempotent_turn(
        self,
        db: Session,
        *,
        session_id: uuid.UUID,
        idempotency_key: str,
    ) -> Optional[Dict[str, Any]]:
        """Return previously persisted turn response for (session_id, idempotency_key) if any."""
        record = db.scalar(
            select(TurnIdempotency).where(
                TurnIdempotency.session_id == session_id,
                TurnIdempotency.idempotency_key == idempotency_key,
            )
        )
        return dict(record.response_payload) if record is not None else None

    def record_turn(
        self,
        db: Session,
        *,
        bundle: SessionBundle,
        round_number: int,
        expected_version: int,
        buyer_message: str,
        buyer_offer: Optional[float],
        seller_action: str,
        seller_price: float,
        new_status: str,
        seller_reply: str,
        est_buyer_wtp: Optional[float],
        est_buyer_desperation: float,
        game_theory_snapshot: Dict[str, Any],
        retrieved_doc_refs: List[Dict[str, Any]],
        decision_trace: Dict[str, Any],
        strategic_memory: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
        idempotency_payload: Optional[Dict[str, Any]] = None,
    ) -> NegotiationSession:
        session = bundle.session

        try:
            # 1. If deal is accepted, atomically reserve/decrement available stock first.
            if new_status == "ACCEPTED":
                inv_res = db.execute(
                    update(Inventory)
                    .where(
                        Inventory.product_id == bundle.product.id,
                        Inventory.quantity_available > 0,
                    )
                    .values(quantity_available=Inventory.quantity_available - 1)
                )
                if inv_res.rowcount != 1:
                    db.rollback()
                    raise OutOfStockError(
                        f"Product {bundle.product.sku} has no remaining stock for acceptance."
                    )

            # 2. Optimistically lock and advance session state only if version & ACTIVE match.
            sess_values: Dict[str, Any] = {
                "current_round": round_number,
                "current_seller_price": round(seller_price, 2),
                "status": new_status,
                "est_buyer_wtp": est_buyer_wtp,
                "est_buyer_desperation": round(est_buyer_desperation, 4),
                "last_decision_trace": decision_trace,
                "version": expected_version + 1,
            }
            if buyer_offer is not None:
                sess_values["current_buyer_offer"] = round(buyer_offer, 2)
            if strategic_memory is not None:
                sess_values["strategic_memory"] = strategic_memory
            if new_status == "ACCEPTED":
                sess_values["agreed_price"] = round(seller_price, 2)

            sess_res = db.execute(
                update(NegotiationSession)
                .where(
                    NegotiationSession.id == session.id,
                    NegotiationSession.version == expected_version,
                    NegotiationSession.status == "ACTIVE",
                )
                .values(**sess_values)
            )
            if sess_res.rowcount != 1:
                db.rollback()
                raise ConcurrentModificationError(
                    f"Negotiation session {session.id} was updated concurrently; please refresh and retry."
                )

            # 3. Record messages, offers, and optional idempotency record in the same transaction.
            db.add(
                NegotiationMessage(
                    session_id=session.id,
                    round_number=round_number,
                    sender="buyer",
                    content=buyer_message,
                    retrieved_doc_refs=[],
                )
            )
            db.add(
                Offer(
                    session_id=session.id,
                    round_number=round_number,
                    actor="buyer",
                    amount=round(buyer_offer, 2) if buyer_offer is not None else None,
                    action_taken="OFFER" if buyer_offer is not None else "INQUIRY",
                    game_theory_snapshot={},
                )
            )
            db.add(
                Offer(
                    session_id=session.id,
                    round_number=round_number,
                    actor="seller",
                    amount=round(seller_price, 2),
                    action_taken=seller_action,
                    game_theory_snapshot=game_theory_snapshot,
                )
            )
            db.add(
                NegotiationMessage(
                    session_id=session.id,
                    round_number=round_number,
                    sender="seller",
                    content=seller_reply,
                    retrieved_doc_refs=retrieved_doc_refs,
                )
            )

            if idempotency_key:
                db.add(
                    TurnIdempotency(
                        session_id=session.id,
                        idempotency_key=idempotency_key,
                        round_number=round_number,
                        response_payload=idempotency_payload or {},
                    )
                )

            db.commit()
            db.expire_all()
            refreshed = db.scalar(
                select(NegotiationSession).where(NegotiationSession.id == session.id)
            )
            assert refreshed is not None
            return refreshed
        except IntegrityError as exc:
            db.rollback()
            raise ConcurrentModificationError(
                f"Duplicate or concurrent offer detected for session {session.id} round {round_number}."
            ) from exc
        except Exception:
            db.rollback()
            raise
