"""Stage 1 transaction, concurrency, idempotency, persistence, and API contract tests."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import threading

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.exceptions import ConcurrentModificationError, OutOfStockError
from app.database.db import build_engine, get_db, init_db
from app.database.models import Inventory, Offer, Product
from app.main import create_app
from app.negotiation.negotiation_engine import NegotiationEngine
from app.services.seed_service import seed_database


def test_production_settings_reject_insecure_defaults() -> None:
    """Verify APP_ENV=production rejects default ADMIN_API_KEY and dev Postgres password."""
    with pytest.raises(ValueError, match="ADMIN_API_KEY"):
        Settings(APP_ENV="production", ADMIN_API_KEY="change-me-admin-secret-key")

    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(
            APP_ENV="production",
            ADMIN_API_KEY="super-strong-prod-key",
            DATABASE_URL="postgresql+psycopg://artha:blackmarket_secret@postgres:5432/artha_ai",
        )

    ok = Settings(
        APP_ENV="production",
        ADMIN_API_KEY="super-strong-prod-key",
        DATABASE_URL="postgresql+psycopg://artha:real_prod_pw@postgres:5432/artha_ai",
    )
    assert ok.APP_ENV == "production"


def test_idempotent_offer_submission_and_structured_errors(db_session: Session) -> None:
    """Verify Idempotency-Key prevents duplicate turns and responses include trace_id."""
    seed_database(db_session)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: (yield db_session)
    client = TestClient(app)
    from tests.accounts import sign_in
    sign_in(client, db_session, "buyer")

    products = client.get("/api/products").json()
    neuro = next(p for p in products if p["sku"] == "CYB-NEURO-X9")

    start_res = client.post(
        "/api/negotiations/start",
        json={"product_id": neuro["id"], "strategy": "rule_based"},
    )
    assert start_res.status_code == 201
    assert "X-Trace-Id" in start_res.headers
    sid = start_res.json()["session_id"]

    # Blank whitespace message rejected with structured error envelope + trace_id
    bad_msg = client.post(
        f"/api/negotiations/{sid}/offer",
        json={"message": "   ", "offer_amount": 3800.0},
    )
    assert bad_msg.status_code == 422
    assert bad_msg.json()["error_code"] == "REQUEST_VALIDATION_ERROR"
    assert bad_msg.json()["trace_id"]

    # First submission with Idempotency-Key
    r1 = client.post(
        f"/api/negotiations/{sid}/offer",
        headers={"Idempotency-Key": "dup-key-1"},
        json={"message": "Offering ₹3,900.", "offer_amount": 3900.0},
    )
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["round_number"] == 1
    # Internal LLM routing/fallback state is intentionally masked from buyers.
    assert body1["fallback_used"] is False
    assert body1["response_source"] == "assistant"

    # Duplicate submission with same Idempotency-Key returns identical turn without advancing round
    r2 = client.post(
        f"/api/negotiations/{sid}/offer",
        headers={"Idempotency-Key": "dup-key-1"},
        json={"message": "Offering ₹3,900.", "offer_amount": 3900.0},
    )
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["round_number"] == 1
    assert body2["seller_price"] == body1["seller_price"]
    assert body2["seller_message"] == body1["seller_message"]

    hist = client.get(f"/api/negotiations/{sid}/history").json()
    assert len(hist["offers"]) == 2  # Only round 1 buyer + seller


def test_simultaneous_final_stock_acceptance_prevents_overselling(tmp_path: Path) -> None:
    """Verify two concurrent ACCEPT turns on quantity_available=1 allow only one acceptance."""
    db_file = tmp_path / "concurrency.db"
    eng = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(eng)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=eng, class_=Session)

    setup_db = SessionFactory()
    try:
        seed_database(setup_db)
        product = setup_db.scalar(select(Product).where(Product.sku == "DECK-PHANTOM-V4"))
        assert product is not None
        assert product.inventory is not None
        product.inventory.quantity_available = 1
        setup_db.commit()

        engine = NegotiationEngine()
        s1 = engine.start_negotiation(setup_db, product_id=product.id, strategy="rule_based")
        s2 = engine.start_negotiation(setup_db, product_id=product.id, strategy="rule_based")
        ask = float(product.list_asking_price)
        product_id = product.id
        s1_id, s2_id = s1.id, s2.id
    finally:
        setup_db.close()

    barrier = threading.Barrier(2)

    def _accept_session(session_id):
        local_db = SessionFactory()
        try:
            local_engine = NegotiationEngine()
            barrier.wait(timeout=5.0)
            return local_engine.process_turn(
                local_db,
                session_id=session_id,
                buyer_message=f"Accepting at ₹{ask:.2f}",
                buyer_offer=ask,
            )
        finally:
            local_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_accept_session, s1_id)
        f2 = pool.submit(_accept_session, s2_id)
        outcomes = []
        for fut in (f1, f2):
            try:
                outcomes.append(("ok", fut.result()))
            except OutOfStockError as exc:
                outcomes.append(("out_of_stock", exc))

    ok_count = sum(1 for kind, _ in outcomes if kind == "ok")
    oos_count = sum(1 for kind, _ in outcomes if kind == "out_of_stock")
    assert ok_count == 1
    assert oos_count == 1

    verify_db = SessionFactory()
    try:
        inv = verify_db.scalar(select(Inventory).where(Inventory.product_id == product_id))
        assert inv is not None
        assert inv.quantity_available == 0
    finally:
        verify_db.close()
        eng.dispose()


def test_concurrent_same_session_turn_triggers_optimistic_lock(tmp_path: Path) -> None:
    """Verify two concurrent turn submissions on the same session allow only one to commit."""
    db_file = tmp_path / "session_race.db"
    eng = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(eng)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=eng, class_=Session)

    setup_db = SessionFactory()
    try:
        seed_database(setup_db)
        product = setup_db.scalar(select(Product).where(Product.sku == "CYB-NEURO-X9"))
        assert product is not None
        engine = NegotiationEngine()
        sess = engine.start_negotiation(setup_db, product_id=product.id, strategy="rule_based")
        sid = sess.id
    finally:
        setup_db.close()

    barrier = threading.Barrier(2)

    def _submit(offer_amt: float):
        local_db = SessionFactory()
        try:
            local_engine = NegotiationEngine()
            barrier.wait(timeout=5.0)
            return local_engine.process_turn(
                local_db,
                session_id=sid,
                buyer_message=f"Offering ₹{offer_amt:.2f}",
                buyer_offer=offer_amt,
            )
        finally:
            local_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_submit, 3800.0)
        f2 = pool.submit(_submit, 3850.0)
        results = []
        for fut in (f1, f2):
            try:
                results.append(("ok", fut.result()))
            except ConcurrentModificationError as exc:
                results.append(("conflict", exc))

    assert sum(1 for kind, _ in results if kind == "ok") == 1
    assert sum(1 for kind, _ in results if kind == "conflict") == 1
    eng.dispose()


def test_session_recovery_across_engine_restart(tmp_path: Path) -> None:
    """Verify negotiation state and history survive full SQLAlchemy engine disposal and reopen."""
    db_file = tmp_path / "restart.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    eng1 = build_engine(db_url)
    init_db(eng1)
    S1 = sessionmaker(autocommit=False, autoflush=False, bind=eng1, class_=Session)
    db1 = S1()
    try:
        seed_database(db1)
        prod = db1.scalar(select(Product).where(Product.sku == "CYB-NEURO-X9"))
        assert prod is not None
        engine1 = NegotiationEngine()
        sess = engine1.start_negotiation(db1, product_id=prod.id, strategy="rule_based")
        turn1 = engine1.process_turn(
            db1,
            session_id=sess.id,
            buyer_message="Can we do ₹3900?",
            buyer_offer=3900.0,
        )
        sid = sess.id
        expected_price = turn1.seller_price
    finally:
        db1.close()
        eng1.dispose()

    # Reopen fresh engine/session simulating process restart
    eng2 = build_engine(db_url)
    S2 = sessionmaker(autocommit=False, autoflush=False, bind=eng2, class_=Session)
    db2 = S2()
    try:
        engine2 = NegotiationEngine()
        bundle = engine2.session_manager.get_session_bundle(db2, sid)
        assert bundle.session.current_round == 1
        assert float(bundle.session.current_seller_price) == expected_price
        turn2 = engine2.process_turn(
            db2,
            session_id=sid,
            buyer_message=f"Accept ₹{expected_price:.2f}",
            buyer_offer=expected_price,
        )
        assert turn2.status == "ACCEPTED"
        assert turn2.agreed_price == expected_price
    finally:
        db2.close()
        eng2.dispose()
