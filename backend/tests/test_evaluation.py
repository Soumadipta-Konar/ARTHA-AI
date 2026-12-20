"""Tests for multi-strategy, multi-seed negotiation evaluation benchmark."""

from pathlib import Path

from scripts.evaluate_agent import run_comparative_evaluation


def test_comparative_evaluation_runs_all_four_strategies() -> None:
    """Verify Fixed-price, Rule-based, Game-theory, and RL sellers evaluate across seeds."""
    policy_path = Path(__file__).resolve().parents[1] / "data" / "models" / "q_policy.json"
    report = run_comparative_evaluation(
        seeds=(11, 22),
        episodes_per_seed=20,
        policy_path=policy_path,
    )

    assert report["rl_policy_trained"] is True
    strategies = {row["strategy"]: row for row in report["strategies"]}
    assert set(strategies.keys()) == {"fixed_price", "rule_based", "game_theory", "rl"}

    for name, metrics in strategies.items():
        assert metrics["total_episodes"] == 40
        assert 0.0 <= metrics["transaction_success_rate"] <= 1.0
        assert metrics["avg_rounds"] >= 1.0
        assert len(metrics["per_persona"]) == 4

    # Adaptive strategies must outperform non-negotiating fixed_price on success rate
    assert strategies["rl"]["transaction_success_rate"] > strategies["fixed_price"]["transaction_success_rate"]
    assert strategies["game_theory"]["transaction_success_rate"] > strategies["fixed_price"]["transaction_success_rate"]
