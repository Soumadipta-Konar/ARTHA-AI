"""HTTPX/TestClient integration tests for BLACK MARKET AI FastAPI endpoints."""

import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agents.response_generator import ResponseGenerator
from app.agents.seller_agent import SellerAgent
from app.api.dependencies import get_embedder, get_negotiation_engine
from app.core.config import get_settings
from app.database.db import get_db
from app.main import create_app
from app.negotiation.negotiation_engine import NegotiationEngine
from app.rag.dense_retriever import DenseRetriever
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.rag_pipeline import RAGPipeline
from app.rag.reranker import CrossEncoderReranker
from app.rag.sparse_retriever import SparseRetriever
from app.reinforcement_learning.rl_agent import RLNegotiationAgent
from app.services.seed_service import seed_database
from tests.test_document_loader import DeterministicTestEmbedder


def _build_test_client(db_session: Session) -> TestClient:
    seed_database(db_session)
    app = create_app()

    embedder = DeterministicTestEmbedder()
    dense = DenseRetriever(embedder=embedder)
    sparse = SparseRetriever()
    hybrid = HybridRetriever(dense_retriever=dense, sparse_retriever=sparse)
    rag_pipeline = RAGPipeline(
        hybrid_retriever=hybrid,
        reranker=CrossEncoderReranker(enabled=False),
    )
    policy_path = Path(__file__).resolve().parents[1] / "data" / "models" / "q_policy.json"
    seller_agent = SellerAgent(
        rag_pipeline=rag_pipeline,
        rl_agent=RLNegotiationAgent(policy_path=policy_path),
    )
    engine = NegotiationEngine(
        seller_agent=seller_agent,
        response_generator=ResponseGenerator(llm_call_fn=None),
    )

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_embedder] = lambda: embedder
    app.dependency_overrides[get_negotiation_engine] = lambda: engine
    return TestClient(app)


def _assert_no_seller_secrets(payload: object) -> None:
    dumped = json.dumps(payload)
    for forbidden in (
        "min_acceptable_price",
        "cost_basis",
        "target_price",
        "max_concession_per_turn",
    ):
        assert forbidden not in dumped


def test_health_and_products_endpoints(db_session: Session) -> None:
    """Verify /api/health and /api/products expose public catalog without secrets."""
    client = _build_test_client(db_session)

    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    health_data = health_res.json()
    assert health_data["status"] == "ok"
    assert health_data["products_count"] == 6

    prod_res = client.get("/api/products")
    assert prod_res.status_code == 200
    products = prod_res.json()
    assert len(products) == 6
    _assert_no_seller_secrets(products)

    detail_res = client.get(f"/api/products/{products[0]['id']}")
    assert detail_res.status_code == 200
    assert detail_res.json()["sku"] == products[0]["sku"]
    _assert_no_seller_secrets(detail_res.json())

    missing_res = client.get(f"/api/products/{uuid.uuid4()}")
    assert missing_res.status_code == 404


def test_admin_rag_ingest_auth_and_incremental_ingestion(db_session: Session) -> None:
    """Verify /api/admin/rag/ingest enforces X-Admin-API-Key and ingests incrementally."""
    client = _build_test_client(db_session)
    admin_key = get_settings().ADMIN_API_KEY

    unauth = client.post("/api/admin/rag/ingest", json={"rebuild": False})
    assert unauth.status_code == 401

    wrong = client.post(
        "/api/admin/rag/ingest",
        headers={"X-Admin-API-Key": "wrong-key"},
        json={"rebuild": False},
    )
    assert wrong.status_code == 401

    ok1 = client.post(
        "/api/admin/rag/ingest",
        headers={"X-Admin-API-Key": admin_key},
        json={"rebuild": False},
    )
    assert ok1.status_code == 200
    data1 = ok1.json()
    assert data1["docs_processed"] == 5
    assert data1["chunks_added"] > 0

    ok2 = client.post(
        "/api/admin/rag/ingest",
        headers={"X-Admin-API-Key": admin_key},
        json={"rebuild": False},
    )
    assert ok2.status_code == 200
    data2 = ok2.json()
    assert data2["docs_processed"] == 0
    assert data2["docs_skipped"] == 5


