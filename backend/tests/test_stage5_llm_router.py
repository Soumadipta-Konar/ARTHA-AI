"""Stage 5 unit & integration tests:
- Runtime query/negotiation answering: Gemini -> Groq -> Deterministic Fallback
- Synthetic dataset creation: Adaption Labs -> Gemini -> Groq -> Deterministic Fallback
"""

import json
import re
from typing import Any, List

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.agents.response_generator import ResponseGenerator
from app.agents.seller_agent import SellerAgent
from app.api.dependencies import get_graph_client, get_llm_router, get_rl_agent
from app.core.config import Settings, get_settings
from app.database.db import get_db
from app.database.models import Product
from app.llm.adaption import AdaptionLabsProvider
from app.llm.base import AgentTier, LLMCallMetadata, ProviderError, ProviderName
from app.llm.groq import GroqProvider
from app.llm.guard import CreditGuard
from app.llm.router import LLMProviderRouter
from app.llm.synthetic_data import SyntheticDatasetGenerator
from app.negotiation.negotiation_engine import NegotiationEngine
from app.negotiation.strategy import NegotiationAction, ValidatedDecision
from app.rag.dense_retriever import DenseRetriever
from app.rag.embeddings import EmbeddingService
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.rag_pipeline import RAGPipeline
from app.rag.reranker import CrossEncoderReranker
from app.rag.sparse_retriever import SparseRetriever
from app.services.seed_service import seed_database
from app.main import app


class _FakeGeminiProvider:
    """In-memory fake Gemini provider for offline deterministic router testing."""

    provider_name: ProviderName = "gemini"

    def __init__(
        self,
        *,
        configured: bool = True,
        reply_text: str = "",
        should_fail: bool = False,
        primary_model: str = "gemini-2.5-flash",
        fast_model: str = "gemini-2.5-flash",
    ) -> None:
        self._configured = configured
        self._reply_text = reply_text
        self._should_fail = should_fail
        self.primary_model = primary_model
        self.fast_model = fast_model
        self.calls: List[dict[str, Any]] = []

    def is_configured(self) -> bool:
        return self._configured

    def model_for_tier(self, tier: AgentTier) -> str:
        return self.fast_model if tier == "fast" else self.primary_model

    def generate(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
        purpose: str,
        tier: AgentTier = "reasoning",
        temperature: float = 0.35,
        max_tokens: int = 600,
        json_mode: bool = True,
    ) -> tuple[str, LLMCallMetadata]:
        self.calls.append(
            {
                "purpose": purpose,
                "tier": tier,
                "model": self.model_for_tier(tier),
            }
        )
        if self._should_fail:
            raise ProviderError("Simulated Gemini failure")
        return self._reply_text, LLMCallMetadata(
            provider="gemini",
            model=self.model_for_tier(tier),
            latency_ms=12.5,
            prompt_tokens=60,
            completion_tokens=40,
            total_tokens=100,
            fallback_used=False,
            tier=tier,
        )


def test_adaption_primary_responses_api_retries_and_tracks_usage() -> None:
    """Adaption Labs adapter targets `/responses`, retries 503s, and records CreditGuard tokens."""
    seen_requests: List[dict[str, Any]] = []
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        seen_requests.append(
            {
                "url": str(request.url),
                "auth": request.headers.get("authorization"),
                "body": json.loads(request.content.decode("utf-8")),
            }
        )
        if attempts["count"] == 1:
            return httpx.Response(503, json={"error": "temporary overload"})
        return httpx.Response(
            200,
            json={
                "output_text": json.dumps(
                    {
                        "scenarios": [
                            {
                                "scenario_id": "syn-1",
                                "buyer_persona": "Enterprise Buyer",
                                "opening_message": "Requesting 5% fleet pricing on H100.",
                                "target_price_ratio": 0.95,
                                "urgency_level": "high",
                                "tactic": "volume_discount",
                            }
                        ]
                    }
                ),
                "usage": {"input_tokens": 90, "output_tokens": 35, "total_tokens": 125},
            },
        )

    guard = CreditGuard(offline_mode=False, budgets={"adaption": 2000})
    provider = AdaptionLabsProvider(
        api_key="test-adaption-secret",
        guard=guard,
        max_retries=2,
        transport=httpx.MockTransport(handler),
    )

    text, meta = provider.generate(
        system_instruction="Generate scenarios.",
        user_prompt="Create 1 GPU buyer scenario.",
        purpose="synthetic_dataset_generation",
        tier="reasoning",
        json_mode=True,
    )

    assert attempts["count"] == 2
    assert seen_requests[0]["url"] == "https://api.prod.adaptionlabs.ai/api/v1/responses"
    assert seen_requests[0]["auth"] == "Bearer test-adaption-secret"
    assert seen_requests[0]["body"]["model"] == "qwen3.8-27b"
    assert meta.provider == "adaption"
    assert meta.model == "qwen3.8-27b"
    assert meta.total_tokens == 125
    assert guard.spent["adaption"] == 125
    assert "Enterprise Buyer" in text


