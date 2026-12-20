"""Tabular Q-learning trainer using NumPy arrays for value updates."""

from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np

from app.reinforcement_learning.actions import NUM_ACTIONS
from app.reinforcement_learning.environment import NegotiationEnv


@dataclass
class TrainingReport:
    """Real training metrics captured directly from executed Q-learning episodes."""

    episodes: int
    seed: int
    final_avg_reward: float
    success_rate: float
    avg_profit_ratio: float
    avg_rounds: float
    unique_states: int
    steps: int = 0
    reward_history: List[float] = field(default_factory=list)


class QLearningTrainer:
    """Offline tabular Q-learning optimizer with epsilon-greedy exploration."""

    def __init__(
        self,
        *,
        alpha: float = 0.15,
        gamma: float = 0.96,
        epsilon_start: float = 0.95,
        epsilon_end: float = 0.05,
        epsilon_decay: float = 0.9992,
        initial_q: float = 0.0,
    ) -> None:
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon_start = epsilon_start
        self.epsilon_end = epsilon_end
        self.epsilon_decay = epsilon_decay
        self.initial_q = initial_q
        self.q_table: Dict[str, np.ndarray] = {}

    def _get_q_values(self, state_key: str) -> np.ndarray:
        if state_key not in self.q_table:
            self.q_table[state_key] = np.full(NUM_ACTIONS, self.initial_q, dtype=np.float64)
        return self.q_table[state_key]

    def select_action(
        self,
        *,
        state_key: str,
        valid_actions: List[int],
        epsilon: float,
        rng: np.random.Generator,
    ) -> int:
        """Select valid action via epsilon-greedy exploration/exploitation."""
        if not valid_actions:
            raise ValueError("valid_actions must not be empty.")
        if float(rng.random()) < epsilon:
            return int(rng.choice(valid_actions))

        q_vals = self._get_q_values(state_key)
        best_val = max(q_vals[a] for a in valid_actions)
        best_actions = [a for a in valid_actions if np.isclose(q_vals[a], best_val)]
        return int(rng.choice(best_actions))

    def update(
        self,
        *,
        state_key: str,
        action_idx: int,
        reward: float,
        next_state_key: str,
        next_valid_actions: List[int],
        done: bool,
    ) -> float:
        """Apply Bellman Q-learning update and return updated Q(s, a)."""
        q_curr = self._get_q_values(state_key)
        if done or not next_valid_actions:
            target = reward
        else:
            q_next = self._get_q_values(next_state_key)
            max_next = float(max(q_next[a] for a in next_valid_actions))
            target = reward + self.gamma * max_next

        td_error = target - float(q_curr[action_idx])
        q_curr[action_idx] += self.alpha * td_error
        return float(q_curr[action_idx])

    def train(
        self,
        *,
        episodes: int = 1500,
        seed: int = 42,
        max_rounds: int = 8,
    ) -> TrainingReport:
        """Train tabular Q-values over simulated negotiation episodes."""
        if episodes <= 0:
            raise ValueError("episodes must be positive.")

        env = NegotiationEnv(seed=seed, max_rounds=max_rounds)
        rng = np.random.default_rng(seed + 101)
        epsilon = self.epsilon_start

        rewards: List[float] = []
        successes: List[int] = []
        profit_ratios: List[float] = []
        rounds_list: List[int] = []
        steps = 0

        for _ in range(episodes):
            state_key, _ = env.reset()
            ep_reward = 0.0
            done = False
            last_info: Dict[str, object] = {}

            while not done:
                valid = env.valid_actions()
                action_idx = self.select_action(
                    state_key=state_key,
                    valid_actions=valid,
                    epsilon=epsilon,
                    rng=rng,
                )
                next_state_key, reward, done, info = env.step(action_idx)
                steps += 1
                self.update(
                    state_key=state_key,
                    action_idx=action_idx,
                    reward=reward,
                    next_state_key=next_state_key,
                    next_valid_actions=info["valid_actions"],
                    done=done,
                )
                state_key = next_state_key
                ep_reward += reward
                last_info = info

            epsilon = max(self.epsilon_end, epsilon * self.epsilon_decay)
            rewards.append(round(ep_reward, 4))
            successes.append(1 if last_info.get("deal_accepted") else 0)
            if last_info.get("deal_accepted"):
                profit_ratios.append(float(last_info.get("profit_ratio", 0.0)))
            rounds_list.append(int(last_info.get("rounds", max_rounds)))

        tail_window = min(200, len(rewards))
        return TrainingReport(
            episodes=episodes,
            seed=seed,
            final_avg_reward=round(float(np.mean(rewards[-tail_window:])), 4),
            success_rate=round(float(np.mean(successes[-tail_window:])), 4),
            avg_profit_ratio=round(
                float(np.mean(profit_ratios[-tail_window:])) if profit_ratios else 0.0, 4
            ),
            avg_rounds=round(float(np.mean(rounds_list[-tail_window:])), 4),
            unique_states=len(self.q_table),
            steps=steps,
            reward_history=rewards,
        )

    def export_q_table(self) -> Dict[str, List[float]]:
        """Convert NumPy Q-table arrays into JSON-serializable float lists."""
        return {key: [round(float(x), 6) for x in vals] for key, vals in self.q_table.items()}


class DoubleQLearningTrainer(QLearningTrainer):
    """Keep the mean in q_table for shared action selection and QPolicy export."""

    def __init__(self, **kwargs: float) -> None:
        super().__init__(**kwargs)
        self.tables: tuple[dict[str, np.ndarray], dict[str, np.ndarray]] = ({}, {})
        self.coin = np.random.default_rng(0)

    def train(self, *, episodes=1500, seed=42, max_rounds=8) -> TrainingReport:
        self.coin = np.random.default_rng(seed + 202)
        return super().train(episodes=episodes, seed=seed, max_rounds=max_rounds)

    def _ensure(self, key: str) -> None:
        if key not in self.tables[0]:
            for table in self.tables:
                table[key] = self._get_q_values(key).copy()

    def update(self, *, state_key: str, action_idx: int, reward: float,
               next_state_key: str, next_valid_actions: List[int], done: bool) -> float:
        self._ensure(state_key)
        index = int(self.coin.integers(2))
        primary, other = self.tables[index], self.tables[1 - index]
        target = reward
        if not done and next_valid_actions:
            self._ensure(next_state_key)
            values = primary[next_state_key][next_valid_actions]
            ties = np.flatnonzero(values == values.max())
            best = next_valid_actions[int(self.coin.choice(ties))]
            target += self.gamma * other[next_state_key][best]
        row = primary[state_key]
        row[action_idx] += self.alpha * (target - row[action_idx])
        self.q_table[state_key][action_idx] = (row[action_idx] + other[state_key][action_idx]) / 2
        return float(row[action_idx])
