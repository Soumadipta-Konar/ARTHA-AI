"""SellerAgent coordinating BuyerAnalyzer, MarketAgent, Hybrid RAG, Game Theory, and RL."""

from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.agents.buyer_analyzer import BuyerAnalyzer
from app.agents.market_agent import MarketAgent
from app.game_theory.strategy import GameTheoryStrategy
from app.negotiation.pricing import compute_counter_price
from app.negotiation.session_manager import SessionBundle
from app.negotiation.strategy import (
    FixedPriceStrategy,
    NegotiationAction,
    RuleBasedNegotiationStrategy,
    StrategicProposal,
)
from app.rag.dense_retriever import RetrievalFilters
from app.rag.rag_pipeline import RAGPipeline
from app.reinforcement_learning.rl_agent import RLNegotiationAgent
from app.reinforcement_learning.state import NegotiationStateObservation


class SellerAgent:
    """Multi-agent coordinator unifying behavioral, market, RAG, GT, and RL signals."""

    def __init__(
        self,
        *,
        buyer_analyzer: Optional[BuyerAnalyzer] = None,
        market_agent: Optional[MarketAgent] = None,
        rag_pipeline: Optional[RAGPipeline] = None,
        game_theory_strategy: Optional[GameTheoryStrategy] = None,
        rl_agent: Optional[RLNegotiationAgent] = None,
    ) -> None:
        self.buyer_analyzer = buyer_analyzer or BuyerAnalyzer()
        self.market_agent = market_agent or MarketAgent()
        self.rag_pipeline = rag_pipeline
        self.game_theory = game_theory_strategy or GameTheoryStrategy(curve="adaptive_nash")
        self.rl_agent = rl_agent or RLNegotiationAgent()
        self._rule_strategy = RuleBasedNegotiationStrategy()
        self._fixed_strategy = FixedPriceStrategy()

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
        """Compute strategic proposal and full explainability context for one turn."""
        session = bundle.session
        product = bundle.product
        inventory = bundle.inventory
        seller_cfg = bundle.seller_config

        asking_price = float(session.initial_asking_price)
        current_seller_price = float(session.current_seller_price)
        min_price = float(seller_cfg.min_acceptable_price)
        target_price = float(seller_cfg.target_price)
        max_concession = float(seller_cfg.max_concession_per_turn)

        # 1. Analyze buyer behavior.
        buyer_analysis = self.buyer_analyzer.analyze(
            buyer_message=buyer_message,
            buyer_offer=buyer_offer,
            offer_history=offer_history,
            initial_asking_price=asking_price,
            min_acceptable_price=min_price,
            current_round=next_round,
            max_rounds=session.max_rounds,
            prev_est_wtp=session.est_buyer_wtp,
        )

        # 2. Assess live market and inventory state.
        market_ctx = self.market_agent.get_market_context(
            product=product,
            inventory=inventory,
        )

        # 3. Hybrid RAG retrieval (strictly non-confidential buyer-safe knowledge).
        retrieved_doc_refs: List[Dict[str, Any]] = []
        if self.rag_pipeline is not None and db is not None:
            rag_query = f"{product.sku} {product.name} {buyer_message}".strip()
            retrieval = self.rag_pipeline.retrieve(
                db,
                query=rag_query,
                top_k=3,
                filters=RetrievalFilters(product_id=product.sku, include_confidential=False),
            )
            if not retrieval.chunks:
                retrieval = self.rag_pipeline.retrieve(
                    db,
                    query=rag_query,
                    top_k=3,
                    filters=RetrievalFilters(include_confidential=False),
                )
            retrieved_doc_refs = [
                {
                    "chunk_id": chunk.chunk_id,
                    "doc_key": chunk.doc_key,
                    "title": chunk.title,
                    "section": chunk.metadata.get("section", "General"),
                    "excerpt": (
                        chunk.content[:320].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."
                        if len(chunk.content) > 320
                        else chunk.content
                    ),
                    "dense_rank": chunk.dense_rank,
                    "dense_score": chunk.dense_score,
                    "sparse_rank": chunk.sparse_rank,
                    "sparse_score": chunk.sparse_score,
                    "rrf_score": chunk.rrf_score,
                    "rerank_score": chunk.rerank_score,
                }
                for chunk in retrieval.chunks
            ]

        # 4. Game-theoretic evaluation.
        gt_decision = self.game_theory.evaluate(
            initial_asking_price=asking_price,
            current_seller_price=current_seller_price,
            min_acceptable_price=min_price,
            target_price=target_price,
            max_concession_per_turn=max_concession,
            buyer_offer=buyer_offer,
            est_buyer_wtp=buyer_analysis.est_wtp,
            buyer_desperation=buyer_analysis.desperation,
            demand_index=market_ctx.demand_index,
            competition_index=market_ctx.competition_index,
            inventory_qty=market_ctx.inventory_qty,
            current_round=next_round,
            max_rounds=session.max_rounds,
        )

        # 5. RL policy inference (strictly read-only).
        prev_seller_action = self._last_seller_action(offer_history)
        obs = NegotiationStateObservation(
            current_seller_price=current_seller_price,
            initial_asking_price=asking_price,
            min_acceptable_price=min_price,
            buyer_offer=buyer_offer,
            est_buyer_wtp=buyer_analysis.est_wtp,
            est_buyer_desperation=buyer_analysis.desperation,
            inventory_qty=market_ctx.inventory_qty,
            market_demand_index=market_ctx.demand_index,
            current_round=next_round,
            max_rounds=session.max_rounds,
            previous_action=prev_seller_action,
        )
        rl_proposal = self.rl_agent.propose(obs)

        # 6. Combine according to active session strategy.
        strategy_mode = session.active_strategy.lower()
        final_proposal = self._select_proposal(
            strategy_mode=strategy_mode,
            current_seller_price=current_seller_price,
            buyer_offer=buyer_offer,
            min_price=min_price,
            target_price=target_price,
            max_concession=max_concession,
            next_round=next_round,
            max_rounds=session.max_rounds,
            gt_decision=gt_decision,
            rl_proposal=rl_proposal,
        )

        decision_trace = {
            "buyer_analysis": {
                "est_wtp": buyer_analysis.est_wtp,
                "desperation": buyer_analysis.desperation,
                "pattern_tags": buyer_analysis.pattern_tags,
                "budget_cap_detected": buyer_analysis.budget_cap_detected,
                "concession_velocity": buyer_analysis.concession_velocity,
                "rejection_streak": buyer_analysis.rejection_streak,
            },
            "market_context": {
                "stock_tier": market_ctx.stock_tier,
                "demand_index": market_ctx.demand_index,
                "competition_index": market_ctx.competition_index,
                "scarcity_pressure": market_ctx.scarcity_pressure,
                "spot_price_multiplier": market_ctx.spot_price_multiplier,
            },
            "game_theory": gt_decision.snapshot,
            "rl_inference": rl_proposal.metadata,
            "rag_chunks_count": len(retrieved_doc_refs),
            "allow_bluffing": bool(seller_cfg.allow_bluffing),
        }

        return {
            "proposal": final_proposal,
            "est_buyer_wtp": buyer_analysis.est_wtp,
            "est_buyer_desperation": buyer_analysis.desperation,
            "game_theory_snapshot": gt_decision.snapshot,
            "retrieved_doc_refs": retrieved_doc_refs,
            "market_context": market_ctx,
            "allow_bluffing": bool(seller_cfg.allow_bluffing),
            "decision_trace": decision_trace,
        }

    def _select_proposal(
        self,
        *,
        strategy_mode: str,
        current_seller_price: float,
        buyer_offer: Optional[float],
        min_price: float,
        target_price: float,
        max_concession: float,
        next_round: int,
        max_rounds: int,
        gt_decision,
        rl_proposal: StrategicProposal,
    ) -> StrategicProposal:
        if strategy_mode == "fixed_price":
            return self._fixed_strategy.propose(
                current_seller_price=current_seller_price,
                buyer_offer=buyer_offer,
                min_acceptable_price=min_price,
                target_price=target_price,
                current_round=next_round,
                max_rounds=max_rounds,
            )
        if strategy_mode == "rule_based":
            return self._rule_strategy.propose(
                current_seller_price=current_seller_price,
                buyer_offer=buyer_offer,
                min_acceptable_price=min_price,
                target_price=target_price,
                current_round=next_round,
                max_rounds=max_rounds,
            )
        if strategy_mode == "game_theory":
            return gt_decision.proposal
        if strategy_mode == "rl":
            return rl_proposal

        # Default "hybrid": blend trained RL policy with Nash equilibrium safety checks.
        nash_price = float(gt_decision.snapshot["nash_price"])
        if (
            buyer_offer is not None
            and buyer_offer >= min_price
            and gt_decision.proposal.action == NegotiationAction.ACCEPT
        ):
            return StrategicProposal(
                action=NegotiationAction.ACCEPT,
                proposed_price=round(buyer_offer, 2),
                rationale=(
                    f"Hybrid (GT+RL): accepted ${buyer_offer:,.2f} clearing Nash target "
                    f"${nash_price:,.2f}."
                ),
                confidence=0.95,
            )

        if rl_proposal.metadata.get("rl_used"):
            rl_price = compute_counter_price(
                action=rl_proposal.action,
                current_seller_price=current_seller_price,
                buyer_offer=buyer_offer,
                min_acceptable_price=min_price,
                max_concession_per_turn=max_concession,
            )
            return StrategicProposal(
                action=rl_proposal.action,
                proposed_price=rl_price,
                rationale=(
                    f"Hybrid (RL+GT): {rl_proposal.rationale} "
                    f"Cross-checked with Nash=${nash_price:,.2f}."
                ),
                confidence=rl_proposal.confidence,
                metadata=rl_proposal.metadata,
            )

        return gt_decision.proposal

    @staticmethod
    def _last_seller_action(offer_history: Sequence[Any]) -> Optional[NegotiationAction]:
        for offer in reversed(offer_history):
            if getattr(offer, "actor", None) == "seller":
                try:
                    return NegotiationAction(offer.action_taken)
                except ValueError:
                    return None
        return None
