"""Tests for core configuration, security utilities, ORM schema, and database seeding."""

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import sanitize_seller_secrets, verify_admin_api_key
from app.database.models import (
    DocumentChunk,
    Inventory,
    KnowledgeDocument,
    Product,
    RLTrainingMetadata,
    SellerConfiguration,
    VectorEmbedding,
)
from app.services.seed_service import seed_database


def test_settings_defaults_and_properties() -> None:
    """Verify default Settings properties detect SQLite vs PostgreSQL properly."""
    sqlite_settings = Settings(DATABASE_URL="sqlite:///./local.db")
    assert sqlite_settings.is_sqlite is True
    assert sqlite_settings.is_postgres is False

    pg_settings = Settings(DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/db")
    assert pg_settings.is_postgres is True
    assert pg_settings.is_sqlite is False
    assert pg_settings.cors_origins_list == ["http://localhost:5173", "http://127.0.0.1:5173"]
    assert Settings(CORS_ORIGINS="https://artha-ai-neon.vercel.app/, http://localhost:5173/").cors_origins_list == [
        "https://artha-ai-neon.vercel.app",
        "http://localhost:5173",
    ]

    # Ensure Docker/Render relative data paths resolve cleanly to existing backend assets
    from pathlib import Path
    from app.services.seed_service import DEFAULT_PRODUCTS_JSON

    rel_settings = Settings(RL_POLICY_PATH="backend/data/models/q_policy.json")
    assert Path(rel_settings.RL_POLICY_PATH).exists()
    assert DEFAULT_PRODUCTS_JSON.exists()


def test_admin_api_key_verification() -> None:
    """Verify constant-time API key comparison handles valid, invalid, and empty keys."""
    assert verify_admin_api_key("secret-123", "secret-123") is True
    assert verify_admin_api_key("wrong", "secret-123") is False
    assert verify_admin_api_key(None, "secret-123") is False
    assert verify_admin_api_key("", "secret-123") is False


def test_sanitize_seller_secrets_strips_confidential_fields() -> None:
    """Verify seller floor prices and margins are recursively stripped from public payloads."""
    raw = {
        "product_id": "CYB-NEURO-X9",
        "list_asking_price": 4830.0,
        "min_acceptable_price": 3528.0,
        "cost_basis": 2856.0,
        "nested": {
            "target_price": 4410.0,
            "public_note": "EMP-Hardened",
        },
        "items": [
            {"max_concession_per_turn": 0.22, "round": 1},
        ],
    }
    clean = sanitize_seller_secrets(raw)
    assert "min_acceptable_price" not in clean
    assert "cost_basis" not in clean
    assert "target_price" not in clean["nested"]
    assert clean["nested"]["public_note"] == "EMP-Hardened"
    assert "max_concession_per_turn" not in clean["items"][0]
    assert clean["items"][0]["round"] == 1


def test_all_tables_created(db_engine) -> None:
    """Verify all 10 required database tables exist after init_db."""
    inspector = inspect(db_engine)
    table_names = set(inspector.get_table_names())
    expected = {
        "products",
        "inventory",
        "seller_configurations",
        "negotiation_sessions",
        "offers",
        "negotiation_messages",
        "knowledge_documents",
        "document_chunks",
        "vector_embeddings",
        "rl_training_metadata",
    }
    assert expected.issubset(table_names)


def test_seed_database_is_idempotent(db_session: Session) -> None:
    """Verify seeding creates all 6 catalog items and does not duplicate on rerun."""
    first_count = seed_database(db_session)
    assert first_count == 6

    second_count = seed_database(db_session)
    assert second_count == 0

    products = db_session.scalars(select(Product)).all()
    inventories = db_session.scalars(select(Inventory)).all()
    configs = db_session.scalars(select(SellerConfiguration)).all()

    assert len(products) == 6
    assert len(inventories) == 6
    assert len(configs) == 6

    for product in products:
        assert product.inventory is not None
        assert product.seller_config is not None
        assert product.seller_config.min_acceptable_price > product.seller_config.cost_basis
        assert product.list_asking_price > product.seller_config.min_acceptable_price


def test_knowledge_chunk_vector_and_rl_metadata_persistence(db_session: Session) -> None:
    """Verify Hybrid RAG chunk/vector models and RL metadata persist cleanly on SQLite."""
    doc = KnowledgeDocument(
        doc_key="seller_policies.md",
        title="Seller Policies",
        source_path="backend/data/knowledge_base/seller_policies.md",
        doc_type="markdown",
        content_hash="abc123",
        doc_metadata={"confidential": True},
    )
    db_session.add(doc)
    db_session.flush()

    chunk = DocumentChunk(
        document_id=doc.id,
        chunk_index=0,
        chunk_hash="chunk-hash-0",
        content="Minimum acceptable margins must be enforced.",
        search_vector="minimum acceptable margins enforced",
        chunk_metadata={"section": "Margins"},
    )
    db_session.add(chunk)
    db_session.flush()

    vec = VectorEmbedding(
        chunk_id=chunk.id,
        embedding=[0.1] * 384,
        model_name="sentence-transformers/all-MiniLM-L6-v2",
    )
    rl_meta = RLTrainingMetadata(
        run_name="baseline_q_run",
        algorithm="q_learning",
        episodes=1000,
        random_seed=42,
        final_avg_reward=1.25,
        success_rate=0.82,
        policy_artifact_path="backend/data/models/q_policy.json",
        hyperparameters={"alpha": 0.1, "gamma": 0.95},
        evaluation_summary={"avg_profit_ratio": 0.61},
    )
    db_session.add(vec)
    db_session.add(rl_meta)
    db_session.commit()

    loaded_chunk = db_session.scalar(select(DocumentChunk).where(DocumentChunk.chunk_hash == "chunk-hash-0"))
    assert loaded_chunk is not None
    assert loaded_chunk.embedding is not None
    assert len(loaded_chunk.embedding.embedding) == 384

    loaded_rl = db_session.scalar(select(RLTrainingMetadata).where(RLTrainingMetadata.run_name == "baseline_q_run"))
    assert loaded_rl is not None
    assert loaded_rl.episodes == 1000