def test_negotiation_api_lifecycle_and_analytics(db_session: Session) -> None:
    """Verify start -> offer -> get -> history -> analytics -> summary endpoints."""
    client = _build_test_client(db_session)
    from tests.accounts import sign_in
    sign_in(client, db_session)
    admin_key = get_settings().ADMIN_API_KEY

    # Ingest KB first so RAG cites real documents during negotiation.
    ingest_res = client.post(
        "/api/admin/rag/ingest",
        headers={"X-Admin-API-Key": admin_key},
        json={"rebuild": False},
    )
    assert ingest_res.status_code == 200

    products = client.get("/api/products").json()
    neuro = next(p for p in products if p["sku"] == "CYB-NEURO-X9")

    # Start negotiation
    start_res = client.post(
        "/api/negotiations/start",
        json={"product_id": neuro["id"], "strategy": "hybrid"},
    )
    assert start_res.status_code == 201
    session_data = start_res.json()
    session_id = session_data["session_id"]
    _assert_no_seller_secrets(session_data)

    # Validation check: negative offer rejected with 422
    bad_offer = client.post(
        f"/api/negotiations/{session_id}/offer",
        json={"message": "Invalid offer", "offer_amount": -50},
    )
    assert bad_offer.status_code == 422

    # Valid turn 1 offer
    turn1 = client.post(
        f"/api/negotiations/{session_id}/offer",
        json={"message": "What is the bandwidth and latency? Offering ₹3900 urgently.", "offer_amount": 3900.0},
    )
    assert turn1.status_code == 200
    t1_data = turn1.json()
    assert t1_data["round_number"] == 1
    assert len(t1_data["retrieved_doc_refs"]) >= 1
    assert f"₹{t1_data['seller_price']:,.2f}" in t1_data["seller_message"]
    _assert_no_seller_secrets(t1_data)

    # Accept current seller price on turn 2
    turn2 = client.post(
        f"/api/negotiations/{session_id}/offer",
        json={
            "message": f"Agreed, I will take it for ₹{t1_data['seller_price']:.2f}.",
            "offer_amount": t1_data["seller_price"],
        },
    )
    assert turn2.status_code == 200
    assert turn2.json()["status"] == "ACCEPTED"

    # Session, history, analytics, and platform summary
    sess_get = client.get(f"/api/negotiations/{session_id}")
    assert sess_get.status_code == 200
    assert sess_get.json()["status"] == "ACCEPTED"
    _assert_no_seller_secrets(sess_get.json())

    hist_get = client.get(f"/api/negotiations/{session_id}/history")
    assert hist_get.status_code == 200
    assert len(hist_get.json()["offers"]) == 4
    assert len(hist_get.json()["messages"]) == 5

    analytics_get = client.get(f"/api/negotiations/{session_id}/analytics")
    assert analytics_get.status_code == 200
    a_data = analytics_get.json()
    assert len(a_data["price_progression"]) == 3  # Round 0 + Round 1 + Round 2
    assert len(a_data["retrieved_documents"]) >= 1
    _assert_no_seller_secrets(a_data)

    summary_get = client.get("/api/analytics/summary")
    assert summary_get.status_code == 200
    s_data = summary_get.json()
    assert s_data["accepted_sessions"] == 1
    assert s_data["total_realized_profit"] > 0
    _assert_no_seller_secrets(s_data)


def test_admin_restock_inventory_restores_stock(db_session: Session) -> None:
    """Verify POST /api/admin/inventory/restock restores depleted SKUs."""
    client = _build_test_client(db_session)
    admin_key = get_settings().ADMIN_API_KEY

    products = client.get("/api/products").json()
    assert len(products) == 6

    from sqlalchemy import select
    from app.database.models import Inventory
    for inv in db_session.scalars(select(Inventory)).all():
        inv.quantity_available = 0
    db_session.commit()

    unauth = client.post("/api/admin/inventory/restock", json={})
    assert unauth.status_code == 401

    res = client.post(
        "/api/admin/inventory/restock",
        headers={"X-Admin-API-Key": admin_key},
        json={"min_quantity": 30},
    )
    assert res.status_code == 200
    inv_map = res.json()["inventory"]
    assert all(qty >= 30 for qty in inv_map.values())
