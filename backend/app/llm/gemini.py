"""Google Gemini LLM adapter with CreditGuard, timeout, and retry controls."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import time
from typing import Optional

from app.llm.base import AgentTier, LLMCallMetadata, ProviderError, ProviderName
from app.llm.guard import CreditGuard


class GeminiProvider:
    """Fallback adapter using the official google-genai SDK."""

    provider_name: ProviderName = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        primary_model: str = "gemini-2.5-flash",
        fast_model: str = "gemini-2.5-flash",
        guard: CreditGuard,
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
    ) -> None:
        self._api_key = api_key
        self.primary_model = primary_model
        self.fast_model = fast_model or primary_model
        self.guard = guard
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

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
            raise ProviderError("GEMINI_API_KEY is not configured.")

        model = self.model_for_tier(tier)
        est_tokens = max(150, (len(system_instruction) + len(user_prompt)) // 4 + max_tokens)
        self.guard.check_or_raise(self.provider_name, est_tokens, purpose)

        from google import genai
        from google.genai import types

        def _invoke() -> tuple[str, Optional[int], Optional[int], Optional[int]]:
            client = genai.Client(api_key=self._api_key)
            cfg_kwargs: dict = {
                "system_instruction": system_instruction,
                "temperature": temperature,
                "max_output_tokens": max_tokens,
            }
            if json_mode:
                cfg_kwargs["response_mime_type"] = "application/json"
            response = client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            text = (response.text or "").strip()
            usage = getattr(response, "usage_metadata", None)
            p_tok = getattr(usage, "prompt_token_count", None) if usage else None
            c_tok = getattr(usage, "candidates_token_count", None) if usage else None
            t_tok = getattr(usage, "total_token_count", None) if usage else None
            return text, p_tok, c_tok, t_tok

        last_err: Optional[Exception] = None
        for _attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    text, p_tok, c_tok, t_tok = pool.submit(_invoke).result(
                        timeout=self.timeout_seconds
                    )
                latency_ms = (time.perf_counter() - t0) * 1000.0
                if not text:
                    raise ProviderError("Gemini returned an empty response.")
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
                    prompt_tokens=p_tok,
                    completion_tokens=c_tok,
                    total_tokens=t_tok,
                    fallback_used=False,
                    tier=tier,
                )
            except (FuturesTimeoutError, Exception) as exc:  # noqa: BLE001
                last_err = exc

        raise ProviderError(f"Gemini call failed after retries: {type(last_err).__name__}")
