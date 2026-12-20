"""Cost-aware multi-provider LLM router:
- Runtime query/negotiation answering: Gemini -> Groq -> Deterministic Fallback
- Synthetic dataset generation: Adaption Labs -> Gemini -> Groq -> Deterministic Fallback
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.llm.adaption import AdaptionLabsProvider
from app.llm.base import (
    AgentTier,
    BudgetExceededError,
    LLMCallMetadata,
    LLMProvider,
    ProviderError,
)
from app.llm.gemini import GeminiProvider
from app.llm.groq import GroqProvider
from app.llm.guard import CreditGuard

logger = get_logger(__name__)

# Per-agent cost-aware model tiers: low-cost for routing/classification, stronger for composition.
AGENT_DEFAULT_TIERS: Dict[str, AgentTier] = {
    "intent_classifier": "fast",
    "evidence_synthesizer": "fast",
    "rag_synthesis": "reasoning",
    "response_composer": "reasoning",
    "dataset_generation": "reasoning",
}


@dataclass(frozen=True)
class RouterCallResult:
    """Outcome from routing across configured providers with explicit fallback state."""

    text: str
    metadata: LLMCallMetadata
    errors: List[str]


class LLMProviderRouter:
    """Routes query calls via Gemini/Groq and reserves Adaption Labs for synthetic data generation."""

    def __init__(
        self,
        *,
        providers: List[LLMProvider],
        guard: CreditGuard,
        query_order: Sequence[str] = ("gemini", "groq"),
        dataset_order: Sequence[str] = ("adaption", "gemini", "groq"),
    ) -> None:
        self.providers = providers
        self.guard = guard
        self._by_name: Dict[str, LLMProvider] = {p.provider_name: p for p in providers}
        self.query_providers = self._resolve_ordered(
            [name for name in query_order if name != "adaption"], include_adaption=False
        )
        self.dataset_providers = self._resolve_ordered(dataset_order, include_adaption=True)

    def _resolve_ordered(
        self, order: Sequence[str], *, include_adaption: bool
    ) -> List[LLMProvider]:
        ordered: List[LLMProvider] = []
        for raw_name in order:
            name = raw_name.strip().lower()
            if not include_adaption and name == "adaption":
                continue
            prov = self._by_name.get(name)
            if prov is not None and prov not in ordered:
                ordered.append(prov)
        for prov in self.providers:
            if not include_adaption and prov.provider_name == "adaption":
                continue
            if prov not in ordered:
                ordered.append(prov)
        return ordered

    @classmethod
    def from_settings(
        cls,
        settings: Optional[Settings] = None,
        *,
        guard: Optional[CreditGuard] = None,
        adaption_transport: Optional[httpx.BaseTransport] = None,
        groq_transport: Optional[httpx.BaseTransport] = None,
    ) -> "LLMProviderRouter":
        cfg = settings or get_settings()
        credit_guard = guard or CreditGuard(
            offline_mode=cfg.LLM_OFFLINE_MODE,
            budgets={
                "adaption": cfg.BUDGET_ADAPTION,
                "gemini": cfg.BUDGET_GEMINI,
                "groq": cfg.BUDGET_GROQ,
            },
        )

        registry: Dict[str, LLMProvider] = {
            "adaption": AdaptionLabsProvider(
                api_key=cfg.ADAPTION_API_KEY,
                base_url=cfg.ADAPTION_BASE_URL,
                primary_model=cfg.ADAPTION_MODEL,
                fast_model=cfg.ADAPTION_FAST_MODEL,
                guard=credit_guard,
                timeout_seconds=cfg.LLM_TIMEOUT_SECONDS,
                max_retries=cfg.LLM_MAX_RETRIES,
                transport=adaption_transport,
            ),
            "gemini": GeminiProvider(
                api_key=cfg.GEMINI_API_KEY,
                primary_model=cfg.GEMINI_MODEL,
                fast_model=cfg.GEMINI_FAST_MODEL,
                guard=credit_guard,
                timeout_seconds=cfg.LLM_TIMEOUT_SECONDS,
                max_retries=cfg.LLM_MAX_RETRIES,
            ),
            "groq": GroqProvider(
                api_key=cfg.GROQ_API_KEY,
                base_url=cfg.GROQ_BASE_URL,
                primary_model=cfg.GROQ_MODEL,
                fast_model=cfg.GROQ_FAST_MODEL,
                guard=credit_guard,
                timeout_seconds=cfg.LLM_TIMEOUT_SECONDS,
                max_retries=cfg.LLM_MAX_RETRIES,
                transport=groq_transport,
            ),
        }

        all_providers = [registry["gemini"], registry["groq"], registry["adaption"]]
        return cls(
            providers=all_providers,
            guard=credit_guard,
            query_order=cfg.llm_provider_order_list,
            dataset_order=cfg.dataset_llm_provider_order_list,
        )

    def configured_providers(self) -> List[str]:
        """Configured providers eligible for runtime query & negotiation answering."""
        return [p.provider_name for p in self.query_providers if p.is_configured()]

    def configured_dataset_providers(self) -> List[str]:
        """Configured providers eligible for synthetic dataset generation."""
        return [p.provider_name for p in self.dataset_providers if p.is_configured()]

    def generate(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
        purpose: str,
        agent_role: str = "response_composer",
        tier: Optional[AgentTier] = None,
        temperature: float = 0.35,
        max_tokens: int = 600,
        json_mode: bool = True,
    ) -> RouterCallResult:
        """Route across configured providers; Adaption Labs only serves dataset_generation."""
        chosen_tier = tier or AGENT_DEFAULT_TIERS.get(agent_role, "reasoning")
        errors: List[str] = []

        if self.guard.offline_mode:
            return RouterCallResult(
                text="",
                metadata=LLMCallMetadata(
                    provider="deterministic_fallback",
                    model="deterministic-template-v1",
                    latency_ms=0.0,
                    fallback_used=True,
                    tier=chosen_tier,
                ),
                errors=["offline_mode_enabled"],
            )

        pool = (
            self.dataset_providers
            if agent_role == "dataset_generation"
            else self.query_providers
        )
        configured = [p for p in pool if p.is_configured()]
        if not configured:
            return RouterCallResult(
                text="",
                metadata=LLMCallMetadata(
                    provider="deterministic_fallback",
                    model="deterministic-template-v1",
                    latency_ms=0.0,
                    fallback_used=True,
                    tier=chosen_tier,
                ),
                errors=["no_llm_provider_configured"],
            )

        for idx, provider in enumerate(configured):
            try:
                text, meta = provider.generate(
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    purpose=purpose,
                    tier=chosen_tier,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                )
                return RouterCallResult(
                    text=text,
                    metadata=LLMCallMetadata(
                        provider=meta.provider,
                        model=meta.model,
                        latency_ms=meta.latency_ms,
                        prompt_tokens=meta.prompt_tokens,
                        completion_tokens=meta.completion_tokens,
                        total_tokens=meta.total_tokens,
                        fallback_used=idx > 0,
                        tier=meta.tier,
                    ),
                    errors=errors,
                )
            except (BudgetExceededError, ProviderError) as exc:
                msg = f"{provider.provider_name}: {exc}"
                errors.append(msg)
                logger.warning("LLM provider %s failed/skipped (%s).", provider.provider_name, exc)

        return RouterCallResult(
            text="",
            metadata=LLMCallMetadata(
                provider="deterministic_fallback",
                model="deterministic-template-v1",
                latency_ms=0.0,
                fallback_used=True,
                tier=chosen_tier,
            ),
            errors=errors,
        )
