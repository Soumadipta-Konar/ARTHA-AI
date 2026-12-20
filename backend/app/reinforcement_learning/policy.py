"""RL policy persistence, loading, and greedy inference lookup."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class QPolicy:
    """Serialized Q-learning policy with explicit training provenance."""

    q_table: Dict[str, List[float]] = field(default_factory=dict)
    is_trained: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    def save(self, path: Path, *, exclusive: bool = False) -> None:
        """Persist policy data, optionally requiring a fresh path."""
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "is_trained": self.is_trained,
            "metadata": self.metadata,
            "q_table": self.q_table,
        }
        serialized = json.dumps(payload, indent=2, allow_nan=False)
        with path.open("x" if exclusive else "w", encoding="utf-8") as handle:
            handle.write(serialized)

    @classmethod
    def load(cls, path: Path) -> "QPolicy":
        """Load persisted QPolicy from JSON; returns untrained empty policy if absent."""
        if not path.exists():
            return cls(q_table={}, is_trained=False, metadata={"status": "untrained_no_artifact"})

        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)

        q_table = {
            str(k): [float(x) for x in v]
            for k, v in payload.get("q_table", {}).items()
        }
        return cls(
            q_table=q_table,
            is_trained=bool(payload.get("is_trained", False) and len(q_table) > 0),
            metadata=dict(payload.get("metadata", {})),
        )

    def select_greedy_action(
        self,
        *,
        state_key: str,
        valid_actions: List[int],
    ) -> Tuple[Optional[int], Optional[List[float]], bool]:
        """Select highest-Q valid action if trained & state seen; else indicate unseen."""
        if not self.is_trained or state_key not in self.q_table or not valid_actions:
            return None, None, False

        q_vals = self.q_table[state_key]
        best_action = max(valid_actions, key=lambda idx: q_vals[idx])
        return best_action, q_vals, True
