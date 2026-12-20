"""LangGraph topology & Strategy Lab simulation endpoints (real backend metrics, zero fabrication)."""

from typing import Any, Dict, List, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.dependencies import get_rl_agent
from app.api.routes.auth import developer
from app.reinforcement_learning.benchmark import run_comparative_evaluation
from app.reinforcement_learning.environment import BUYER_PERSONAS
from app.reinforcement_learning.rl_agent import RLNegotiationAgent

router = APIRouter(
    tags=["Observatory & Strategy Lab"],
    dependencies=[Depends(developer)],
)

StrategyLiteral = Literal[
    "fixed_price", "rule_based", "game_theory", "rl", "hybrid", "agentic"
]


class StrategyLabRunRequest(BaseModel):
    """Input configuration for running a controlled real Strategy Lab benchmark."""

    strategies: List[StrategyLiteral] = Field(
        default_factory=lambda: [
            "fixed_price",
            "rule_based",
            "game_theory",
            "rl",
            "hybrid",
            "agentic",
        ],
        min_length=1,
        max_length=6,
    )
    personas: List[str] = Field(default_factory=list)
    episodes_per_seed: int = Field(default=16, ge=4, le=40)
    seeds: List[int] = Field(default_factory=lambda: [101, 202], min_length=1, max_length=3)
    max_rounds: int = Field(default=8, ge=4, le=12)


@router.get("/observatory/topology")
def get_agent_topology() -> Dict[str, Any]:
    """Return the exact LangGraph multi-agent workflow nodes, edges, and tool roster."""
    nodes = [
        {"id": "start", "label": "START", "kind": "terminal", "description": "Incoming buyer turn"},
        {
            "id": "session_memory_loader",
            "label": "Memory Loader",
            "kind": "state",
            "description": "Load consent-gated strategic facts & hypotheses",
        },
        {
            "id": "intent_risk_classifier",
            "label": "Intent & Risk Classifier",
            "kind": "classifier",
            "description": "Detect negotiation intent, stalls, & prompt injection flags",
        },
        {
            "id": "supervisor",
            "label": "Supervisor Router",
            "kind": "router",
            "description": "Plan bounded conditional tool calls (max iterations & timeout)",
        },
        {
            "id": "execute_planned_tools",
            "label": "Tool Executor",
            "kind": "tools",
            "description": "Buyer Intelligence, Market Context, Hybrid GraphRAG",
        },
        {
            "id": "evidence_sufficiency",
            "label": "Evidence Gate",
            "kind": "guard",
            "description": "Verify retrieved chunks/facts before strategy scoring",
        },
        {
            "id": "strategy_evaluation",
            "label": "Strategy Engine",
            "kind": "strategy",
            "description": "Game Theory Nash ZOPA + RL Q-Adviser + Credible Refusal",
        },
        {
            "id": "finalize",
            "label": "Decision Validator & Audit",
            "kind": "guardrail",
            "description": "Lock price >= floor & validate structured LLM reply",
        },
    ]
    edges = [
        {"id": "e1", "source": "start", "target": "session_memory_loader", "label": "init"},
        {"id": "e2", "source": "session_memory_loader", "target": "intent_risk_classifier", "label": "memory"},
        {"id": "e3", "source": "intent_risk_classifier", "target": "supervisor", "label": "intent"},
        {"id": "e4", "source": "supervisor", "target": "execute_planned_tools", "label": "tools_planned", "conditional": True},
        {"id": "e5", "source": "supervisor", "target": "strategy_evaluation", "label": "direct_strategy", "conditional": True},
        {"id": "e6", "source": "execute_planned_tools", "target": "evidence_sufficiency", "label": "check"},
        {"id": "e7", "source": "evidence_sufficiency", "target": "supervisor", "label": "refine_rag", "conditional": True},
        {"id": "e8", "source": "evidence_sufficiency", "target": "strategy_evaluation", "label": "sufficient", "conditional": True},
        {"id": "e9", "source": "strategy_evaluation", "target": "finalize", "label": "validated_proposal"},
    ]
    return {
        "orchestrator": "langgraph_supervisor",
        "nodes": nodes,
        "edges": edges,
        "available_personas": list(BUYER_PERSONAS.keys()),
    }


@router.post("/strategy-lab/run")
def run_strategy_lab_benchmark(
    payload: StrategyLabRunRequest = StrategyLabRunRequest(),
    rl_agent: RLNegotiationAgent = Depends(get_rl_agent),
) -> Dict[str, Any]:
    """Execute a live controlled comparative benchmark across seller strategies."""
    report = run_comparative_evaluation(
        seeds=payload.seeds,
        episodes_per_seed=payload.episodes_per_seed,
        strategies=payload.strategies,
        personas_filter=payload.personas or None,
        max_rounds=payload.max_rounds,
        rl_agent=rl_agent,
    )
    report["data_origin"] = "simulated_benchmark"
    report["available_personas"] = list(BUYER_PERSONAS.keys())
    report["personas_evaluated"] = (
        [p for p in payload.personas if p in BUYER_PERSONAS]
        if payload.personas
        else list(BUYER_PERSONAS.keys())
    )
    return report
