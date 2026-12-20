import secrets

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database.db import get_db
from app.database.models import LoginSession, Account, SessionOwner
from app.main import create_app
from app.services.seed_service import seed_database
from tests.accounts import sign_in


def test_login_limit_is_per_source_and_resets(monkeypatch):
    from app.api.routes.auth import AttemptLimit, attempt_limit
    from app.api.routes import auth

    app = create_app()
    limiter = AttemptLimit()
    app.dependency_overrides[attempt_limit] = limiter
    # Invalid bodies never trigger password hashing or database operations.
    client = TestClient(app)
    monkeypatch.setattr(auth, "monotonic", lambda: 60)
    for _ in range(20):
        assert client.post("/api/auth/login", json={}).status_code == 422
    limited = client.post("/api/auth/register", json={})
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"
    from starlette.requests import Request
    limiter(Request({"type": "http", "client": ("other", 1234)}))
    monkeypatch.setattr(auth, "monotonic", lambda: 120)
    assert client.post("/api/auth/login", json={}).status_code == 422


def test_account_boundaries(db_session):
    seed_database(db_session)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: (yield db_session)
    alice, bob, dev = (TestClient(app) for _ in range(3))
    root = "/api/negotiations"
    summary = "/api/analytics/summary"
    for url in (root, summary):
        assert alice.get(url).status_code == 401
    data = dict(username="Alice", password=secrets.token_urlsafe(24))
    invalid = alice.post("/api/auth/register", json={**data, "role": "developer"})
    assert invalid.status_code == 422 and data["password"] not in invalid.text
    result = alice.post("/api/auth/register", json=data)
    assert result.status_code == 201 and result.json()["role"] == "buyer"
    assert result.headers["cache-control"] == "no-store"
    assert data["password"] not in db_session.scalar(select(Account)).password_hash
    assert alice.post("/api/auth/register", json=data).status_code == 409
    assert alice.post("/api/auth/login", json={**data, "password": secrets.token_hex(16)}).status_code == 401
    alice.headers["Authorization"] = "Bearer " + result.json()["token"]
    product = alice.get("/api/products").json()[0]["id"]
    started = alice.post(root + "/start", json={"product_id": product}).json()
    assert started["owned"] and "est_buyer_wtp" not in started
    session = root + "/" + started["session_id"]
    assert len(alice.get(root).json()) == 1
    assert alice.get(session + "/history").status_code == 200
    for url in (summary, session + "/analytics", session + "/trace?role=developer"):
        assert alice.get(url, headers={"X-Role": "developer"}).status_code == 403
    sign_in(bob, db_session, "buyer")
    assert bob.get(root).json() == []
    for suffix in ("", "/history", "/trace"):
        assert bob.get(session + suffix).status_code == 404
    sign_in(dev, db_session)
    for url in (summary, session + "/analytics", session + "/trace?role=developer"):
        assert dev.get(url).status_code == 200
    assert not dev.get(session).json()["owned"]
    for client in (bob, dev):
        assert client.post(session + "/offer", json={"message": "hello"}).status_code == 404
    assert alice.post("/api/auth/logout").status_code == 204
    assert alice.get(root).status_code == 401
    # A legacy session with no ownership record stays inaccessible to buyers.
    db_session.delete(db_session.scalar(select(SessionOwner)))
    db_session.commit()
    assert dev.get(session).status_code == 200 and bob.get(session).status_code == 404
    for login in db_session.scalars(select(LoginSession)):
        login.expires = 0
    db_session.commit()
    assert dev.get(summary).status_code == 401
