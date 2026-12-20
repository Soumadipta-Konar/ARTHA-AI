"""Integration and unit tests for Multi-Agent AI orchestration (Phase 7)."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.buyer_analyzer import BuyerAnalyzer
from app.agents.market_agent import MarketAgent
from app.agents.response_generator import ResponseGenerator
from app.agents.seller_agent import SellerAgent
from app.database.models import Offer, Product
from app.negotiation.negotiation_engine import NegotiationEngine
from app.negotiation.strategy import NegotiationAction, ValidatedDecision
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
from tests.test_document_loader import DeterministicTestEmbedder


def test_buyer_analyzer_detects_budget_urgency_and_velocity() -> None:
    """Verify BuyerAnalyzer extracts budget caps, urgency, and concession velocity."""
    analyzer = BuyerAnalyzer()
    history = [
        Offer(round_number=1, actor="buyer", amount=3200.0, action_taken="OFFER"),
        Offer(round_number=1, actor="seller", amount=4600.0, action_taken="REJECT"),
        Offer(round_number=2, actor="seller", amount=4600.0, action_taken="REJECT"),
    ]
    analysis = analyzer.analyze(
        buyer_message="I need this tonight urgently, my max budget is ₹3950.",
        buyer_offer=3750.0,
        offer_history=history,
        initial_asking_price=4830.0,
        min_acceptable_price=3528.0,
        current_round=2,
        max_rounds=8,
    )
    assert analysis.budget_cap_detected == 3950.0
    assert "budget_disclosed" in analysis.pattern_tags
    assert "urgent_buyer" in analysis.pattern_tags
    assert "repeated_rejections" in analysis.pattern_tags
    assert analysis.rejection_streak == 2
    assert analysis.desperation >= 0.60
    assert analysis.est_wtp >= 3950.0


def test_market_agent_scarcity_and_competition_signals(db_session: Session) -> None:
    """Verify MarketAgent computes stock tiers and scarcity pressure from live DB."""
    seed_database(db_session)
    scarce_product = db_session.scalar(select(Product).where(Product.sku == "DECK-PHANTOM-V4"))
    abundant_product = db_session.scalar(select(Product).where(Product.sku == "STL-GHOST-M2"))
    assert scarce_product is not None and abundant_product is not None
    scarce_product.inventory.quantity_available = 2
    abundant_product.inventory.quantity_available = 9
    db_session.commit()

    market = MarketAgent()
    scarce_ctx = market.get_market_context(
        product=scarce_product, inventory=scarce_product.inventory
    )
    abundant_ctx = market.get_market_context(
        product=abundant_product, inventory=abundant_product.inventory
    )

    assert scarce_ctx.stock_tier == "SCARCE"
    assert abundant_ctx.stock_tier == "ABUNDANT"
    assert scarce_ctx.scarcity_pressure > abundant_ctx.scarcity_pressure


def test_response_generator_enforces_locked_price_and_fallback(db_session: Session) -> None:
    """Verify ResponseGenerator locks price even when LLM drifts or raises errors."""
    seed_database(db_session)
    product = db_session.scalar(select(Product).where(Product.sku == "CYB-NEURO-X9"))
    assert product is not None

    decision = ValidatedDecision(
        action=NegotiationAction.COUNTER_MEDIUM,
        final_price=4350.0,
        session_status="ACTIVE",
        rationale="Game Theory counteroffer.",
    )

    # Mock LLM that intentionally omits the price -> post-check appends locked price
    gen_drifted = ResponseGenerator(
        llm_call_fn=lambda _sys, _usr: "This neural bridge is military grade."
    )
    reply_drifted = gen_drifted.generate(
        product=product,
        decision=decision,
        buyer_message="Can you lower it?",
        buyer_offer=3800.0,
        rag_chunks=[{"doc_key": "product_faq.md", "section": "Specs", "excerpt": "4.8 Tbps"}],
        round_number=2,
        max_rounds=8,
    )
    assert "₹4,350.00" in reply_drifted

    # Failing LLM -> clean template fallback preserving exact price
    def _broken_llm(_sys: str, _usr: str) -> str:
        raise RuntimeError("API quota exhausted")

    gen_fallback = ResponseGenerator(llm_call_fn=_broken_llm)
    reply_fallback = gen_fallback.generate(
        product=product,
        decision=decision,
        buyer_message="Can you lower it?",
        buyer_offer=3800.0,
        rag_chunks=[],
        round_number=2,
        max_rounds=8,
    )
    assert "₹4,350.00" in reply_fallback


def test_full_multi_agent_hybrid_negotiation_turn(db_session: Session) -> None:
    """Verify end-to-end NegotiationEngine wired with SellerAgent, Hybrid RAG, GT, RL, and Generator."""
    seed_database(db_session)
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    embedder = DeterministicTestEmbedder()
    VectorStore().ingest_documents(
        db_session,
        documents=DocumentLoader().load_directory(kb_dir),
        splitter=TextSplitter(chunk_size=500, chunk_overlap=60),
        embedder=embedder,
    )

    dense = DenseRetriever(embedder=embedder)
    sparse = SparseRetriever()
    hybrid = HybridRetriever(dense_retriever=dense, sparse_retriever=sparse)
    reranker = CrossEncoderReranker(enabled=False)
    rag_pipeline = RAGPipeline(hybrid_retriever=hybrid, reranker=reranker)

    policy_path = Path(__file__).resolve().parents[1] / "data" / "models" / "q_policy.json"
    rl_agent = RLNegotiationAgent(policy_path=policy_path)

    seller_agent = SellerAgent(
        rag_pipeline=rag_pipeline,
        rl_agent=rl_agent,
    )
    response_gen = ResponseGenerator(
        llm_call_fn=lambda _sys, usr: (
            f"Syndicate hardware runs at 4.8 Tbps. "
            f"{usr.splitlines()[1]}"
        )
    )
    engine = NegotiationEngine(
        seller_agent=seller_agent,
        response_generator=response_gen,
    )

    product = db_session.scalar(select(Product).where(Product.sku == "CYB-NEURO-X9"))
    assert product is not None
    session = engine.start_negotiation(db_session, product_id=product.id, strategy="hybrid")

    turn1 = engine.process_turn(
        db_session,
        session_id=session.id,
        buyer_message="What is the bandwidth and latency? I offer ₹3900 urgently.",
        buyer_offer=3900.0,
    )
    assert turn1.round_number == 1
    assert len(turn1.retrieved_doc_refs) >= 1
    # Confidential seller_policies.md / negotiation_strategies.md must never be exposed
    assert all(
        ref["doc_key"] not in {"seller_policies.md", "negotiation_strategies.md"}
        for ref in turn1.retrieved_doc_refs
    )
    assert "game_theory" in turn1.decision_trace
    assert "buyer_analysis" in turn1.decision_trace
    assert "rl_inference" in turn1.decision_trace
    assert f"₹{turn1.seller_price:,.2f}" in turn1.seller_message
    assert turn1.seller_price >= float(product.seller_config.min_acceptable_price)
