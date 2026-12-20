"""Groq OpenAI-compatible fallback adapter with CreditGuard, timeout, and retries."""

import random
import time
from typing import Any, Dict, Optional

import httpx

from app.llm.base import AgentTier, LLMCallMetadata, ProviderError, ProviderName
from app.llm.guard import CreditGuard

RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})


class GroqProvider:
    """OpenAI-compatible Groq fallback adapter."""

    provider_name: ProviderName = "groq"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.groq.com/openai/v1",
        primary_model: str = "llama-3.3-70b-versatile",
        fast_model: str = "llama-3.1-8b-instant",
        guard: CreditGuard,
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.primary_model = primary_model
        self.fast_model = fast_model or primary_model
        self.guard = guard
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._transport = transport

    def is_configured(self) -> bool:
        return bool(self._api_key)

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
        if not self.is_configured():
            raise ProviderError("GROQ_API_KEY is not configured.")

        model = self.model_for_tier(tier)
        est_tokens = max(150, (len(system_instruction) + len(user_prompt)) // 4 + max_tokens)
        self.guard.check_or_raise(self.provider_name, est_tokens, purpose)

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        safe_temp = max(1e-6, temperature) if temperature <= 0 else temperature
        payload: Dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": safe_temp,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds, transport=self._transport
                ) as client:
                    resp = client.post(url, headers=headers, json=payload)
                latency_ms = (time.perf_counter() - t0) * 1000.0
                if resp.status_code in RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    time.sleep(min(1.5, 0.2 * (2**attempt) + random.uniform(0.01, 0.08)))
                    continue
                if resp.status_code >= 400:
                    raise ProviderError(f"Groq API returned HTTP {resp.status_code}.")

                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    raise ProviderError("Groq returned no choices.")
                text = str(choices[0]["message"]["content"]).strip()
                if not text:
                    raise ProviderError("Groq returned empty content.")

                usage = data.get("usage") or {}
                p_tok = usage.get("prompt_tokens")
                c_tok = usage.get("completion_tokens")
                t_tok = usage.get("total_tokens")
                self.guard.record(
                    provider=self.provider_name,
                    model=model,
                    purpose=purpose,
                    estimated_units=est_tokens,
                    actual_units=int(t_tok) if isinstance(t_tok, int) else None,
                    latency_ms=latency_ms,
                )
                return text, LLMCallMetadata(
                    provider=self.provider_name,
                    model=model,
                    latency_ms=round(latency_ms, 2),
                    prompt_tokens=int(p_tok) if isinstance(p_tok, int) else None,
                    completion_tokens=int(c_tok) if isinstance(c_tok, int) else None,
                    total_tokens=int(t_tok) if isinstance(t_tok, int) else None,
                    fallback_used=False,
                    tier=tier,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(min(1.5, 0.2 * (2**attempt) + random.uniform(0.01, 0.08)))
                    continue
                raise ProviderError(
                    f"Groq transport/timeout error: {type(exc).__name__}"
                ) from exc
            except (KeyError, ValueError, TypeError) as exc:
                raise ProviderError(f"Malformed Groq response: {type(exc).__name__}") from exc

        raise ProviderError(f"Groq failed: {last_err}")
