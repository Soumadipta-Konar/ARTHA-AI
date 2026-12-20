"""Adaption Labs Responses API adapter with retry, timeout, and CreditGuard."""

import random
import time
from typing import Any, Dict, Optional

import httpx

from app.llm.base import AgentTier, LLMCallMetadata, ProviderError, ProviderName
from app.llm.guard import CreditGuard

RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})


def _extract_responses_text(data: Dict[str, Any]) -> str:
    """Extract text from Adaption Labs Responses API JSON payload."""
    if isinstance(data.get("output_text"), str) and data["output_text"].strip():
        return data["output_text"].strip()

    chunks: list[str] = []
    for item in data.get("output") or []:
        if not isinstance(item, dict):
            continue
        for block in item.get("content") or []:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                chunks.append(block["text"])
    if chunks:
        return "\n".join(chunks).strip()

    # Fallback if an OpenAI-compatible proxy returns choices[]
    choices = data.get("choices") or []
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        if isinstance(msg.get("content"), str):
            return msg["content"].strip()
    return ""


class AdaptionLabsProvider:
    """Primary Adaption Labs LLM adapter targeting https://api.prod.adaptionlabs.ai/api/v1."""

    provider_name: ProviderName = "adaption"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.prod.adaptionlabs.ai/api/v1",
        primary_model: str = "qwen3.8-27b",
        fast_model: str = "glm-5.3-flash",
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
            raise ProviderError("ADAPTION_API_KEY is not configured.")

        model = self.model_for_tier(tier)
        est_tokens = max(150, (len(system_instruction) + len(user_prompt)) // 4 + max_tokens)
        self.guard.check_or_raise(self.provider_name, est_tokens, purpose)

        url = f"{self.base_url}/responses"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        instructions = system_instruction
        if json_mode and "json" not in instructions.lower():
            instructions += "\nRespond with a valid JSON object only."

        payload: Dict[str, Any] = {
            "model": model,
            "instructions": instructions,
            "input": user_prompt,
            "temperature": temperature,
            "max_output_tokens": max_tokens,
        }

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
                    raise ProviderError(
                        f"Adaption Labs API returned HTTP {resp.status_code}."
                    )

                data = resp.json()
                text = _extract_responses_text(data)
                if not text:
                    raise ProviderError("Adaption Labs returned an empty response.")

                usage = data.get("usage") or {}
                in_toks = usage.get("input_tokens") or usage.get("prompt_tokens")
                out_toks = usage.get("output_tokens") or usage.get("completion_tokens")
                total_toks = usage.get("total_tokens")
                self.guard.record(
                    provider=self.provider_name,
                    model=model,
                    purpose=purpose,
                    estimated_units=est_tokens,
                    actual_units=int(total_toks) if isinstance(total_toks, int) else None,
                    latency_ms=latency_ms,
                )
                return text, LLMCallMetadata(
                    provider=self.provider_name,
                    model=model,
                    latency_ms=round(latency_ms, 2),
                    prompt_tokens=int(in_toks) if isinstance(in_toks, int) else None,
                    completion_tokens=int(out_toks) if isinstance(out_toks, int) else None,
                    total_tokens=int(total_toks) if isinstance(total_toks, int) else None,
                    fallback_used=False,
                    tier=tier,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(min(1.5, 0.2 * (2**attempt) + random.uniform(0.01, 0.08)))
                    continue
                raise ProviderError(
                    f"Adaption Labs transport/timeout error: {type(exc).__name__}"
                ) from exc
            except (ValueError, KeyError, TypeError) as exc:
                raise ProviderError(
                    f"Malformed Adaption Labs response: {type(exc).__name__}"
                ) from exc

        raise ProviderError(f"Adaption Labs failed: {last_err}")
