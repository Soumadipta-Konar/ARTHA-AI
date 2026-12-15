"""Shared LLM provider protocols, error types, and call metadata."""

from dataclasses import dataclass
from typing import Literal, Optional, Protocol

ProviderName = Literal["adaption", "gemini", "groq", "deterministic_fallback"]
AgentTier = Literal["fast", "reasoning"]


class ProviderError(RuntimeError):
    """Raised when an upstream LLM provider fails without exposing secrets."""


class BudgetExceededError(ProviderError):
    """Raised when offline mode or per-provider credit/token budget blocks a call."""


@dataclass(frozen=True)
class LLMCallMetadata:
    """Observed provider, model, latency, and token accounting for one LLM call."""

    provider: ProviderName
    model: str
    latency_ms: float
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    fallback_used: bool = False
    tier: AgentTier = "reasoning"


class LLMProvider(Protocol):
    """Consistent interface implemented by Adaption Labs, Gemini, and Groq adapters."""

    provider_name: ProviderName

    def is_configured(self) -> bool: ...

    def model_for_tier(self, tier: AgentTier) -> str: ...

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
    ) -> tuple[str, LLMCallMetadata]: ...