def test_query_routing_excludes_adaption_and_falls_back_gemini_to_groq() -> None:
    """Query/negotiation roles NEVER call Adaption; they route Gemini -> Groq with tier selection."""
    adaption_calls = {"count": 0}
    groq_bodies: List[dict[str, Any]] = []

    def adaption_should_not_run(request: httpx.Request) -> httpx.Response:
        adaption_calls["count"] += 1
        return httpx.Response(200, json={"output_text": "{}"})

    def groq_ok_handler(request: httpx.Request) -> httpx.Response:
        groq_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "reply": "Firm counter at $950.00.",
                                    "quoted_price": 950.0,
                                    "action": "COUNTER",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 50, "completion_tokens": 30, "total_tokens": 80},
            },
        )

    guard = CreditGuard(
        offline_mode=False,
        budgets={"adaption": 2000, "gemini": 2000, "groq": 2000},
    )
    adaption = AdaptionLabsProvider(
        api_key="adaption-key",
        guard=guard,
        transport=httpx.MockTransport(adaption_should_not_run),
    )
    gemini = _FakeGeminiProvider(configured=True, should_fail=True)
    groq = GroqProvider(
        api_key="groq-key",
        guard=guard,
        max_retries=0,
        transport=httpx.MockTransport(groq_ok_handler),
    )
    router = LLMProviderRouter(
        providers=[adaption, gemini, groq],
        guard=guard,
        query_order=("adaption", "gemini", "groq"),  # even if overridden, query path blocks adaption
        dataset_order=("adaption", "gemini", "groq"),
    )

    assert "adaption" not in router.configured_providers()
    assert router.configured_dataset_providers()[0] == "adaption"

    res = router.generate(
        system_instruction="Classify intent.",
        user_prompt="I can do $900.",
        purpose="classify",
        agent_role="intent_classifier",
        temperature=0.0,
        json_mode=True,
    )

    assert adaption_calls["count"] == 0
    assert len(gemini.calls) == 1
    assert len(groq_bodies) == 1
    assert groq_bodies[0]["model"] == "llama-3.1-8b-instant"
    assert groq_bodies[0]["temperature"] > 0.0
    assert res.metadata.provider == "groq"
    assert res.metadata.tier == "fast"
    assert res.metadata.fallback_used is True
    assert res.metadata.total_tokens == 80
    assert any("gemini:" in err for err in res.errors)


def test_synthetic_dataset_generation_uses_adaption_primary_and_deterministic_fallback() -> None:
    """SyntheticDatasetGenerator uses Adaption Labs primary and cleanly degrades when offline."""
    adaption_bodies: List[dict[str, Any]] = []

    def adaption_handler(request: httpx.Request) -> httpx.Response:
        adaption_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "output_text": json.dumps(
                    {
                        "scenarios": [
                            {
                                "scenario_id": "syn-h100-1",
                                "buyer_persona": "Cloud CTO",
                                "opening_message": "Can we close 4 units near $920.00 each?",
                                "target_price_ratio": 0.92,
                                "urgency_level": "high",
                                "tactic": "bulk_order_leverage",
                            }
                        ]
                    }
                ),
                "usage": {"total_tokens": 110},
            },
        )

    router = LLMProviderRouter.from_settings(
        Settings(
            LLM_OFFLINE_MODE=False,
            ADAPTION_API_KEY="adaption-synthetic-key",
            GROQ_API_KEY="groq-unused-for-synthetic",
            BUDGET_ADAPTION=5000,
        ),
        adaption_transport=httpx.MockTransport(adaption_handler),
    )
    generator = SyntheticDatasetGenerator(router=router)
    batch = generator.generate_scenarios(
        product_name="H100 NVL Compute Node",
        category="Compute",
        list_price=1000.0,
        count=1,
    )

    assert len(adaption_bodies) == 1
    assert adaption_bodies[0]["model"] == "qwen3.8-27b"
    assert batch.provider == "adaption"
    assert batch.fallback_used is False
    assert batch.total_tokens == 110
    assert len(batch.scenarios) == 1
    assert batch.scenarios[0].buyer_persona == "Cloud CTO"

    # Offline fallback produces schema-valid deterministic scenarios with zero HTTP calls.
    offline_router = LLMProviderRouter.from_settings(
        Settings(LLM_OFFLINE_MODE=True, ADAPTION_API_KEY="adaption-synthetic-key")
    )
    offline_batch = SyntheticDatasetGenerator(router=offline_router).generate_scenarios(
        product_name="H100 NVL Compute Node",
        category="Compute",
        list_price=1000.0,
        count=2,
    )
    assert offline_batch.provider == "deterministic_fallback"
    assert offline_batch.fallback_used is True
    assert len(offline_batch.scenarios) == 2


