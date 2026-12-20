"""Backend Stage 6 API tests for session directory, role-isolated traces, topology, and Strategy Lab."""

import json

from fastapi.testclient import TestClient

from app.core.security import CONFIDENTIAL_SELLER_FIELDS
from app.database.db import get_db
from app.main import app
from app.services.seed_service import seed_database


def test_stage6_session_list_role_traces_topology_and_strategy_lab(db_session) -> None:
    """Verify new Stage 6 API endpoints return real data and enforce buyer vs developer isolation."""
    seed_database(db_session)

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as client:
            from tests.accounts import sign_in
            sign_in(client, db_session)
            # 1. Start negotiation & submit 1 offer
            products = client.get("/api/products").json()
            assert len(products) >= 1
            product = products[0]

            started = client.post(
                "/api/negotiations/start",
                json={"product_id": product["id"], "strategy": "agentic"},
            )
            assert started.status_code == 201
            session_id = started.json()["session_id"]

            turn = client.post(
                f"/api/negotiations/{session_id}/offer",
                json={"message": "What specs and warranty cover this unit?", "offer_amount": product["base_market_price"] * 0.9},
            )
            assert turn.status_code == 200

            # 2. List sessions
            listing = client.get("/api/negotiations?limit=10")
            assert listing.status_code == 200
            listed_ids = [item["session_id"] for item in listing.json()]
            assert session_id in listed_ids

            # 3. Buyer vs Developer trace isolation
            buyer_trace = client.get(f"/api/negotiations/{session_id}/trace?role=buyer")
            assert buyer_trace.status_code == 200
            buyer_payload = buyer_trace.json()
            assert buyer_payload["role"] == "buyer"
            assert "decision_trace" not in buyer_payload
            assert "tactical_posture" not in buyer_payload
            assert "est_buyer_wtp" not in buyer_payload
            for suffix in ("history", "analytics", "trace"):
                response = client.get(f"/api/negotiations/{session_id}/{suffix}")
                assert response.status_code == 200
                for secret_key in CONFIDENTIAL_SELLER_FIELDS:
                    assert secret_key not in response.text
            assert client.get(f"/api/negotiations/{session_id}/trace?role=admin").status_code == 422

            dev_trace = client.get(f"/api/negotiations/{session_id}/trace?role=developer")
            assert dev_trace.status_code == 200
            dev_payload = dev_trace.json()
            assert dev_payload["role"] == "developer"
            assert "decision_trace" in dev_payload
            raw_dev = json.dumps(dev_payload)
            for secret_key in CONFIDENTIAL_SELLER_FIELDS:
                assert secret_key not in raw_dev

            # 4. Observatory topology
            topo = client.get("/api/observatory/topology")
            assert topo.status_code == 200
            topo_data = topo.json()
            assert len(topo_data["nodes"]) >= 7
            assert len(topo_data["edges"]) >= 8

            # 5. Live Strategy Lab benchmark run
            lab = client.post(
                "/api/strategy-lab/run",
                json={
                    "strategies": ["fixed_price", "game_theory", "agentic"],
                    "personas": ["fair_analytical", "bargain_hunter"],
                    "episodes_per_seed": 4,
                    "seeds": [101],
                    "max_rounds": 6,
                },
            )
            assert lab.status_code == 200
            lab_data = lab.json()
            assert lab_data["data_origin"] == "simulated_benchmark"
            assert len(lab_data["strategies"]) == 3
            for row in lab_data["strategies"]:
                assert row["policy_violations"] == 0
                assert row["total_episodes"] == 4
    finally:
        app.dependency_overrides.clear()
