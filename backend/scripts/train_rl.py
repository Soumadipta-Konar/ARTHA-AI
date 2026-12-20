"""Offline RL training and held-out evaluation script for BLACK MARKET AI."""

import argparse
from uuid import uuid4
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database.db import SessionLocal, init_db
from app.database.models import RLTrainingMetadata
from app.reinforcement_learning.environment import BUYER_PERSONAS, NegotiationEnv
from app.reinforcement_learning.policy import QPolicy
from app.reinforcement_learning.q_learning import QLearningTrainer, DoubleQLearningTrainer


def experiment_path(path: Optional[Path]) -> Path:
    target = (path or BACKEND_DIR / "experiments" / uuid4().hex / "policy.json").resolve()
    active = Path(get_settings().RL_POLICY_PATH).resolve()
    if target in (active, (BACKEND_DIR / "data/models/q_policy.json").resolve()):
        raise ValueError("Refusing to train into an active policy path")
    if target.exists():
        raise FileExistsError(target)
    return target


def evaluate_policy(
    policy: QPolicy,
    *,
    episodes: int = 400,
    seed: int = 1042,
    max_rounds: int = 8,
    use_random_baseline: bool = False,
) -> Dict[str, float]:
    """Evaluate a policy (or random baseline) over held-out simulated episodes."""
    env = NegotiationEnv(seed=seed, max_rounds=max_rounds)
    rng = np.random.default_rng(seed + 77)
    personas = list(BUYER_PERSONAS.keys())

    rewards = []
    successes = []
    profits = []
    profit_ratios = []
    rounds_list = []

    for idx in range(episodes):
        persona = personas[idx % len(personas)]
        state_key, _ = env.reset(persona_name=persona)
        done = False
        ep_reward = 0.0
        last_info: Dict[str, Any] = {}

        while not done:
            valid = env.valid_actions()
            if use_random_baseline:
                action_idx = int(rng.choice(valid))
            else:
                chosen, _, seen = policy.select_greedy_action(
                    state_key=state_key,
                    valid_actions=valid,
                )
                action_idx = chosen if (chosen is not None and seen) else valid[min(1, len(valid) - 1)]

            state_key, reward, done, info = env.step(action_idx)
            ep_reward += reward
            last_info = info

        rewards.append(ep_reward)
        accepted = bool(last_info.get("deal_accepted"))
        successes.append(1 if accepted else 0)
        if accepted:
            profits.append(float(last_info.get("profit", 0.0)))
            profit_ratios.append(float(last_info.get("profit_ratio", 0.0)))
        rounds_list.append(int(last_info.get("rounds", max_rounds)))

    return {
        "episodes": float(episodes),
        "avg_reward": round(float(np.mean(rewards)), 4),
        "success_rate": round(float(np.mean(successes)), 4),
        "avg_profit": round(float(np.mean(profits)) if profits else 0.0, 2),
        "avg_profit_ratio": round(float(np.mean(profit_ratios)) if profit_ratios else 0.0, 4),
        "avg_rounds": round(float(np.mean(rounds_list)), 4),
    }


def train_and_persist(
    *,
    episodes: int = 3000,
    seed: int = 42,
    policy_path: Optional[Path] = None,
    record_in_db: bool = False,
    algorithm: str = "q_learning",
) -> Dict[str, Any]:
    """Train Q-learning offline, evaluate on held-out seed, and save policy artifact."""
    target_path = experiment_path(policy_path)

    trainer = {"q_learning": QLearningTrainer, "double_q": DoubleQLearningTrainer}[algorithm](initial_q=1.2)
    train_report = trainer.train(episodes=episodes, seed=seed)

    policy = QPolicy(
        q_table=trainer.export_q_table(),
        is_trained=True,
        metadata={
            "algorithm": algorithm,
            "episodes": episodes,
            "seed": seed,
            "unique_states": train_report.unique_states,
            "train_tail_avg_reward": train_report.final_avg_reward,
            "train_tail_success_rate": train_report.success_rate,
            "train_tail_avg_profit_ratio": train_report.avg_profit_ratio,
        },
    )

    eval_rl = evaluate_policy(policy, episodes=400, seed=seed + 1000, use_random_baseline=False)
    eval_random = evaluate_policy(policy, episodes=400, seed=seed + 1000, use_random_baseline=True)
    policy.metadata["eval_heldout"] = eval_rl
    policy.metadata["eval_random_baseline"] = eval_random
    policy.save(target_path, exclusive=True)

    if record_in_db:
        init_db()
        db = SessionLocal()
        try:
            db.add(
                RLTrainingMetadata(
                    run_name=f"{algorithm}_ep{episodes}_seed{seed}",
                    algorithm=algorithm,
                    episodes=episodes,
                    random_seed=seed,
                    final_avg_reward=train_report.final_avg_reward,
                    success_rate=eval_rl["success_rate"],
                    policy_artifact_path=str(target_path),
                    hyperparameters={
                        "alpha": trainer.alpha,
                        "gamma": trainer.gamma,
                        "epsilon_start": trainer.epsilon_start,
                        "epsilon_end": trainer.epsilon_end,
                        "epsilon_decay": trainer.epsilon_decay,
                    },
                    evaluation_summary={
                        "rl_heldout": eval_rl,
                        "random_baseline": eval_random,
                        "unique_states": train_report.unique_states,
                    },
                )
            )
            db.commit()
        finally:
            db.close()

    return {
        "policy_path": str(target_path),
        "unique_states": train_report.unique_states,
        "train_tail_avg_reward": train_report.final_avg_reward,
        "eval_rl": eval_rl,
        "eval_random": eval_random,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train BLACK MARKET AI Q-learning seller.")
    parser.add_argument("--episodes", type=int, default=3000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-db", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--algorithm", choices=["q_learning", "double_q"], default="q_learning")
    args = parser.parse_args()

    result = train_and_persist(
        episodes=args.episodes,
        seed=args.seed,
        policy_path=args.output,
        algorithm=args.algorithm,
    )
    print(f"Policy saved: {result['policy_path']}")
    print(f"Unique states visited: {result['unique_states']}")
    print(f"Train tail avg reward: {result['train_tail_avg_reward']}")
    print(f"Held-out RL eval: {result['eval_rl']}")
    print(f"Held-out Random eval: {result['eval_random']}")


if __name__ == "__main__":
    main()
