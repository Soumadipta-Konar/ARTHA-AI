"""Stage 4 tests for persistent strategic memory, consent guard, and adaptive negotiation."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.memory import can_access_long_term_memory
from app.agents.response_generator import ResponseGenerator
from app.agents.seller_agent import SellerAgent
from app.database.db import get_db
from app.database.models import Offer, Product
from app.main import create_app
from app.negotiation.negotiation_engine import NegotiationEngine
from app.rag.dense_retriever import DenseRetriever
from app.rag.document_loader import DocumentLoader
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.rag_pipeline import RAGPipeline
from app.rag.reranker import CrossEncoderReranker
from app.rag.sparse_retriever import SparseRetriever
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore
from app.reinforcement_learning.rl_agent import RLNegotiationAgent
from app.services.seed_service import seed_database
from scripts.evaluate_agent import run_comparative_evaluation
from tests.test_document_loader import DeterministicTestEmbedder


def _build_agentic_engine(db_session: Session) -> tuple[NegotiationEngine, Product]:
    seed_database(db_session)
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    embedder = DeterministicTestEmbedder()
    VectorStore().ingest_documents(
        db_session,
        documents=DocumentLoader().load_directory(kb_dir),
        splitter=TextSplitter(chunk_size=500, chunk_overlap=60),
        embedder=embedder,
    )
    rag_pipeline = RAGPipeline(
        hybrid_retriever=HybridRetriever(
            dense_retriever=DenseRetriever(embedder=embedder),
            sparse_retriever=SparseRetriever(),
        ),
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
    product = db_session.scalar(select(Product).where(Product.sku == "CYB-NEURO-X9"))
    assert product is not None
    return engine, product


def test_long_term_memory_requires_verified_identity_and_consent() -> None:
    """Verify cross-session memory is strictly blocked without verified identity and consent."""
    assert can_access_long_term_memory(buyer_identity_verified=False, memory_consent_granted=False) is False
    assert can_access_long_term_memory(buyer_identity_verified=True, memory_consent_granted=False) is False
    assert can_access_long_term_memory(buyer_identity_verified=False, memory_consent_granted=True) is False
    assert can_access_long_term_memory(buyer_identity_verified=True, memory_consent_granted=True) is True


def test_strategic_memory_persists_facts_vs_hypotheses_across_rounds(db_session: Session) -> None:
    """Verify multi-round agentic negotiation persists all strategic memory fields safely."""
    engine, product = _build_agentic_engine(db_session)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: (yield db_session)
    client = TestClient(app)
    from tests.accounts import sign_in
    sign_in(client, db_session)

    start_res = client.post(
        "/api/negotiations/start",
        json={"product_id": str(product.id), "strategy": "agentic"},
    )
    assert start_res.status_code == 201
    sid = start_res.json()["session_id"]

    # Round 1: lowball + budget statement + price objection
    t1 = engine.process_turn(
        db_session,
        session_id=product.sessions[0].id,
        buyer_message="That is too expensive, my budget limit is ₹3600. Offering ₹1500.",
        buyer_offer=1500.0,
    )
    assert t1.seller_action == "REJECT"
    assert t1.decision_trace["tactical_posture"] == "CREDIBLE_REFUSAL"

    # Round 2: rising counteroffer + spec question -> evidence defense & rising trend
    t2 = engine.process_turn(
        db_session,
        session_id=product.sessions[0].id,
        buyer_message="What is the bandwidth and shielding? I can raise to ₹3850.",
        buyer_offer=3850.0,
    )
    assert t2.seller_price >= float(product.seller_config.min_acceptable_price)

    analytics = client.get(f"/api/negotiations/{sid}/analytics")
    assert analytics.status_code == 200
    mem = analytics.json()["strategic_memory"]
    assert mem["memory_scope"] == "anonymous_session_only"
    assert "observed_facts" in mem and "inferred_hypotheses" in mem
    facts = mem["observed_facts"]
    assert len(facts["buyer_offer_history"]) == 2
    assert facts["offer_trend"] == "rising"
    assert len(facts["rejection_history"]) == 1
    assert facts["explicitly_stated_budget"] == 3600.0
    assert "price_too_high" in facts["buyer_objections"]
    assert len(facts["previously_presented_evidence"]) >= 1
    assert len(facts["negotiation_commitments"]) >= 1
    assert len(mem["strategy_changes"]) >= 2
    assert mem["opportunity_cost_estimate"] > 0
    assert 0.0 <= mem["inferred_hypotheses"]["confidence_in_inferred_behavior"] <= 1.0


def test_agentic_credible_refusal_on_repeated_stalling(db_session: Session) -> None:
    """Verify repeated stagnant low offers trigger CREDIBLE_REFUSAL / WALKAWAY_WARNING."""
    engine, product = _build_agentic_engine(db_session)
    sess = engine.start_negotiation(db_session, product_id=product.id, strategy="agentic")

    # Seed prior stagnant rejections at ₹2,900
    db_session.add_all(
        [
            Offer(session_id=sess.id, round_number=1, actor="buyer", amount=2900.0, action_taken="OFFER"),
            Offer(session_id=sess.id, round_number=1, actor="seller", amount=4830.0, action_taken="REJECT"),
            Offer(session_id=sess.id, round_number=2, actor="buyer", amount=2900.0, action_taken="OFFER"),
            Offer(session_id=sess.id, round_number=2, actor="seller", amount=4830.0, action_taken="REJECT"),
        ]
    )
    sess.current_round = 2
    sess.strategic_memory = {
        "observed_facts": {
            "buyer_offer_history": [{"round": 1, "amount": 2900.0}, {"round": 2, "amount": 2900.0}],
            "offer_trend": "stagnant",
            "rejection_history": [{"round": 1, "rejected_offer": 2900.0, "held_price": 4830.0}],
        }
    }
    db_session.commit()

    turn = engine.process_turn(
        db_session,
        session_id=sess.id,
        buyer_message="Still offering ₹2900, take it or leave it.",
        buyer_offer=2900.0,
    )
    assert turn.seller_action == "REJECT"
    assert turn.decision_trace["tactical_posture"] in {"CREDIBLE_REFUSAL", "WALKAWAY_WARNING"}
    assert turn.seller_price >= float(product.seller_config.min_acceptable_price)


def test_extended_six_strategy_evaluation_and_rl_coverage() -> None:
    """Verify all 6 strategies evaluate cleanly with RL coverage metric and zero floor violations."""
    policy_path = Path(__file__).resolve().parents[1] / "data" / "models" / "q_policy.json"
    report = run_comparative_evaluation(
        seeds=(11, 22),
        episodes_per_seed=20,
        policy_path=policy_path,
        strategies=("fixed_price", "rule_based", "game_theory", "rl", "hybrid", "agentic"),
    )
    by_name = {row["strategy"]: row for row in report["strategies"]}
    assert set(by_name.keys()) == {
        "fixed_price",
        "rule_based",
        "game_theory",
        "rl",
        "hybrid",
        "agentic",
    }
    for row in report["strategies"]:
        assert row["policy_violations"] == 0
    assert by_name["rl"]["rl_inference_coverage"] is not None
    assert by_name["rl"]["rl_inference_coverage"] >= 0.8
    assert by_name["agentic"]["avg_seller_profit"] > by_name["rl"]["avg_seller_profit"]
    assert by_name["agentic"]["avg_seller_profit"] > by_name["fixed_price"]["avg_seller_profit"]
