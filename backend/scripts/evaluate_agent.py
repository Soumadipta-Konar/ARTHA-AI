"""Multi-seed, multi-persona negotiation benchmark comparing seller strategies & RL coverage."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import BACKEND_DIR as CFG_BACKEND_DIR
from app.reinforcement_learning.benchmark import (
    evaluate_strategy,
    run_comparative_evaluation,
    select_action_index_for_strategy as _select_action_index_for_strategy,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate all ARTHA AI seller strategies.")
    parser.add_argument("--episodes-per-seed", type=int, default=80)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()

    all_strategies = ("fixed_price", "rule_based", "game_theory", "rl", "hybrid", "agentic")
    report = run_comparative_evaluation(
        episodes_per_seed=args.episodes_per_seed,
        strategies=all_strategies,
    )
    print(f"Seeds: {report['seeds']} | Episodes/seed: {report['episodes_per_seed']} | RL Trained: {report['rl_policy_trained']}")
    print("-" * 96)
    print(f"{'Strategy':<15} | {'Success Rate':>12} | {'Avg Profit ($)':>14} | {'Avg Price ($)':>13} | {'Avg Rounds':>10} | {'RL Cov':>8}")
    print("-" * 96)
    for row in report["strategies"]:
        cov_str = f"{row['rl_inference_coverage'] * 100:>6.1f}%" if row["rl_inference_coverage"] is not None else "     n/a"
        print(
            f"{row['strategy']:<15} | "
            f"{row['transaction_success_rate'] * 100:>11.2f}% | "
            f"{row['avg_seller_profit']:>14.2f} | "
            f"{row['avg_selling_price']:>13.2f} | "
            f"{row['avg_rounds']:>10.2f} | "
            f"{cov_str:>8}"
        )

    if args.save:
        out_path = CFG_BACKEND_DIR / "data" / "models" / "evaluation_report.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print(f"\nSaved evaluation report to {out_path}")


if __name__ == "__main__":
    main()
