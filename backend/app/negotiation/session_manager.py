"""Session lifecycle and atomic turn persistence for negotiations."""

import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database.models import (
    Inventory,
    NegotiationMessage,
    NegotiationSession,
    Offer,
    Product,
    SellerConfiguration,
)


@dataclass
class SessionBundle:
    """Loaded negotiation session along with product, inventory, and seller config."""

    session: NegotiationSession
    product: Product
    inventory: Inventory
    seller_config: SellerConfiguration


class SessionManager:
    """Handles creation, retrieval, and atomic turn commits for negotiation sessions."""

    def start_session(
        self,
        db: Session,
        *,
        product_id: uuid.UUID,
        strategy: str = "rule_based",
    ) -> NegotiationSession:
        product = db.scalar(
            select(Product)
            .options(joinedload(Product.inventory), joinedload(Product.seller_config))
            .where(Product.id == product_id, Product.is_active.is_(True))
        )
        if product is None:
            raise LookupError(f"Active product {product_id} not found.")
        if product.inventory is None or product.inventory.quantity_available <= 0:
            raise ValueError(f"Product {product.sku} is currently out of stock.")
        if product.seller_config is None:
            raise ValueError(f"Seller configuration missing for product {product.sku}.")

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
            last_decision_trace={"event": "SESSION_STARTED", "strategy": strategy},
        )
        db.add(session)
        db.flush()

        greeting = (
            f"Welcome to the syndicate node. You're looking at the {product.name} ({product.sku}). "
            f"My asking price is ${asking_price:,.2f}. State your offer."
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
            raise LookupError(f"Negotiation session {session_id} not found.")
        product = session.product
        if product.inventory is None or product.seller_config is None:
            raise ValueError(f"Incomplete inventory/seller configuration for product {product.sku}.")
        return SessionBundle(
            session=session,
            product=product,
            inventory=product.inventory,
            seller_config=product.seller_config,
        )

    def record_turn(
        self,
        db: Session,
        *,
        bundle: SessionBundle,
        round_number: int,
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
    ) -> NegotiationSession:
        session = bundle.session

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

        session.current_round = round_number
        session.current_seller_price = round(seller_price, 2)
        if buyer_offer is not None:
            session.current_buyer_offer = round(buyer_offer, 2)
        session.status = new_status
        session.est_buyer_wtp = est_buyer_wtp
        session.est_buyer_desperation = round(est_buyer_desperation, 4)
        session.last_decision_trace = decision_trace

        if new_status == "ACCEPTED":
            session.agreed_price = round(seller_price, 2)
            if bundle.inventory.quantity_available > 0:
                bundle.inventory.quantity_available -= 1

        db.commit()
        db.refresh(session)
        return session