def test_credit_guard_offline_mode_and_budget_blocks_remote_calls() -> None:
    """Offline mode and exhausted budgets cleanly degrade to deterministic fallback with 0 HTTP calls."""
    remote_calls = {"count": 0}

    def counting_handler(request: httpx.Request) -> httpx.Response:
        remote_calls["count"] += 1
        return httpx.Response(200, json={"output_text": "{}"})

    offline_settings = Settings(
        LLM_OFFLINE_MODE=True,
        ADAPTION_API_KEY="secret-a",
        GROQ_API_KEY="secret-g",
    )
    offline_router = LLMProviderRouter.from_settings(
        offline_settings,
        adaption_transport=httpx.MockTransport(counting_handler),
        groq_transport=httpx.MockTransport(counting_handler),
    )
    res_offline = offline_router.generate(
        system_instruction="Test",
        user_prompt="Hello",
        purpose="test",
    )
    assert remote_calls["count"] == 0
    assert res_offline.text == ""
    assert res_offline.metadata.provider == "deterministic_fallback"
    assert res_offline.metadata.fallback_used is True
    assert "offline_mode_enabled" in res_offline.errors

    # Budget smaller than minimum estimated call units blocks Adaption on dataset_generation and falls through to Gemini.
    guard = CreditGuard(offline_mode=False, budgets={"adaption": 100, "gemini": 5000})
    adaption = AdaptionLabsProvider(
        api_key="secret-a",
        guard=guard,
        transport=httpx.MockTransport(counting_handler),
    )
    gemini = _FakeGeminiProvider(configured=True, reply_text='{"scenarios": []}')
    budget_router = LLMProviderRouter(
        providers=[adaption, gemini],
        guard=guard,
        dataset_order=("adaption", "gemini"),
    )

    res_budget = budget_router.generate(
        system_instruction="Generate data",
        user_prompt="Create samples",
        purpose="budget_test",
        agent_role="dataset_generation",
        max_tokens=400,
    )
    assert remote_calls["count"] == 0
    assert res_budget.metadata.provider == "gemini"
    assert res_budget.metadata.fallback_used is True
    assert any("budget exceeded" in err for err in res_budget.errors)


