"""SellerAgent delegating turn orchestration to the conditional LangGraph Supervisor."""

from typing import Any, Dict, Optional, Sequence

from sqlalchemy.orm import Session

from app.agents.buyer_analyzer import BuyerAnalyzer
from app.agents.graph import NegotiationMultiAgentGraph
from app.agents.intent_classifier import IntentClassifier
from app.agents.market_agent import MarketAgent
from app.core.logging import get_logger
from app.game_theory.strategy import GameTheoryStrategy
from app.negotiation.session_manager import SessionBundle
from app.negotiation.strategy import RuleBasedNegotiationStrategy
from app.rag.graph_rag import HybridGraphRAGRetriever
from app.rag.rag_pipeline import RAGPipeline
from app.reinforcement_learning.rl_agent import RLNegotiationAgent

logger = get_logger(__name__)


class SellerAgent:
    """Multi-agent coordinator powered by a bounded conditional LangGraph workflow."""

    def __init__(
        self,
        *,
        buyer_analyzer: Optional[BuyerAnalyzer] = None,
        market_agent: Optional[MarketAgent] = None,
        rag_pipeline: Optional[RAGPipeline] = None,
        graph_rag: Optional[HybridGraphRAGRetriever] = None,
        game_theory_strategy: Optional[GameTheoryStrategy] = None,
        rl_agent: Optional[RLNegotiationAgent] = None,
        intent_classifier: Optional[IntentClassifier] = None,
    ) -> None:
        self.buyer_analyzer = buyer_analyzer or BuyerAnalyzer()
        self.market_agent = market_agent or MarketAgent()
        self.rag_pipeline = rag_pipeline
        self.graph_rag = graph_rag
        self.game_theory = game_theory_strategy or GameTheoryStrategy(curve="adaptive_nash")
        self.rl_agent = rl_agent or RLNegotiationAgent()
        self.intent_classifier = intent_classifier or IntentClassifier()
        self._rule_strategy = RuleBasedNegotiationStrategy()
        self.graph = NegotiationMultiAgentGraph(
            intent_classifier=self.intent_classifier,
            buyer_analyzer=self.buyer_analyzer,
            market_agent=self.market_agent,
            rag_pipeline=self.rag_pipeline,
            graph_rag=self.graph_rag,
            game_theory_strategy=self.game_theory,
            rl_agent=self.rl_agent,
        )

    def evaluate_turn(
        self,
        *,
        db: Optional[Session] = None,
        bundle: SessionBundle,
        buyer_message: str,
        buyer_offer: Optional[float],
        next_round: int,
        offer_history: Sequence[Any],
    ) -> Dict[str, Any]:
        """Compute strategic proposal and safe execution trace for one turn."""
        try:
            return self.graph.run(
                db=db,
                bundle=bundle,
                buyer_message=buyer_message,
                buyer_offer=buyer_offer,
                next_round=next_round,
                offer_history=offer_history,
            )
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "LangGraph multi-agent turn failed (%s); falling back to deterministic rule strategy.",
                exc,
            )
            session = bundle.session
            seller_cfg = bundle.seller_config
            proposal = self._rule_strategy.propose(
                current_seller_price=float(session.current_seller_price),
                buyer_offer=buyer_offer,
                min_acceptable_price=float(seller_cfg.min_acceptable_price),
                target_price=float(seller_cfg.target_price),
                current_round=next_round,
                max_rounds=int(session.max_rounds),
            )
            market_ctx = self.market_agent.get_market_context(
                product=bundle.product,
                inventory=bundle.inventory,
            )
            return {
                "proposal": proposal,
                "est_buyer_wtp": session.est_buyer_wtp,
                "est_buyer_desperation": float(session.est_buyer_desperation or 0.35),
                "game_theory_snapshot": {},
                "retrieved_doc_refs": [],
                "market_context": market_ctx,
                "allow_bluffing": bool(seller_cfg.allow_bluffing),
                "decision_trace": {
                    "orchestrator": "deterministic_fallback",
                    "fallback_reason": f"graph_error:{type(exc).__name__}",
                    "selected_tools": [],
                    "skipped_tools": ["buyer_intelligence", "market_intelligence", "evidence_rag", "strategy_agent"],
                    "iterations": 0,
                    "allow_bluffing": bool(seller_cfg.allow_bluffing),
                },
            }
