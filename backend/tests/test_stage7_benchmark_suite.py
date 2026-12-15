"""Stage 7 test covering all 15 canonical scenarios, policy safety, and 95% CI evaluation."""

from pathlib import Path

from app.reinforcement_learning.benchmark_suite import run_stage7_evaluation_suite


def test_stage7_fifteen_scenarios_and_confidence_intervals(tmp_path: Path) -> None:
    """Verify all 15 Stage 7 scenarios pass with 0 policy violations and 0 secret leaks."""
    report = run_stage7_evaluation_suite(
        work_dir=tmp_path,
        seeds=(101, 202),
        episodes_per_seed=8,
    )

    canon = report["canonical_scenarios"]
    assert canon["total"] == 15
    assert canon["passed"] == 15, [r for r in canon["results"] if not r["passed"]]
    assert canon["policy_violations"] == 0
    assert canon["secret_leaks"] == 0

    strategies = report["strategy_comparison_ci95"]["strategies"]
    assert len(strategies) == 6
    for row in strategies:
        assert row["policy_violations"] == 0
        assert "ci95_low" in row["avg_seller_profit"]
        assert "ci95_high" in row["avg_seller_profit"]
