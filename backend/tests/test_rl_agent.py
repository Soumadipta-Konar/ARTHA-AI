"""Tests for RL state discretization, rewards, environment, Q-learning, and policy persistence."""

from pathlib import Path

import numpy as np

from app.negotiation.strategy import NegotiationAction
from app.reinforcement_learning.actions import ACTION_TO_INDEX, get_valid_action_indices
from app.reinforcement_learning.environment import NegotiationEnv
from app.reinforcement_learning.policy import QPolicy
from app.reinforcement_learning.q_learning import QLearningTrainer
from app.reinforcement_learning.reward import compute_step_reward
from app.reinforcement_learning.rl_agent import RLNegotiationAgent
from app.reinforcement_learning.state import (
    NegotiationStateObservation,
    discretize_state,
    state_to_key,
)


def test_state_discretization_and_valid_actions() -> None:
    """Verify 8-tuple discretization is deterministic and ACCEPT is masked below floor."""
    obs = NegotiationStateObservation(
        current_seller_price=1100.0,
        initial_asking_price=1200.0,
        min_acceptable_price=850.0,
        buyer_offer=780.0,
        est_buyer_wtp=1000.0,
        est_buyer_desperation=0.4,
        inventory_qty=3,
        market_demand_index=0.65,
        current_round=2,
        max_rounds=8,
        previous_action=NegotiationAction.COUNTER_HIGH,
    )
    state_tuple = discretize_state(obs)
    assert len(state_tuple) == 8
    assert state_to_key(state_tuple) == "|".join(str(x) for x in state_tuple)

    valid_low = get_valid_action_indices(
        buyer_offer=780.0, min_acceptable_price=850.0, current_round=2, max_rounds=8
    )
    assert ACTION_TO_INDEX[NegotiationAction.ACCEPT] not in valid_low

    valid_ok = get_valid_action_indices(
        buyer_offer=900.0, min_acceptable_price=850.0, current_round=2, max_rounds=8
    )
    assert ACTION_TO_INDEX[NegotiationAction.ACCEPT] in valid_ok


def test_reward_shaping_distinguishes_profit_and_failure() -> None:
    """Verify profitable deals yield positive reward and failures yield negative reward."""
    r_high_profit = compute_step_reward(
        deal_accepted=True,
        deal_failed=False,
        agreed_price=1150.0,
        min_acceptable_price=800.0,
        initial_asking_price=1200.0,
        prev_seller_price=1180.0,
        new_seller_price=1150.0,
        buyer_desperation=0.5,
    )
    r_fail = compute_step_reward(
        deal_accepted=False,
        deal_failed=True,
        agreed_price=0.0,
        min_acceptable_price=800.0,
        initial_asking_price=1200.0,
        prev_seller_price=1100.0,
        new_seller_price=1100.0,
        buyer_desperation=0.5,
    )
    assert r_high_profit > 1.0
    assert r_fail < -0.4


def test_environment_and_q_learning_update() -> None:
    """Verify environment step mechanics and Bellman update mutate Q-values accurately."""
    env = NegotiationEnv(seed=7)
    s0, obs = env.reset(persona_name="fair_analytical", asking_price=1000.0, min_acceptable_price=750.0)
    assert obs.current_round == 1

    valid = env.valid_actions()
    s1, reward, done, info = env.step(valid[0])
    assert isinstance(s1, str)
    assert isinstance(reward, float)
    assert "valid_actions" in info

    trainer = QLearningTrainer(alpha=0.5, gamma=0.9)
    updated_q = trainer.update(
        state_key=s0,
        action_idx=valid[0],
        reward=1.5,
        next_state_key=s1,
        next_valid_actions=info["valid_actions"],
        done=True,
    )
    assert np.isclose(updated_q, 0.75)


def test_untrained_agent_does_not_claim_trained_and_trains_real_policy(tmp_path: Path) -> None:
    """Verify honest untrained status, real multi-episode training, and persistence roundtrip."""
    policy_file = tmp_path / "test_q_policy.json"

    # Untrained agent must report is_trained=False and fall back cleanly.
    untrained_agent = RLNegotiationAgent(policy_path=policy_file)
    assert untrained_agent.is_trained is False
    obs = NegotiationStateObservation(
        current_seller_price=1100.0,
        initial_asking_price=1200.0,
        min_acceptable_price=850.0,
        buyer_offer=920.0,
        est_buyer_wtp=1050.0,
        est_buyer_desperation=0.45,
        inventory_qty=4,
        market_demand_index=0.6,
        current_round=2,
        max_rounds=8,
    )
    prop_untrained = untrained_agent.propose(obs)
    assert prop_untrained.metadata["rl_used"] is False
    assert prop_untrained.metadata["policy_trained"] is False

    # Train real Q-learning episodes and persist.
    trainer = QLearningTrainer()
    report = trainer.train(episodes=600, seed=123)
    assert report.episodes == 600
    assert report.unique_states > 10

    policy = QPolicy(
        q_table=trainer.export_q_table(),
        is_trained=True,
        metadata={"episodes": report.episodes, "seed": 123},
    )
    policy.save(policy_file)

    loaded_agent = RLNegotiationAgent(policy_path=policy_file)
    assert loaded_agent.is_trained is True

    # Inference must not modify Q-table.
    before = {k: list(v) for k, v in loaded_agent.policy.q_table.items()}
    _ = loaded_agent.propose(obs)
    assert loaded_agent.policy.q_table == before
