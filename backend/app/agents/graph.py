"""LangGraph multi-agent negotiation orchestrator with bounded conditional routing."""

from dataclasses import asdict
import re
import time
from typing import Any, Dict, List, Optional, Sequence, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.core.currency import format_inr
from app.agents.adaptive_strategy import AdaptiveAgenticStrategy, compute_opportunity_cost
from app.agents.buyer_analyzer import BuyerAnalysis, BuyerAnalyzer
from app.agents.intent_classifier import IntentClassifier
from app.agents.market_agent import MarketAgent, MarketContext
from app.agents.memory import (
    StrategicMemoryState,
    load_strategic_memory,
    update_strategic_memory,
)
from app.agents.schemas import (
    BuyerIntelligenceInput,
    BuyerIntelligenceOutput,
    EvidenceRetrievalInput,
    EvidenceRetrievalOutput,
    IntentClassification,
    MarketIntelligenceInput,
    MarketIntelligenceOutput,
    ToolExecutionEvent,
)
from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.rag_pipeline import RAGPipeline, RetrievalOutput
from app.core.security import sanitize_seller_secrets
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
from app.rag.graph_rag import HybridGraphRAGRetriever
from app.reinforcement_learning.rl_agent import RLNegotiationAgent
from app.reinforcement_learning.state import NegotiationStateObservation

logger = get_logger(__name__)

ALL_AGENT_TOOLS = (
    "buyer_intelligence",
    "market_intelligence",
    "evidence_rag",
    "strategy_agent",
)


class NegotiationGraphState(TypedDict):
    """Typed state passed through the LangGraph multi-agent negotiation workflow."""

    session_id: str
    strategy_mode: str
    asking_price: float
    current_seller_price: float
    min_acceptable_price: float
    target_price: float
    max_concession_per_turn: float
    next_round: int
    max_rounds: int
    prev_est_wtp: Optional[float]
    buyer_message: str
    buyer_offer: Optional[float]
    allow_bluffing: bool

    started_monotonic: float
    max_iterations: int
    turn_timeout_seconds: float
    max_retrieval_attempts: int

    intent_classification: Dict[str, Any]
    planned_tools: List[str]
    executed_tools: List[str]
    skipped_tools: List[str]
    tool_events: List[Dict[str, Any]]
    iteration: int
    next_step: str

    retrieval_attempts: int
    evidence_sufficient: bool
    retrieved_doc_refs: List[Dict[str, Any]]
    rag_low_confidence: bool
    rag_abstention_reason: Optional[str]
    graph_facts: List[Dict[str, Any]]
    graph_backend: str
    neo4j_connected: bool

    buyer_analysis: Optional[Dict[str, Any]]
    market_context: Optional[Dict[str, Any]]
    gt_snapshot: Dict[str, Any]
    rl_metadata: Dict[str, Any]
    proposal: Optional[Dict[str, Any]]
    prior_strategic_memory: Dict[str, Any]
    updated_strategic_memory: Dict[str, Any]
    tactical_posture: str
    posture_reason: str
    opportunity_cost: float
    rl_adviser_adopted: bool

    llm_calls_used: int
    timed_out: bool
    caps_tripped: List[str]


class RuntimeContext:
    """Non-serializable runtime dependencies bound for a single graph invocation."""

    def __init__(
        self,
        *,
        db: Optional[Session],
        bundle: SessionBundle,
        offer_history: Sequence[Any],
    ) -> None:
        self.db = db
        self.bundle = bundle
        self.offer_history = offer_history
        self.market_ctx_obj: Optional[MarketContext] = None
        self.buyer_analysis_obj: Optional[BuyerAnalysis] = None


def _clip_excerpt(content: str, limit: int = 320) -> str:
    """Clip retrieved knowledge strictly on complete sentence boundaries."""
    lines: List[str] = []
    for raw_ln in str(content).splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("#"):
            continue
        ln = re.sub(r"^[-*]\s+", "", ln)
        ln = re.sub(r"\*\*(.*?)\*\*", r"\1", ln)
        if ln.startswith(("Category:", "Market Price:", "Specifications:")):
            continue
        if ln.startswith("Description:"):
            ln = ln[len("Description:") :].strip()
        if ln:
            lines.append(ln)
    cleaned = " ".join(lines).strip()
    if not cleaned:
        return ""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    selected: List[str] = []
    total_len = 0
    for sent in sentences[:2]:
        if not sent.endswith((".", "!", "?")):
            continue
        projected = total_len + len(sent) + (1 if selected else 0)
        if selected and projected > limit:
            break
        selected.append(sent)
        total_len = projected
    if selected:
        return " ".join(selected)
    return cleaned[:limit] if cleaned.endswith((".", "!", "?")) else ""


