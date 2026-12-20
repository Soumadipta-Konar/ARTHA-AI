"""Independently runnable Stage 7 15-scenario & CI benchmark script."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import BACKEND_DIR as CFG_BACKEND_DIR
from app.reinforcement_learning.benchmark_suite import run_stage7_evaluation_suite


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ARTHA AI Stage 7 Engineering Benchmark.")
    parser.add_argument("--episodes-per-seed", type=int, default=20)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--policy", type=Path)
    args = parser.parse_args()
    if args.policy and not args.policy.is_file():
        parser.error("The requested policy file does not exist")

    with tempfile.TemporaryDirectory() as tmp:
        report = run_stage7_evaluation_suite(
            work_dir=Path(tmp),
            seeds=(101, 202, 303),
            episodes_per_seed=args.episodes_per_seed,
            policy_path=args.policy,
        )

    canon = report["canonical_scenarios"]
    print(
        f"Canonical Scenarios: {canon['passed']}/{canon['total']} passed | "
        f"Policy Violations: {canon['policy_violations']} | Secret Leaks: {canon['secret_leaks']}"
    )
    print("-" * 96)
    print(f"{'Strategy':<14} | {'Agreement (95% CI)':>24} | {'Avg profit (sim units) 95% CI':>28} | {'Violations':>10}")
    print("-" * 96)
    for row in report["strategy_comparison_ci95"]["strategies"]:
        sr = row["transaction_success_rate"]
        pr = row["avg_seller_profit"]
        print(
            f"{row['strategy']:<14} | "
            f"{sr['mean']*100:>6.2f}% ± {sr['ci95_half_width']*100:>5.2f}%          | "
            f"{pr['mean']:>8.2f} ± {pr['ci95_half_width']:>6.2f}         | "
            f"{row['policy_violations']:>10}"
        )

    if args.save:
        out_path = CFG_BACKEND_DIR / "data" / "models" / "stage7_benchmark_report.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print(f"\nSaved Stage 7 benchmark report to {out_path}")

    if canon["passed"] != canon["total"] or canon["secret_leaks"] or canon["policy_violations"] or any(
        row["policy_violations"] for row in report["strategy_comparison_ci95"]["strategies"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
