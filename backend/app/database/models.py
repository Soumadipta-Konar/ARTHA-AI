"""SQLAlchemy ORM models for transactional state, Hybrid RAG, and RL metadata."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.db import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


JSONType = JSON().with_variant(JSONB, "postgresql")


class Account(Base):
    __tablename__ = "artha_accounts"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(48), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="buyer")
    external_identities: Mapped[List["ExternalIdentity"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )


class ExternalIdentity(Base):
    """Verified external OIDC/OAuth identity linked to an account (no automatic linking)."""

    __tablename__ = "artha_external_identities"
    __table_args__ = (
        UniqueConstraint("issuer", "subject", name="uq_external_identity_issuer_subject"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("artha_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="google")
    issuer: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hosted_domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    account: Mapped["Account"] = relationship(back_populates="external_identities")


class LoginSession(Base):
    __tablename__ = "artha_logins"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("artha_accounts.id", ondelete="CASCADE"), index=True)
    expires: Mapped[int] = mapped_column(Integer, index=True)


class SessionOwner(Base):
    __tablename__ = "negotiation_owners"
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("negotiation_sessions.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("artha_accounts.id"), index=True)


class VectorType(TypeDecorator):
    """Dialect-aware vector column: pgvector Vector(dim) on Postgres, JSON list on SQLite."""

    impl = JSON
    cache_ok = True
    comparator_factory = Vector.comparator_factory

    def __init__(self, dim: int = 384) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Vector(self.dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return [float(x) for x in value]
        return [float(x) for x in value]

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return [float(x) for x in value]


class SearchVectorType(TypeDecorator):
    """Dialect-aware FTS column: TSVECTOR on Postgres, Text fallback on SQLite."""

    impl = Text
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(TSVECTOR())
        return dialect.type_descriptor(Text())


class Product(Base):
    """Public marketplace product catalog record."""

    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    specifications: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    base_market_price: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    list_asking_price: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    inventory: Mapped[Optional["Inventory"]] = relationship(
        back_populates="product", uselist=False, cascade="all, delete-orphan"
    )
    seller_config: Mapped[Optional["SellerConfiguration"]] = relationship(
        back_populates="product", uselist=False, cascade="all, delete-orphan"
    )
    sessions: Mapped[List["NegotiationSession"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class Inventory(Base):
    """Live stock and simulated market indicators for a product."""

    __tablename__ = "inventory"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    quantity_available: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    reserved_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    market_demand_index: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    competition_index: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    product: Mapped["Product"] = relationship(back_populates="inventory")


class SellerConfiguration(Base):
    """Confidential seller pricing objectives and constraints (never exposed to buyers)."""

    __tablename__ = "seller_configurations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    cost_basis: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    min_acceptable_price: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    target_price: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    max_concession_per_turn: Mapped[float] = mapped_column(Float, nullable=False, default=0.25)
    max_rounds: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    allow_bluffing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    product: Mapped["Product"] = relationship(back_populates="seller_config")


class NegotiationSession(Base):
    """Tracks state and behavioral estimates for a single buyer-seller negotiation."""

    __tablename__ = "negotiation_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True)
    active_strategy: Mapped[str] = mapped_column(String(64), nullable=False, default="hybrid")
    current_round: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_rounds: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    initial_asking_price: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    current_seller_price: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    current_buyer_offer: Mapped[Optional[float]] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    agreed_price: Mapped[Optional[float]] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    est_buyer_wtp: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    est_buyer_desperation: Mapped[float] = mapped_column(Float, nullable=False, default=0.3)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    buyer_identity_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    memory_consent_granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    strategic_memory: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    last_decision_trace: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    product: Mapped["Product"] = relationship(back_populates="sessions")
    offers: Mapped[List["Offer"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="Offer.round_number, Offer.created_at"
    )
    messages: Mapped[List["NegotiationMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="NegotiationMessage.round_number, NegotiationMessage.created_at",
    )


class Offer(Base):
    """Structured record of every buyer offer and seller counteroffer/action."""

    __tablename__ = "offers"
    __table_args__ = (
        UniqueConstraint("session_id", "round_number", "actor", name="uq_offers_session_round_actor"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("negotiation_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    actor: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[Optional[float]] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    action_taken: Mapped[str] = mapped_column(String(64), nullable=False)
    game_theory_snapshot: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    session: Mapped["NegotiationSession"] = relationship(back_populates="offers")


class NegotiationMessage(Base):
    """Natural language chat turn history with RAG source attribution."""

    __tablename__ = "negotiation_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("negotiation_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    sender: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    retrieved_doc_refs: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    session: Mapped["NegotiationSession"] = relationship(back_populates="messages")


class TurnIdempotency(Base):
    """Stores idempotent turn responses keyed by (session_id, idempotency_key)."""

    __tablename__ = "turn_idempotency"
    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "idempotency_key",
            name="uq_turn_idempotency_session_key",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("negotiation_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    response_payload: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class KnowledgeDocument(Base):
    """Ingested source document metadata for incremental deduplication."""

    __tablename__ = "knowledge_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doc_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_path: Mapped[str] = mapped_column(String(500), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    doc_metadata: Mapped[Dict[str, Any]] = mapped_column("metadata", JSONType, nullable=False, default=dict)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    chunks: Mapped[List["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentChunk.chunk_index"
    )


class DocumentChunk(Base):
    """Chunked knowledge text with sparse search vector and metadata."""

    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    search_vector: Mapped[Optional[str]] = mapped_column(SearchVectorType, nullable=True)
    chunk_metadata: Mapped[Dict[str, Any]] = mapped_column("metadata", JSONType, nullable=False, default=dict)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="chunks")
    embedding: Mapped[Optional["VectorEmbedding"]] = relationship(
        back_populates="chunk", uselist=False, cascade="all, delete-orphan"
    )


class VectorEmbedding(Base):
    """Dense embedding vector linked to a DocumentChunk."""

    __tablename__ = "vector_embeddings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("document_chunks.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    embedding: Mapped[List[float]] = mapped_column(VectorType(384), nullable=False)
    model_name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    chunk: Mapped["DocumentChunk"] = relationship(back_populates="embedding")


class RLTrainingMetadata(Base):
    """Persisted audit trail for actual RL training runs and policy artifacts."""

    __tablename__ = "rl_training_metadata"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_name: Mapped[str] = mapped_column(String(128), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False, default="q_learning")
    episodes: Mapped[int] = mapped_column(Integer, nullable=False)
    random_seed: Mapped[int] = mapped_column(Integer, nullable=False)
    final_avg_reward: Mapped[float] = mapped_column(Float, nullable=False)
    success_rate: Mapped[float] = mapped_column(Float, nullable=False)
    policy_artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)
    hyperparameters: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    evaluation_summary: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