def test_response_generator_and_engine_with_groq_query_router_and_audit_override(
    db_session,
) -> None:
    """Negotiation queries route through query providers (Groq when Gemini unset), never Adaption."""
    seed_database(db_session)
    product = db_session.scalar(select(Product))
    assert product is not None

    adaption_calls = {"count": 0}

    def adaption_unused(request: httpx.Request) -> httpx.Response:
        adaption_calls["count"] += 1
        return httpx.Response(500)

    def valid_groq_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        instructions = body["messages"][0]["content"]
        price_match = re.search(r"LOCKED_PRICE:\s*\$([0-9,]+\.\d{2})", instructions)
        action_match = re.search(r"LOCKED_ACTION:\s*([A-Z_]+)", instructions)
        locked_price = float(price_match.group(1).replace(",", "")) if price_match else 980.0
        locked_action = action_match.group(1) if action_match else "COUNTER"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "reply": (
                                        f"We can proceed on {product.name} at ${locked_price:,.2f} "
                                        "backed by enterprise SLA coverage."
                                    ),
                                    "quoted_price": locked_price,
                                    "action": locked_action,
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 52, "completion_tokens": 40, "total_tokens": 92},
            },
        )

    valid_router = LLMProviderRouter.from_settings(
        Settings(
            LLM_OFFLINE_MODE=False,
            LLM_PROVIDER_ORDER="gemini,groq",
            ADAPTION_API_KEY="adaption-synthetic-only",
            GEMINI_API_KEY="",
            GROQ_API_KEY="groq-query-test",
            BUDGET_GROQ=5000,
        ),
        adaption_transport=httpx.MockTransport(adaption_unused),
        groq_transport=httpx.MockTransport(valid_groq_handler),
    )
    rag_pipeline = RAGPipeline(
        hybrid_retriever=HybridRetriever(
            dense_retriever=DenseRetriever(embedder=EmbeddingService()),
            sparse_retriever=SparseRetriever(),
        ),
        reranker=CrossEncoderReranker(),
        llm_router=valid_router,
    )
    engine = NegotiationEngine(
        seller_agent=SellerAgent(rag_pipeline=rag_pipeline),
        response_generator=ResponseGenerator(llm_router=valid_router),
    )

    started = engine.start_negotiation(
        db_session,
        product_id=product.id,
        strategy="hybrid",
    )
    turn = engine.process_turn(
        db_session,
        session_id=started.id,
        buyer_message="Can you meet me near $980.00?",
    )
    assert adaption_calls["count"] == 0
    assert turn.response_source == "llm"
    assert turn.fallback_used is False
    assert turn.decision_trace["llm_provider"] == "groq"
    assert turn.decision_trace["llm_model"] == "llama-3.3-70b-versatile"
    assert turn.decision_trace["llm_total_tokens"] == 92

    # Case B: Groq attempts unauthorized discount -> ResponseGenerator blocks & falls back cleanly.
    def illegal_price_groq(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "reply": "Special unauthorized deal at $100.00!",
                                    "quoted_price": 100.0,
                                    "action": "ACCEPT",
                                }
                            )
                        }
                    }
                ],
                "usage": {"total_tokens": 55},
            },
        )

    bad_router = LLMProviderRouter.from_settings(
        Settings(
            LLM_OFFLINE_MODE=False,
            GROQ_API_KEY="groq-test",
            BUDGET_GROQ=5000,
        ),
        groq_transport=httpx.MockTransport(illegal_price_groq),
    )
    rg = ResponseGenerator(llm_router=bad_router)
    decision = ValidatedDecision(
        action=NegotiationAction.COUNTER_HIGH,
        final_price=1050.0,
        session_status="ACTIVE",
        was_overridden=False,
        rationale="Maintain strong margin",
    )
    checked = rg.generate_with_metadata(
        product=product,
        decision=decision,
        buyer_message="Give me $100?",
        buyer_offer=100.0,
        rag_chunks=[],
        round_number=1,
        max_rounds=6,
    )
    assert checked.response_source == "deterministic_fallback"
    assert checked.fallback_used is True
    assert checked.validation_overridden is True
    assert checked.provider == "deterministic_fallback"
    assert "$1,050.00" in checked.text
    assert "$100.00" not in checked.text


def test_health_endpoint_reports_configured_providers_without_leaking_keys(
    db_session,
) -> None:
    """`/api/health` exposes query vs dataset providers cleanly without exposing secrets."""
    seed_database(db_session)

    test_settings = Settings(
        LLM_OFFLINE_MODE=False,
        LLM_PROVIDER_ORDER="gemini,groq",
        DATASET_LLM_PROVIDER_ORDER="adaption,gemini,groq",
        ADAPTION_API_KEY="adaption-super-secret-xyz",
        GROQ_API_KEY="groq-super-secret-abc",
        GEMINI_API_KEY="",
    )
    test_router = LLMProviderRouter.from_settings(test_settings)

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_llm_router] = lambda: test_router

    try:
        with TestClient(app) as client:
            resp = client.get("/api/health")
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["adaption_configured"] is True
        assert payload["groq_configured"] is True
        assert payload["gemini_configured"] is False
        assert payload["llm_offline_mode"] is False
        assert payload["active_llm_providers"] == ["groq"]
        assert payload["dataset_llm_providers"] == ["adaption", "groq"]
        raw = json.dumps(payload)
        assert "adaption-super-secret-xyz" not in raw
        assert "groq-super-secret-abc" not in raw
    finally:
        app.dependency_overrides.clear()
        get_llm_router.cache_clear()
        get_graph_client.cache_clear()
        get_rl_agent.cache_clear()
        get_settings.cache_clear()
