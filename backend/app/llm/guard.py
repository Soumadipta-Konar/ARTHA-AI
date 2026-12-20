"""Thread-safe per-provider credit/token budget guard and usage ledger."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Dict, List, Optional

from app.llm.base import BudgetExceededError, ProviderName


@dataclass(frozen=True)
class UsageEntry:
    """Single audited LLM usage event."""

    timestamp: str
    provider: ProviderName
    model: str
    purpose: str
    estimated_units: int
    actual_units: Optional[int]
    latency_ms: float


@dataclass
class CreditGuard:
    """Enforces offline mode and per-provider token/credit budgets."""

    offline_mode: bool = False
    budgets: Dict[str, int] = field(default_factory=dict)
    spent: Dict[str, int] = field(default_factory=dict)
    entries: List[UsageEntry] = field(default_factory=list)
    _lock: Lock = field(default_factory=Lock, repr=False)

    def remaining(self, provider: ProviderName) -> int:
        if provider == "deterministic_fallback":
            return 10_000_000_000
        with self._lock:
            return max(0, self.budgets.get(provider, 0) - self.spent.get(provider, 0))

    def check_or_raise(self, provider: ProviderName, estimated_units: int, purpose: str) -> None:
        if provider == "deterministic_fallback":
            return
        if self.offline_mode:
            raise BudgetExceededError(
                f"LLM_OFFLINE_MODE=true blocks remote provider '{provider}' for '{purpose}'."
            )
        with self._lock:
            budget = self.budgets.get(provider, 0)
            used = self.spent.get(provider, 0)
            if budget <= 0:
                raise BudgetExceededError(
                    f"Provider '{provider}' budget is 0; remote call blocked for '{purpose}'."
                )
            if used + estimated_units > budget:
                raise BudgetExceededError(
                    f"Provider '{provider}' budget exceeded ({used} + {estimated_units} > {budget})."
                )

    def record(
        self,
        *,
        provider: ProviderName,
        model: str,
        purpose: str,
        estimated_units: int,
        actual_units: Optional[int],
        latency_ms: float,
    ) -> UsageEntry:
        units = actual_units if actual_units is not None else estimated_units
        entry = UsageEntry(
            timestamp=datetime.now(timezone.utc).isoformat(),
            provider=provider,
            model=model,
            purpose=purpose,
            estimated_units=estimated_units,
            actual_units=actual_units,
            latency_ms=round(latency_ms, 2),
        )
        with self._lock:
            if provider != "deterministic_fallback":
                self.spent[provider] = self.spent.get(provider, 0) + max(0, units)
            self.entries.append(entry)
        return entry

    def summary(self) -> Dict[str, object]:
        with self._lock:
            return {
                "offline_mode": self.offline_mode,
                "budgets": dict(self.budgets),
                "spent": dict(self.spent),
                "calls_count": len(self.entries),
            }
