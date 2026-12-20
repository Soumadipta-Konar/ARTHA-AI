"""Synthetic negotiation scenario & training-example generator routed via Adaption Labs."""

from dataclasses import dataclass
import json
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ValidationError

from app.core.currency import format_inr
from app.llm.base import LLMCallMetadata
from app.llm.router import LLMProviderRouter


class SyntheticNegotiationScenario(BaseModel):
    """Schema-validated synthetic buyer negotiation scenario for eval/RL training."""

    scenario_id: str = Field(..., min_length=1, max_length=64)
    buyer_persona: str = Field(..., min_length=1, max_length=120)
    opening_message: str = Field(..., min_length=5, max_length=600)
    target_price_ratio: float = Field(..., ge=0.5, le=1.2)
    urgency_level: str = Field(..., pattern="^(low|medium|high)$")
    tactic: str = Field(..., min_length=1, max_length=80)


@dataclass(frozen=True)
class SyntheticBatchResult:
    """Generated synthetic scenarios along with explicit provider & fallback metadata."""

    scenarios: List[SyntheticNegotiationScenario]
    provider: str
    model: str
    fallback_used: bool
    latency_ms: float = 0.0
    total_tokens: Optional[int] = None
    fallback_reason: Optional[str] = None


class SyntheticDatasetGenerator:
    """Generates synthetic negotiation scenarios with Adaption Labs as primary provider."""

    def __init__(self, router: Optional[LLMProviderRouter] = None) -> None:
        self._router = router

    def generate_scenarios(
        self,
        *,
        product_name: str,
        category: str,
        list_price: float,
        count: int = 3,
    ) -> SyntheticBatchResult:
        """Generate structured buyer scenarios via Adaption Labs (or deterministic fallback)."""
        clamped_count = max(1, min(20, count))
        router = self._router or LLMProviderRouter.from_settings()

        system_instruction = (
            "You generate realistic B2B/hardware synthetic negotiation test scenarios.\n"
            "Return ONLY a JSON object with a 'scenarios' array containing exactly "
            f"{clamped_count} items. Each item must have keys: "
            "'scenario_id', 'buyer_persona', 'opening_message', 'target_price_ratio' "
            "(number between 0.55 and 1.05), 'urgency_level' ('low'|'medium'|'high'), and 'tactic'."
        )
        user_prompt = (
            f"Product: {product_name}\n"
            f"Category: {category}\n"
            f"List Asking Price: {format_inr(list_price)}\n"
            f"Generate {clamped_count} diverse buyer opening scenarios."
        )

        result = router.generate(
            system_instruction=system_instruction,
            user_prompt=user_prompt,
            purpose="synthetic_dataset_generation",
            agent_role="dataset_generation",
            tier="reasoning",
            temperature=0.45,
            max_tokens=900,
            json_mode=True,
        )

        if result.text:
            parsed = self._parse_scenarios(result.text)
            if parsed:
                return SyntheticBatchResult(
                    scenarios=parsed[:clamped_count],
                    provider=result.metadata.provider,
                    model=result.metadata.model,
                    fallback_used=result.metadata.fallback_used,
                    latency_ms=result.metadata.latency_ms,
                    total_tokens=result.metadata.total_tokens,
                    fallback_reason="; ".join(result.errors) if result.errors else None,
                )

        reason = "; ".join(result.errors) if result.errors else "deterministic_synthetic_fallback"
        return SyntheticBatchResult(
            scenarios=self._deterministic_scenarios(product_name, list_price, clamped_count),
            provider="deterministic_fallback",
            model="deterministic-synthetic-v1",
            fallback_used=True,
            latency_ms=result.metadata.latency_ms,
            total_tokens=result.metadata.total_tokens,
            fallback_reason=reason,
        )

    @staticmethod
    def _parse_scenarios(raw_text: str) -> List[SyntheticNegotiationScenario]:
        try:
            payload = json.loads(raw_text.strip())
        except json.JSONDecodeError:
            return []
        items = payload.get("scenarios") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            return []
        validated: List[SyntheticNegotiationScenario] = []
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            item_copy: Dict[str, Any] = dict(item)
            item_copy.setdefault("scenario_id", f"syn-{idx + 1}")
            try:
                validated.append(SyntheticNegotiationScenario.model_validate(item_copy))
            except ValidationError:
                continue
        return validated

    @staticmethod
    def _deterministic_scenarios(
        product_name: str, list_price: float, count: int
    ) -> List[SyntheticNegotiationScenario]:
        templates = [
            SyntheticNegotiationScenario(
                scenario_id="syn-budget-anchor-1",
                buyer_persona="Procurement Lead (Strict Budget Cap)",
                opening_message=(
                    f"We are evaluating {product_name}, but our finance cap is "
                    f"{format_inr(list_price * 0.84)}. Can you match that?"
                ),
                target_price_ratio=0.84,
                urgency_level="medium",
                tactic="hard_budget_cap",
            ),
            SyntheticNegotiationScenario(
                scenario_id="syn-urgent-sla-2",
                buyer_persona="Infra Engineer (Urgent Deployment)",
                opening_message=(
                    f"Need immediate dispatch on {product_name} this week. "
                    f"Would {format_inr(list_price * 0.94)} close today?"
                ),
                target_price_ratio=0.94,
                urgency_level="high",
                tactic="fast_close_concession",
            ),
            SyntheticNegotiationScenario(
                scenario_id="syn-competitor-probe-3",
                buyer_persona="Comparison Shopper",
                opening_message=(
                    f"A competing vendor quoted {format_inr(list_price * 0.88)} on an alternative to "
                    f"{product_name}; what differentiates your SLA?"
                ),
                target_price_ratio=0.88,
                urgency_level="low",
                tactic="competitor_anchor",
            ),
        ]
        return (templates * ((count // len(templates)) + 1))[:count]
