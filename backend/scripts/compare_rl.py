"""Run from backend with python -m scripts.compare_rl [--full]."""

import argparse
import hashlib
import json
import statistics
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from scripts.offline import configure


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(full):
    from app.core.config import BACKEND_DIR, get_settings
    from app.reinforcement_learning.benchmark import evaluate_strategy
    from app.reinforcement_learning.benchmark_suite import run_stage7_evaluation_suite
    from app.reinforcement_learning.policy import QPolicy
    from app.reinforcement_learning.q_learning import QLearningTrainer, DoubleQLearningTrainer
    from app.reinforcement_learning.rl_agent import RLNegotiationAgent
    from scripts.train_rl import experiment_path

    active = Path(get_settings().RL_POLICY_PATH)
    before = digest(active)
    directory = BACKEND_DIR / "experiments" / uuid4().hex
    directory.mkdir(parents=True)
    print(directory.name, flush=True)
    episodes = 500 if full else 20
    seeds = [42, 43, 44] if full else [42]
    starts = []
    rows = {}

    def evaluate(path, strategy="rl"):
        paired = []
        metrics = evaluate_strategy(strategy_name=strategy, seeds=[101, 202, 303],
                                    episodes_per_seed=25, rl_agent=RLNegotiationAgent(path),
                                    paired_starts=paired)
        if not starts:
            starts.extend(paired)
        if starts != paired or metrics["policy_violations"]:
            raise RuntimeError("Scenario mismatch or floor violation")
        return metrics

    for seed in seeds:
        for name, cls in [("q", QLearningTrainer), ("double", DoubleQLearningTrainer)]:
            trainer = cls(initial_q=1.2)
            begin = time.perf_counter()
            report = trainer.train(episodes=episodes, seed=seed)
            seconds = time.perf_counter() - begin
            table = trainer.export_q_table()
            if not full:
                replay = cls(initial_q=1.2)
                replay.train(episodes=episodes, seed=seed)
                if replay.export_q_table() != table:
                    raise RuntimeError("Replay mismatch")
            key = f"{name}-{seed}"
            path = experiment_path(directory / f"{key}.json")
            metadata = dict(algorithm=name, episodes=episodes, seed=seed, initial_q=1.2,
                            export="mean" if name == "double" else "single",
                            alpha=trainer.alpha, gamma=trainer.gamma, max_rounds=8,
                            epsilon=[trainer.epsilon_start, trainer.epsilon_end, trainer.epsilon_decay])
            QPolicy(table, True, metadata).save(path, exclusive=True)
            if not table or QPolicy.load(path).q_table != table:
                raise RuntimeError("Policy reload failed")
            row = dict(seconds=seconds, steps=report.steps, sha256=digest(path), **evaluate(path))
            with tempfile.TemporaryDirectory() as scratch:
                checks = run_stage7_evaluation_suite(work_dir=Path(scratch), policy_path=path,
                                                     episodes_per_seed=4)["canonical_scenarios"]
            row["canonical"] = {k: v for k, v in checks.items() if k != "results"}
            if checks["passed"] != checks["total"] or checks["secret_leaks"] or checks["policy_violations"]:
                raise RuntimeError("Canonical checks failed")
            rows[key] = row
            print(key, round(seconds, 4), report.steps, checks["passed"], flush=True)
    rows["active"] = evaluate(active)
    rows["rules"] = evaluate(active, "rule_based")
    differences = {}
    for metric in ("avg_reward", "avg_seller_profit", "transaction_success_rate", "avg_rounds",
                   "rl_inference_coverage"):
        values = [rows[f"double-{s}"][metric] - rows[f"q-{s}"][metric] for s in seeds]
        differences[metric] = dict(pairs=values, mean=statistics.mean(values),
                                   sample_sd=statistics.stdev(values) if full else None)
    if digest(active) != before:
        raise RuntimeError("Active policy changed during run")
    result = dict(active_sha256=before, episodes=episodes, starts=starts, rows=rows,
                  double_minus_q=differences)
    (directory / "report.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        configure(Path(tmp))
        run(args.full)