class NegotiationMultiAgentGraph:
    """Conditional LangGraph Supervisor workflow coordinating specialized negotiation agents."""

    def __init__(
        self,
        *,
        intent_classifier: Optional[IntentClassifier] = None,
        buyer_analyzer: Optional[BuyerAnalyzer] = None,
        market_agent: Optional[MarketAgent] = None,
        rag_pipeline: Optional[RAGPipeline] = None,
        graph_rag: Optional[HybridGraphRAGRetriever] = None,
        game_theory_strategy: Optional[GameTheoryStrategy] = None,
        rl_agent: Optional[RLNegotiationAgent] = None,
    ) -> None:
        self.intent_classifier = intent_classifier or IntentClassifier()
        self.buyer_analyzer = buyer_analyzer or BuyerAnalyzer()
        self.market_agent = market_agent or MarketAgent()
        self.rag_pipeline = rag_pipeline
        self.graph_rag = graph_rag
        self.game_theory = game_theory_strategy or GameTheoryStrategy(curve="adaptive_nash")
        self.rl_agent = rl_agent or RLNegotiationAgent()
        self.adaptive_strategy = AdaptiveAgenticStrategy()
        self._rule_strategy = RuleBasedNegotiationStrategy()
        self._fixed_strategy = FixedPriceStrategy()

    def run(
        self,
        *,
        db: Optional[Session],
        bundle: SessionBundle,
        buyer_message: str,
        buyer_offer: Optional[float],
        next_round: int,
        offer_history: Sequence[Any],
    ) -> Dict[str, Any]:
        """Execute one bounded multi-agent turn via compiled LangGraph."""
        settings = get_settings()
        ctx = RuntimeContext(db=db, bundle=bundle, offer_history=offer_history)
        graph = self._build_graph(ctx).compile()

        session = bundle.session
        seller_cfg = bundle.seller_config

        initial_state: NegotiationGraphState = {
            "session_id": str(session.id),
            "strategy_mode": session.active_strategy.lower(),
            "asking_price": float(session.initial_asking_price),
            "current_seller_price": float(session.current_seller_price),
            "min_acceptable_price": float(seller_cfg.min_acceptable_price),
            "target_price": float(seller_cfg.target_price),
            "max_concession_per_turn": float(seller_cfg.max_concession_per_turn),
            "next_round": next_round,
            "max_rounds": int(session.max_rounds),
            "prev_est_wtp": session.est_buyer_wtp,
            "buyer_message": buyer_message,
            "buyer_offer": buyer_offer,
            "allow_bluffing": bool(seller_cfg.allow_bluffing),
            "started_monotonic": time.monotonic(),
            "max_iterations": settings.AGENT_MAX_ITERATIONS,
            "turn_timeout_seconds": settings.AGENT_TURN_TIMEOUT_SECONDS,
            "max_retrieval_attempts": settings.AGENT_MAX_RETRIEVAL_ATTEMPTS,
            "intent_classification": {},
            "planned_tools": [],
            "executed_tools": [],
            "skipped_tools": [],
            "tool_events": [],
            "iteration": 0,
            "next_step": "supervisor",
            "retrieval_attempts": 0,
            "evidence_sufficient": True,
            "retrieved_doc_refs": [],
            "rag_low_confidence": False,
            "rag_abstention_reason": None,
            "graph_facts": [],
            "graph_backend": "unavailable",
            "neo4j_connected": False,
            "buyer_analysis": None,
            "market_context": None,
            "gt_snapshot": {},
            "rl_metadata": {},
            "proposal": None,
            "prior_strategic_memory": {},
            "updated_strategic_memory": {},
            "tactical_posture": "ANCHOR_FIRM",
            "posture_reason": "",
            "opportunity_cost": 0.0,
            "rl_adviser_adopted": False,
            "llm_calls_used": 0,
            "timed_out": False,
            "caps_tripped": [],
        }

        final_state = graph.invoke(initial_state)
        total_ms = round((time.monotonic() - initial_state["started_monotonic"]) * 1000.0, 2)

        prop_dict = final_state.get("proposal") or {}
        proposal = StrategicProposal(
            action=NegotiationAction(prop_dict.get("action", NegotiationAction.COUNTER_HIGH.value)),
            proposed_price=prop_dict.get("proposed_price"),
            rationale=prop_dict.get("rationale", "Multi-agent supervisor proposal."),
            confidence=float(prop_dict.get("confidence", 0.75)),
            metadata=dict(prop_dict.get("metadata", {})),
        )

        buyer_info = final_state.get("buyer_analysis") or {}
        est_wtp = buyer_info.get("est_wtp", session.est_buyer_wtp)
        est_desperation = float(buyer_info.get("desperation", session.est_buyer_desperation or 0.3))

        market_ctx = ctx.market_ctx_obj or self.market_agent.get_market_context(
            product=bundle.product,
            inventory=bundle.inventory,
        )

        intent_info = final_state.get("intent_classification", {})
        decision_trace = sanitize_seller_secrets(
            {
                "orchestrator": "langgraph_supervisor",
                "intent": intent_info.get("primary_intent"),
                "secondary_intents": intent_info.get("secondary_intents", []),
                "risk_flags": intent_info.get("risk_flags", []),
                "planned_tools": final_state.get("planned_tools", []),
                "selected_tools": final_state.get("executed_tools", []),
                "skipped_tools": final_state.get("skipped_tools", []),
                "iterations": final_state.get("iteration", 0),
                "evidence_sufficient": final_state.get("evidence_sufficient", True),
                "retrieval_attempts": final_state.get("retrieval_attempts", 0),
                "rag_low_confidence": final_state.get("rag_low_confidence", False),
                "rag_abstention_reason": final_state.get("rag_abstention_reason"),
                "graph_facts": final_state.get("graph_facts", []),
                "graph_backend": final_state.get("graph_backend", "unavailable"),
                "neo4j_connected": final_state.get("neo4j_connected", False),
                "latency_ms": total_ms,
                "llm_calls_used": final_state.get("llm_calls_used", 0),
                "caps_tripped": final_state.get("caps_tripped", []),
                "timed_out": final_state.get("timed_out", False),
                "agent_events": final_state.get("tool_events", []),
                "buyer_analysis": buyer_info,
                "market_context": final_state.get("market_context")
                or {
                    "stock_tier": market_ctx.stock_tier,
                    "demand_index": market_ctx.demand_index,
                    "competition_index": market_ctx.competition_index,
                    "scarcity_pressure": market_ctx.scarcity_pressure,
                    "spot_price_multiplier": market_ctx.spot_price_multiplier,
                    "inventory_data_origin": "database_inventory",
                    "market_signal_origin": "simulated_market_signal",
                },
                "game_theory": final_state.get("gt_snapshot", {}),
                "rl_inference": final_state.get("rl_metadata", {}),
                "tactical_posture": final_state.get("tactical_posture", "ANCHOR_FIRM"),
                "posture_reason": final_state.get("posture_reason", ""),
                "opportunity_cost": final_state.get("opportunity_cost", 0.0),
                "rl_adviser_adopted": final_state.get("rl_adviser_adopted", False),
                "rag_chunks_count": len(final_state.get("retrieved_doc_refs", [])),
                "allow_bluffing": bool(seller_cfg.allow_bluffing),
            }
        )

        return {
            "proposal": proposal,
            "est_buyer_wtp": est_wtp,
            "est_buyer_desperation": est_desperation,
            "game_theory_snapshot": sanitize_seller_secrets(final_state.get("gt_snapshot", {})),
            "retrieved_doc_refs": final_state.get("retrieved_doc_refs", []),
            "market_context": market_ctx,
            "allow_bluffing": bool(seller_cfg.allow_bluffing),
            "strategic_memory": sanitize_seller_secrets(final_state.get("updated_strategic_memory", {})),
            "decision_trace": decision_trace,
        }

    def _build_graph(self, ctx: RuntimeContext) -> StateGraph:
        workflow = StateGraph(NegotiationGraphState)

        workflow.add_node("session_memory_loader", lambda s: self._node_memory_loader(s, ctx))
        workflow.add_node("intent_risk_classifier", lambda s: self._node_intent_classifier(s, ctx))
        workflow.add_node("supervisor", lambda s: self._node_supervisor(s, ctx))
        workflow.add_node("execute_planned_tools", lambda s: self._node_execute_tools(s, ctx))
        workflow.add_node("evidence_sufficiency", lambda s: self._node_evidence_sufficiency(s))
        workflow.add_node("strategy_evaluation", lambda s: self._node_strategy_evaluation(s, ctx))
        workflow.add_node("finalize", lambda s: self._node_finalize(s))

        workflow.add_edge(START, "session_memory_loader")
        workflow.add_edge("session_memory_loader", "intent_risk_classifier")
        workflow.add_edge("intent_risk_classifier", "supervisor")

        workflow.add_conditional_edges(
            "supervisor",
            lambda s: s["next_step"],
            {
                "execute_planned_tools": "execute_planned_tools",
                "strategy_evaluation": "strategy_evaluation",
                "finalize": "finalize",
            },
        )
        workflow.add_edge("execute_planned_tools", "evidence_sufficiency")
        workflow.add_conditional_edges(
            "evidence_sufficiency",
            lambda s: s["next_step"],
            {
                "supervisor": "supervisor",
                "strategy_evaluation": "strategy_evaluation",
                "finalize": "finalize",
            },
        )
        workflow.add_edge("strategy_evaluation", "finalize")
        workflow.add_edge("finalize", END)
        return workflow

    def _node_memory_loader(
        self, state: NegotiationGraphState, ctx: RuntimeContext
    ) -> Dict[str, Any]:
        t0 = time.monotonic()
        sess = ctx.bundle.session
        mem = load_strategic_memory(
            getattr(sess, "strategic_memory", None),
            buyer_identity_verified=bool(getattr(sess, "buyer_identity_verified", False)),
            memory_consent_granted=bool(getattr(sess, "memory_consent_granted", False)),
        )
        event = ToolExecutionEvent(
            iteration=0,
            node="session_memory_loader",
            tool_name="session_memory",
            status="executed",
            latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
            data_origin="database_inventory",
            summary=(
                f"Loaded {len(ctx.offer_history)} offers; scope={mem.memory_scope}; "
                f"prior_posture={mem.current_tactical_posture}"
            ),
        )
        return {
            "prior_strategic_memory": mem.model_dump(),
            "tool_events": [event.model_dump()],
        }

    def _node_intent_classifier(
        self, state: NegotiationGraphState, ctx: RuntimeContext
    ) -> Dict[str, Any]:
        t0 = time.monotonic()
        classification: IntentClassification = self.intent_classifier.classify(
            buyer_message=state["buyer_message"],
            buyer_offer=state["buyer_offer"],
            current_seller_price=state["current_seller_price"],
            min_acceptable_price=state["min_acceptable_price"],
            offer_history=ctx.offer_history,
            strategy_mode=state["strategy_mode"],
        )
        planned = list(classification.planned_tools)
        skipped = [t for t in ALL_AGENT_TOOLS if t not in planned]
        event = ToolExecutionEvent(
            iteration=0,
            node="intent_risk_classifier",
            tool_name="intent_classifier",
            status="executed",
            latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
            data_origin="policy_guardrail",
            summary=(
                f"Intent={classification.primary_intent.value}, "
                f"risk_flags={classification.risk_flags}, planned={planned}"
            ),
        )
        return {
            "intent_classification": classification.model_dump(mode="json"),
            "planned_tools": planned,
            "skipped_tools": skipped,
            "tool_events": state["tool_events"] + [event.model_dump()],
        }

    def _node_supervisor(
        self, state: NegotiationGraphState, _ctx: RuntimeContext
    ) -> Dict[str, Any]:
        iteration = state["iteration"] + 1
        elapsed = time.monotonic() - state["started_monotonic"]
        caps = list(state["caps_tripped"])

        if elapsed >= state["turn_timeout_seconds"]:
            caps.append("turn_timeout")
            return {
                "iteration": iteration,
                "timed_out": True,
                "caps_tripped": caps,
                "next_step": "finalize",
            }

        if iteration > state["max_iterations"]:
            caps.append("max_iterations")
            next_dest = "strategy_evaluation" if state["proposal"] is None else "finalize"
            return {
                "iteration": iteration - 1,
                "caps_tripped": caps,
                "next_step": next_dest,
            }

        planned = state["planned_tools"]
        executed = set(state["executed_tools"])
        pending_info_tools = [
            t
            for t in planned
            if t in ("buyer_intelligence", "market_intelligence", "evidence_rag")
            and (
                t not in executed
                or (
                    t == "evidence_rag"
                    and not state["evidence_sufficient"]
                    and state["retrieval_attempts"] < state["max_retrieval_attempts"]
                )
            )
        ]

        if pending_info_tools:
            return {"iteration": iteration, "next_step": "execute_planned_tools"}
        if "strategy_agent" in planned and "strategy_agent" not in executed:
            return {"iteration": iteration, "next_step": "strategy_evaluation"}
        return {"iteration": iteration, "next_step": "finalize"}

    def _node_execute_tools(
        self, state: NegotiationGraphState, ctx: RuntimeContext
    ) -> Dict[str, Any]:
        planned = state["planned_tools"]
        executed = list(state["executed_tools"])
        events = list(state["tool_events"])
        caps = list(state["caps_tripped"])
        updates: Dict[str, Any] = {}

        # 1. Buyer Intelligence (if planned & not yet executed)
        if "buyer_intelligence" in planned and "buyer_intelligence" not in executed:
            t0 = time.monotonic()
            inp = BuyerIntelligenceInput(
                buyer_message=state["buyer_message"],
                buyer_offer=state["buyer_offer"],
                initial_asking_price=state["asking_price"],
                current_round=state["next_round"],
                max_rounds=state["max_rounds"],
            )
            analysis = self.buyer_analyzer.analyze(
                buyer_message=inp.buyer_message,
                buyer_offer=inp.buyer_offer,
                offer_history=ctx.offer_history,
                initial_asking_price=inp.initial_asking_price,
                min_acceptable_price=state["min_acceptable_price"],
                current_round=inp.current_round,
                max_rounds=inp.max_rounds,
                prev_est_wtp=state["prev_est_wtp"],
            )
            ctx.buyer_analysis_obj = analysis
            out = BuyerIntelligenceOutput(
                est_wtp=analysis.est_wtp,
                wtp_confidence=analysis.wtp_confidence,
                desperation=analysis.desperation,
                pattern_tags=analysis.pattern_tags,
                uncertain_signals=analysis.uncertain_signals,
                budget_cap_detected=analysis.budget_cap_detected,
                concession_velocity=analysis.concession_velocity,
                rejection_streak=analysis.rejection_streak,
                observed_facts=analysis.observed_facts,
            )
            updates["buyer_analysis"] = out.model_dump()
            executed.append("buyer_intelligence")
            events.append(
                ToolExecutionEvent(
                    iteration=state["iteration"],
                    node="execute_planned_tools",
                    tool_name="buyer_intelligence",
                    status="executed",
                    latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                    data_origin="heuristic_estimate",
                    summary=f"WTP={format_inr(out.est_wtp)} (conf={out.wtp_confidence}), tags={out.pattern_tags}",
                ).model_dump()
            )

        # 2. Market Intelligence (if planned & not yet executed)
        if "market_intelligence" in planned and "market_intelligence" not in executed:
            t0 = time.monotonic()
            intent = state["intent_classification"].get("primary_intent")
            include_alts = intent == "COMPETITOR_CLAIM"
            inp = MarketIntelligenceInput(
                product_id=str(ctx.bundle.product.id),
                include_alternatives=include_alts,
            )
            market_ctx = self.market_agent.get_market_context(
                product=ctx.bundle.product,
                inventory=ctx.bundle.inventory,
                db=ctx.db,
                include_alternatives=inp.include_alternatives,
            )
            ctx.market_ctx_obj = market_ctx
            out = MarketIntelligenceOutput(
                inventory_qty=market_ctx.inventory_qty,
                stock_tier=market_ctx.stock_tier,
                demand_index=market_ctx.demand_index,
                competition_index=market_ctx.competition_index,
                scarcity_pressure=market_ctx.scarcity_pressure,
                spot_price_multiplier=market_ctx.spot_price_multiplier,
                competitive_pressure_note=market_ctx.competitive_pressure_note,
                verified_alternatives=market_ctx.verified_alternatives,
            )
            updates["market_context"] = out.model_dump()
            executed.append("market_intelligence")
            events.append(
                ToolExecutionEvent(
                    iteration=state["iteration"],
                    node="execute_planned_tools",
                    tool_name="market_intelligence",
                    status="executed",
                    latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                    data_origin="database_inventory",
                    summary=(
                        f"stock={out.stock_tier}, scarcity={out.scarcity_pressure}, "
                        f"alternatives={len(out.verified_alternatives)}"
                    ),
                ).model_dump()
            )

        # 3. Evidence / Hybrid RAG Retrieval (bounded attempts)
        should_retrieve = (
            "evidence_rag" in planned
            and (
                "evidence_rag" not in executed
                or (
                    not state["evidence_sufficient"]
                    and state["retrieval_attempts"] < state["max_retrieval_attempts"]
                )
            )
        )
        if should_retrieve:
            t0 = time.monotonic()
            attempt = state["retrieval_attempts"] + 1
            broaden = attempt > 1
            if (self.graph_rag is not None or self.rag_pipeline is not None) and ctx.db is not None:
                rag_inp = EvidenceRetrievalInput(
                    query=f"{ctx.bundle.product.sku} {ctx.bundle.product.name} {state['buyer_message']}".strip(),
                    product_sku=ctx.bundle.product.sku,
                    top_k=3,
                    broaden_scope=broaden,
                )
                filters = (
                    RetrievalFilters(include_confidential=False)
                    if broaden
                    else RetrievalFilters(product_id=rag_inp.product_sku, include_confidential=False)
                )
                try:
                    if self.graph_rag is not None:
                        retrieval = self.graph_rag.retrieve(
                            ctx.db,
                            query=rag_inp.query,
                            top_k=rag_inp.top_k,
                            filters=filters,
                        )
                    else:
                        assert self.rag_pipeline is not None
                        retrieval = self.rag_pipeline.retrieve(
                            ctx.db,
                            query=rag_inp.query,
                            top_k=rag_inp.top_k,
                            filters=filters,
                        )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Evidence retrieval failed (%s); continuing without RAG chunks.", exc)
                    retrieval = RetrievalOutput(chunks=[], low_confidence=True)
                    caps.append("rag_error")
                refs = [
                    {
                        "chunk_id": chunk.chunk_id,
                        "doc_key": chunk.doc_key,
                        "title": chunk.title,
                        "section": chunk.metadata.get("section", "General"),
                        "excerpt": _clip_excerpt(chunk.content),
                        "dense_rank": chunk.dense_rank,
                        "dense_score": chunk.dense_score,
                        "sparse_rank": chunk.sparse_rank,
                        "sparse_score": chunk.sparse_score,
                        "rrf_score": chunk.rrf_score,
                        "rerank_score": chunk.rerank_score,
                    }
                    for chunk in retrieval.chunks
                ]
                # Prioritize novel (not-yet-presented) evidence chunks across rounds while keeping relevance.
                prior_ev = set(
                    (state.get("prior_strategic_memory") or {})
                    .get("observed_facts", {})
                    .get("previously_presented_evidence", [])
                )
                novel_refs = [r for r in refs if str(r.get("chunk_id")) not in prior_ev]
                seen_refs = [r for r in refs if str(r.get("chunk_id")) in prior_ev]
                ordered_refs = (novel_refs + seen_refs)[: rag_inp.top_k]

                sufficient = len(ordered_refs) > 0 and not retrieval.low_confidence
                abstention = (
                    None
                    if sufficient
                    else "Retrieved knowledge chunks lacked high-confidence verification."
                )
                rag_out = EvidenceRetrievalOutput(
                    chunks=ordered_refs,
                    low_confidence=retrieval.low_confidence,
                    sufficient=sufficient,
                    abstention_reason=abstention,
                    retrieval_attempt=attempt,
                )
                updates["retrieved_doc_refs"] = rag_out.chunks
                updates["rag_low_confidence"] = rag_out.low_confidence
                updates["rag_abstention_reason"] = rag_out.abstention_reason
                updates["graph_facts"] = getattr(retrieval, "graph_facts", [])
                updates["graph_backend"] = getattr(retrieval, "graph_backend", "hybrid_only")
                updates["neo4j_connected"] = bool(getattr(retrieval, "neo4j_connected", False))
                updates["retrieval_attempts"] = attempt
                updates["evidence_sufficient"] = len(rag_out.chunks) > 0
                if "evidence_rag" not in executed:
                    executed.append("evidence_rag")
                events.append(
                    ToolExecutionEvent(
                        iteration=state["iteration"],
                        node="execute_planned_tools",
                        tool_name="evidence_rag",
                        status="executed",
                        latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                        data_origin="hybrid_rag",
                        summary=f"attempt={attempt}, broaden={broaden}, chunks={len(refs)}, low_conf={rag_out.low_confidence}",
                    ).model_dump()
                )
            else:
                updates["retrieval_attempts"] = attempt
                updates["evidence_sufficient"] = True
                updates["rag_low_confidence"] = True
                updates["rag_abstention_reason"] = "RAG pipeline not attached."
                if "evidence_rag" not in executed:
                    executed.append("evidence_rag")
                caps.append("rag_unavailable")
                events.append(
                    ToolExecutionEvent(
                        iteration=state["iteration"],
                        node="execute_planned_tools",
                        tool_name="evidence_rag",
                        status="skipped",
                        latency_ms=0.0,
                        data_origin="hybrid_rag",
                        summary="RAG pipeline not configured; skipped.",
                    ).model_dump()
                )

        updates["executed_tools"] = executed
        updates["tool_events"] = events
        updates["caps_tripped"] = caps
        return updates

    def _node_evidence_sufficiency(self, state: NegotiationGraphState) -> Dict[str, Any]:
        planned = state["planned_tools"]
        needs_retrieval = "evidence_rag" in planned
        if (
            needs_retrieval
            and not state["retrieved_doc_refs"]
            and state["retrieval_attempts"] < state["max_retrieval_attempts"]
            and state["iteration"] < state["max_iterations"]
        ):
            return {"evidence_sufficient": False, "next_step": "supervisor"}

        if "strategy_agent" in planned and "strategy_agent" not in state["executed_tools"]:
            return {"next_step": "strategy_evaluation"}
        return {"next_step": "finalize"}

    def _node_strategy_evaluation(
        self, state: NegotiationGraphState, ctx: RuntimeContext
    ) -> Dict[str, Any]:
        t0 = time.monotonic()
        executed = list(state["executed_tools"])
        events = list(state["tool_events"])
        intent_info = state["intent_classification"]
        strategy_mode = state["strategy_mode"]

        buyer_offer = state["buyer_offer"]
        current_seller_price = state["current_seller_price"]
        min_price = state["min_acceptable_price"]
        target_price = state["target_price"]
        max_concession = state["max_concession_per_turn"]
        next_round = state["next_round"]
        max_rounds = state["max_rounds"]

        # Fast-path acceptable offer without heavy GT/RL work when straightforward.
        if (
            intent_info.get("fast_path_accept")
            and buyer_offer is not None
            and buyer_offer >= current_seller_price
        ):
            prop = StrategicProposal(
                action=NegotiationAction.ACCEPT,
                proposed_price=round(buyer_offer, 2),
                rationale=f"Fast-path acceptance: buyer offer {format_inr(buyer_offer)} meets asking price {format_inr(current_seller_price)}.",
                confidence=1.0,
            )
            executed.append("strategy_agent")
            events.append(
                ToolExecutionEvent(
                    iteration=state["iteration"],
                    node="strategy_evaluation",
                    tool_name="strategy_agent",
                    status="executed",
                    latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                    data_origin="deterministic_engine",
                    summary=f"Fast-path ACCEPT at {format_inr(buyer_offer)}",
                ).model_dump()
            )
            return {
                "proposal": asdict(prop),
                "executed_tools": executed,
                "tool_events": events,
            }

        buyer_info = state.get("buyer_analysis") or {}
        est_wtp = float(
            buyer_info.get("est_wtp")
            or state.get("prev_est_wtp")
            or (buyer_offer * 1.15 if buyer_offer else state["asking_price"] * 0.90)
        )
        desperation = float(buyer_info.get("desperation", 0.35))

        market_info = state.get("market_context")
        if market_info is None:
            m_ctx = self.market_agent.get_market_context(
                product=ctx.bundle.product,
                inventory=ctx.bundle.inventory,
            )
            ctx.market_ctx_obj = m_ctx
            demand_idx = m_ctx.demand_index
            comp_idx = m_ctx.competition_index
            inv_qty = m_ctx.inventory_qty
        else:
            demand_idx = float(market_info["demand_index"])
            comp_idx = float(market_info["competition_index"])
            inv_qty = int(market_info["inventory_qty"])

        gt_decision = self.game_theory.evaluate(
            initial_asking_price=state["asking_price"],
            current_seller_price=current_seller_price,
            min_acceptable_price=min_price,
            target_price=target_price,
            max_concession_per_turn=max_concession,
            buyer_offer=buyer_offer,
            est_buyer_wtp=est_wtp,
            buyer_desperation=desperation,
            demand_index=demand_idx,
            competition_index=comp_idx,
            inventory_qty=inv_qty,
            current_round=next_round,
            max_rounds=max_rounds,
        )

        prev_seller_action = self._last_seller_action(ctx.offer_history)
        obs = NegotiationStateObservation(
            current_seller_price=current_seller_price,
            initial_asking_price=state["asking_price"],
            min_acceptable_price=min_price,
            buyer_offer=buyer_offer,
            est_buyer_wtp=est_wtp,
            est_buyer_desperation=desperation,
            inventory_qty=inv_qty,
            market_demand_index=demand_idx,
            current_round=next_round,
            max_rounds=max_rounds,
            previous_action=prev_seller_action,
        )
        rl_proposal = self.rl_agent.propose(obs)

        prev_mem = StrategicMemoryState.model_validate(state["prior_strategic_memory"])
        opp_cost = compute_opportunity_cost(
            initial_asking_price=state["asking_price"],
            min_acceptable_price=min_price,
            inventory_qty=inv_qty,
            demand_index=demand_idx,
        )

        posture = "CONTROLLED_CONCESSION"
        posture_reason = "Strategy evaluation completed."
        rl_adopted = False

        if strategy_mode == "agentic":
            agentic_res = self.adaptive_strategy.decide(
                initial_asking_price=state["asking_price"],
                current_seller_price=current_seller_price,
                min_acceptable_price=min_price,
                target_price=target_price,
                max_concession_per_turn=max_concession,
                buyer_offer=buyer_offer,
                est_buyer_wtp=est_wtp,
                buyer_desperation=desperation,
                concession_velocity=float(buyer_info.get("concession_velocity", 0.0)),
                rejection_streak=int(buyer_info.get("rejection_streak", 0)),
                demand_index=demand_idx,
                competition_index=comp_idx,
                inventory_qty=inv_qty,
                current_round=next_round,
                max_rounds=max_rounds,
                gt_decision=gt_decision,
                rl_proposal=rl_proposal,
                memory=prev_mem,
                has_competitor_claim=(
                    intent_info.get("primary_intent") == "COMPETITOR_CLAIM"
                    or "COMPETITOR_CLAIM" in intent_info.get("secondary_intents", [])
                ),
                verified_alternatives_count=len(
                    (market_info or {}).get("verified_alternatives", [])
                ),
                evidence_available=len(state.get("retrieved_doc_refs", [])) > 0,
            )
            final_proposal = agentic_res.proposal
            posture = agentic_res.posture
            posture_reason = agentic_res.posture_reason
            opp_cost = agentic_res.opportunity_cost
            rl_adopted = agentic_res.rl_adviser_adopted
        else:
            final_proposal = self._select_proposal(
                strategy_mode=strategy_mode,
                current_seller_price=current_seller_price,
                buyer_offer=buyer_offer,
                min_price=min_price,
                target_price=target_price,
                max_concession=max_concession,
                next_round=next_round,
                max_rounds=max_rounds,
                gt_decision=gt_decision,
                rl_proposal=rl_proposal,
            )
            if final_proposal.action == NegotiationAction.ACCEPT:
                posture = "CLOSE_DEAL"
            elif final_proposal.action == NegotiationAction.REJECT:
                posture = "CREDIBLE_REFUSAL"
            elif state.get("retrieved_doc_refs"):
                posture = "EVIDENCE_DEFENSE"
            rl_adopted = bool(rl_proposal.metadata.get("rl_used") and strategy_mode in ("rl", "hybrid"))

        executed.append("strategy_agent")
        events.append(
            ToolExecutionEvent(
                iteration=state["iteration"],
                node="strategy_evaluation",
                tool_name="strategy_agent",
                status="executed",
                latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                data_origin="deterministic_engine",
                summary=f"Selected {final_proposal.action.value} (posture={posture}, proposed_price={final_proposal.proposed_price})",
            ).model_dump()
        )
        return {
            "proposal": asdict(final_proposal),
            "gt_snapshot": gt_decision.snapshot,
            "rl_metadata": rl_proposal.metadata,
            "tactical_posture": posture,
            "posture_reason": posture_reason,
            "opportunity_cost": opp_cost,
            "rl_adviser_adopted": rl_adopted,
            "executed_tools": executed,
            "tool_events": events,
        }

    def _node_finalize(self, state: NegotiationGraphState) -> Dict[str, Any]:
        proposal_dict = state.get("proposal")
        posture = state.get("tactical_posture") or "ANCHOR_FIRM"
        posture_reason = state.get("posture_reason") or ""

        if proposal_dict is None:
            current_price = state["current_seller_price"]
            prop = StrategicProposal(
                action=NegotiationAction.COUNTER_HIGH,
                proposed_price=current_price,
                rationale="Answered buyer inquiry using grounded evidence while maintaining asking price.",
                confidence=0.85,
            )
            proposal_dict = asdict(prop)
            posture = "EVIDENCE_DEFENSE" if state.get("retrieved_doc_refs") else "ANCHOR_FIRM"
            posture_reason = "Inquiry turn defended with verified product evidence."

        prev_mem = load_strategic_memory(state.get("prior_strategic_memory"))
        buyer_info = state.get("buyer_analysis") or {}
        raw_action = proposal_dict.get("action", NegotiationAction.COUNTER_HIGH.value)
        action_str = raw_action.value if isinstance(raw_action, NegotiationAction) else str(raw_action)
        proposed_price = float(proposal_dict.get("proposed_price") or state["current_seller_price"])
        session_status = "ACCEPTED" if action_str == NegotiationAction.ACCEPT.value else "ACTIVE"

        updated_mem = update_strategic_memory(
            prev_memory=prev_mem,
            round_number=state["next_round"],
            buyer_message=state["buyer_message"],
            buyer_offer=state["buyer_offer"],
            budget_cap_detected=buyer_info.get("budget_cap_detected"),
            est_wtp=buyer_info.get("est_wtp", state.get("prev_est_wtp")),
            desperation=float(buyer_info.get("desperation", 0.35)),
            wtp_confidence=float(buyer_info.get("wtp_confidence", 0.4)),
            uncertain_signals=buyer_info.get("uncertain_signals", []),
            seller_action=action_str,
            seller_price=proposed_price,
            session_status=session_status,
            new_posture=posture,  # type: ignore[arg-type]
            posture_reason=posture_reason,
            retrieved_doc_refs=state.get("retrieved_doc_refs", []),
            opportunity_cost=float(state.get("opportunity_cost", 0.0)),
        )

        return {
            "proposal": proposal_dict,
            "tactical_posture": posture,
            "posture_reason": posture_reason,
            "updated_strategic_memory": updated_mem.model_dump(),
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

        # Default "hybrid": defend extreme lowballs (< 65% of floor), else blend GT + RL.
        raw_nash = gt_decision.snapshot.get("nash_price")
        nash_note = (
            format_inr(float(raw_nash))
            if (gt_decision.snapshot.get("zopa_exists") and raw_nash is not None)
            else "N/A (no ZOPA)"
        )
        if buyer_offer is not None and buyer_offer < min_price * 0.65:
            return StrategicProposal(
                action=NegotiationAction.REJECT,
                proposed_price=current_seller_price,
                rationale=(
                    f"Hybrid lowball defense: offer {format_inr(buyer_offer)} is far below threshold; "
                    f"holding anchor at {format_inr(current_seller_price)}."
                ),
                confidence=0.90,
            )

        if (
            buyer_offer is not None
            and buyer_offer >= min_price
            and gt_decision.proposal.action == NegotiationAction.ACCEPT
        ):
            return StrategicProposal(
                action=NegotiationAction.ACCEPT,
                proposed_price=round(buyer_offer, 2),
                rationale=(
                    f"Hybrid (GT+RL): accepted {format_inr(buyer_offer)} clearing Nash target "
                    f"{nash_note}."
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
                    f"Cross-checked with Nash={nash_note}."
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
