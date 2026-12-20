"""Automated security tests for Google auth, whitelist enforcement, RBAC, and leakage prevention."""

import json
import secrets
import time
from typing import Any, Mapping

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.routes.auth import (
    AttemptLimit,
    Credentials,
    attempt_limit,
    create_account,
    get_google_verifier,
)
from app.core.config import Settings, get_settings
from app.core.google_auth import (
    CANONICAL_GOOGLE_ISSUER,
    GoogleTokenVerificationError,
    validate_google_claims,
)
from app.database.db import get_db
from app.database.models import Account, ExternalIdentity, LoginSession
from app.main import create_app
from app.services.seed_service import seed_database

TEST_CLIENT_ID = "test-google-client-id.apps.googleusercontent.com"


def _make_settings(**overrides: Any) -> Settings:
    defaults = {
        "APP_ENV": "test",
        "GOOGLE_CLIENT_ID": TEST_CLIENT_ID,
        "DEVELOPER_EMAIL_WHITELIST": "",
        "ADMIN_API_KEY": "test-admin-key-not-production",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _claims(
    *,
    sub: str = "google-sub-12345",
    email: str = "buyer@example.com",
    email_verified: Any = True,
    aud: str = TEST_CLIENT_ID,
    iss: str = CANONICAL_GOOGLE_ISSUER,
    exp: int | None = None,
    name: str = "Test User",
) -> dict[str, Any]:
    return {
        "sub": sub,
        "email": email,
        "email_verified": email_verified,
        "aud": aud,
        "iss": iss,
        "exp": int(time.time()) + 3600 if exp is None else exp,
        "name": name,
    }


def _build_app(db_session, settings_holder: dict[str, Settings], claims_map: Mapping[str, dict[str, Any]]):
    seed_database(db_session)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: (yield db_session)
    app.dependency_overrides[get_settings] = lambda: settings_holder["current"]
    app.dependency_overrides[attempt_limit] = AttemptLimit()

    def fake_verifier(token: str, expected_client_id: str):
        if token not in claims_map:
            raise GoogleTokenVerificationError("Invalid or expired Google ID token.")
        return validate_google_claims(claims_map[token], expected_client_id)

    app.dependency_overrides[get_google_verifier] = lambda: fake_verifier
    return app


def test_google_claim_validation_rejects_bad_tokens():
    # Valid
    ident = validate_google_claims(_claims(), TEST_CLIENT_ID)
    assert ident.issuer == CANONICAL_GOOGLE_ISSUER
    assert ident.email == "buyer@example.com"

    # Expired
    try:
        validate_google_claims(_claims(exp=int(time.time()) - 10), TEST_CLIENT_ID)
        raise AssertionError("Expected expired token error")
    except GoogleTokenVerificationError:
        pass

    # Wrong audience
    try:
        validate_google_claims(_claims(aud="wrong-client-id"), TEST_CLIENT_ID)
        raise AssertionError("Expected wrong audience error")
    except GoogleTokenVerificationError:
        pass

    # Wrong issuer
    try:
        validate_google_claims(_claims(iss="https://evil.example.com"), TEST_CLIENT_ID)
        raise AssertionError("Expected wrong issuer error")
    except GoogleTokenVerificationError:
        pass

    # Unverified email (False and non-boolean string)
    for bad_verified in (False, "true", None):
        try:
            validate_google_claims(_claims(email_verified=bad_verified), TEST_CLIENT_ID)
            raise AssertionError("Expected unverified email error")
        except GoogleTokenVerificationError:
            pass


def test_google_auth_whitelist_revocation_and_no_auto_link(db_session):
    settings_holder = {
        "current": _make_settings(DEVELOPER_EMAIL_WHITELIST=" Dev.Lead@Example.com ")
    }
    claims_map = {
        "tok-dev-valid-000000000000": _claims(
            sub="sub-dev-1",
            email="dev.lead@example.com",
            name="Dev Lead",
        ),
        "tok-buyer-valid-0000000000": _claims(
            sub="sub-buyer-1",
            email="ordinary@example.com",
            name="Ordinary Buyer",
        ),
        "tok-unverified-00000000000": _claims(
            sub="sub-unver-1",
            email="dev.lead@example.com",
            email_verified=False,
        ),
        "tok-expired-00000000000000": _claims(
            sub="sub-exp-1",
            email="dev.lead@example.com",
            exp=int(time.time()) - 5,
        ),
        "tok-bad-aud-00000000000000": _claims(
            sub="sub-aud-1",
            email="dev.lead@example.com",
            aud="other-app.apps.googleusercontent.com",
        ),
        "tok-collision-sub-00000000": _claims(
            sub="sub-other-999",
            email="dev.lead@example.com",
        ),
    }

    app = _build_app(db_session, settings_holder, claims_map)
    guest, dev_client, buyer_client = TestClient(app), TestClient(app), TestClient(app)

    # Unauthenticated calls to protected technical endpoints must return 401
    for method, url in (
        ("GET", "/api/auth/me"),
        ("GET", "/api/graph/health"),
        ("GET", "/api/graph/subgraph"),
        ("GET", "/api/observatory/topology"),
        ("GET", "/api/health/details"),
        ("GET", "/api/analytics/summary"),
        ("POST", "/api/strategy-lab/run"),
    ):
        resp = guest.request(method, url)
        assert resp.status_code == 401, f"Expected 401 on {method} {url}, got {resp.status_code}"

    # Public /api/health hides internal stack metadata
    public_health = guest.get("/api/health").json()
    assert public_health["status"] == "ok"
    for hidden in ("database_dialect", "rag_chunks_count", "rl_policy_trained", "gemini_configured", "active_llm_providers", "neo4j_configured"):
        assert hidden not in public_health

    # Invalid/expired/wrong-aud/unverified Google tokens rejected with 401
    for bad_token in (
        "tok-unknown-invalid-000000",
        "tok-unverified-00000000000",
        "tok-expired-00000000000000",
        "tok-bad-aud-00000000000000",
    ):
        assert guest.post("/api/auth/google", json={"credential": bad_token}).status_code == 401

    # Role escalation in /api/auth/google payload rejected with 422
    assert guest.post(
        "/api/auth/google",
        json={"credential": "tok-buyer-valid-0000000000", "role": "developer"},
    ).status_code == 422

    # Unlisted Google user defaults to buyer and is denied developer endpoints (403)
    buyer_login = buyer_client.post("/api/auth/google", json={"credential": "tok-buyer-valid-0000000000"})
    assert buyer_login.status_code == 200
    assert buyer_login.headers["cache-control"] == "no-store"
    buyer_data = buyer_login.json()
    assert buyer_data["role"] == "buyer"
    assert buyer_data["auth_provider"] == "google"
    buyer_client.headers["Authorization"] = f"Bearer {buyer_data['token']}"

    for method, url in (
        ("GET", "/api/graph/health"),
        ("GET", "/api/graph/subgraph"),
        ("GET", "/api/observatory/topology"),
        ("GET", "/api/health/details"),
        ("GET", "/api/analytics/summary"),
        ("POST", "/api/strategy-lab/run"),
    ):
        resp = buyer_client.request(method, url, headers={"X-Role": "developer"})
        assert resp.status_code == 403, f"Expected 403 on {method} {url}, got {resp.status_code}"

    # Whitelisted Google user receives developer role
    dev_login = dev_client.post("/api/auth/google", json={"credential": "tok-dev-valid-000000000000"})
    assert dev_login.status_code == 200
    dev_data = dev_login.json()
    assert dev_data["role"] == "developer"
    dev_client.headers["Authorization"] = f"Bearer {dev_data['token']}"

    # /api/auth/me never exposes whitelist or password hash
    me = dev_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "developer"
    assert "whitelist" not in me.text.lower()
    assert "password_hash" not in me.text.lower()

    # Google developer can access technical endpoints, but NOT X-Admin-API-Key routes
    assert dev_client.get("/api/observatory/topology").status_code == 200
    assert dev_client.get("/api/graph/health").status_code == 200
    assert dev_client.get("/api/health/details").status_code == 200
    assert dev_client.post("/api/admin/rag/ingest", json={"rebuild": False}).status_code == 401

    # Google-only account cannot log in via password endpoint
    assert guest.post(
        "/api/auth/login",
        json={"username": dev_data["username"], "password": secrets.token_urlsafe(24)},
    ).status_code == 401

    # Collision with a different Google sub sharing same email is blocked (409, no auto-link)
    assert guest.post(
        "/api/auth/google",
        json={"credential": "tok-collision-sub-00000000"},
    ).status_code == 409

    # Dynamic whitelist removal revokes developer privileges on the VERY NEXT request
    settings_holder["current"] = _make_settings(DEVELOPER_EMAIL_WHITELIST="")
    assert dev_client.get("/api/auth/me").json()["role"] == "buyer"
    assert dev_client.get("/api/observatory/topology").status_code == 403
    assert dev_client.get("/api/analytics/summary").status_code == 403
    assert dev_client.get("/api/graph/subgraph").status_code == 403

    # Verify stored Account row never persisted static developer privilege
    ext = db_session.scalar(select(ExternalIdentity).where(ExternalIdentity.subject == "sub-dev-1"))
    assert ext is not None
    acct = db_session.get(Account, ext.account_id)
    assert acct is not None and acct.role == "buyer"


def test_password_developer_blocked_in_production_and_empty_whitelist(db_session):
    settings_holder = {
        "current": _make_settings(
            APP_ENV="production",
            DEVELOPER_EMAIL_WHITELIST="approved@example.com",
        )
    }
    app = _build_app(db_session, settings_holder, {})
    client = TestClient(app)

    pw = secrets.token_urlsafe(24)
    create_account(db_session, Credentials(username="legacydev", password=pw), role="developer")
    db_session.commit()

    login = client.post("/api/auth/login", json={"username": "legacydev", "password": pw})
    assert login.status_code == 200
    assert login.json()["role"] == "buyer"
    client.headers["Authorization"] = f"Bearer {login.json()['token']}"

    assert client.get("/api/auth/me").json()["role"] == "buyer"
    assert client.get("/api/observatory/topology").status_code == 403
    assert client.get("/api/analytics/summary").status_code == 403

    # Unconfigured GOOGLE_CLIENT_ID returns 503 safely
    settings_holder["current"] = _make_settings(GOOGLE_CLIENT_ID="")
    assert client.post("/api/auth/google", json={"credential": "tok-any-valid-length-0000"}).status_code == 503


def test_buyer_response_sanitization_and_cross_account_isolation(db_session):
    settings_holder = {"current": _make_settings()}
    app = _build_app(db_session, settings_holder, {})
    alice, bob = TestClient(app), TestClient(app)

    alice_reg = alice.post(
        "/api/auth/register",
        json={"username": "buyer_alice", "password": secrets.token_urlsafe(24)},
    )
    assert alice_reg.status_code == 201
    alice.headers["Authorization"] = f"Bearer {alice_reg.json()['token']}"

    bob_reg = bob.post(
        "/api/auth/register",
        json={"username": "buyer_bob", "password": secrets.token_urlsafe(24)},
    )
    assert bob_reg.status_code == 201
    bob.headers["Authorization"] = f"Bearer {bob_reg.json()['token']}"

    product = alice.get("/api/products").json()[0]
    started = alice.post(
        "/api/negotiations/start",
        json={"product_id": product["id"], "strategy": "rl"},
    )
    assert started.status_code == 201
    sdata = started.json()
    assert sdata["active_strategy"] == "standard"
    sid = sdata["session_id"]

    turn = alice.post(
        f"/api/negotiations/{sid}/offer",
        json={"message": "What warranty covers this item?", "offer_amount": product["base_market_price"] * 0.9},
    )
    assert turn.status_code == 200
    tdata = turn.json()
    assert "nash" not in tdata["rationale"].lower()
    assert "opportunity" not in tdata["rationale"].lower()
    assert tdata["fallback_used"] is False
    assert tdata["response_source"] == "assistant"

    trace = alice.get(f"/api/negotiations/{sid}/trace?role=buyer")
    assert trace.status_code == 200
    tr = trace.json()
    for forbidden_key in (
        "decision_trace",
        "strategic_memory",
        "was_overridden",
        "response_source",
        "fallback_used",
        "graph_backend",
        "graph_facts",
    ):
        assert forbidden_key not in tr

    dumped = json.dumps({"start": sdata, "turn": tdata, "trace": tr, "product": product})
    for secret in (
        "min_acceptable_price",
        "cost_basis",
        "target_price",
        "nash_price",
        "opportunity_cost",
        "est_buyer_wtp",
        "q_values",
        "rrf_score",
        "rerank_score",
    ):
        assert secret not in dumped

    # Cross-account isolation returns 404
    assert bob.get("/api/negotiations").json() == []
    for suffix in ("", "/history", "/trace"):
        assert bob.get(f"/api/negotiations/{sid}{suffix}").status_code == 404
    assert bob.post(f"/api/negotiations/{sid}/offer", json={"message": "hi"}).status_code == 404

    # Logout invalidates session
    assert alice.post("/api/auth/logout").status_code == 204
    assert alice.get("/api/auth/me").status_code == 401
    assert alice.get(f"/api/negotiations/{sid}").status_code == 401

    # Expired session rejected with 401
    for login in db_session.scalars(select(LoginSession)):
        login.expires = 0
    db_session.commit()
    assert bob.get("/api/auth/me").status_code == 401
