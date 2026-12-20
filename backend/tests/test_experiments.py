from unittest.mock import Mock

import pytest
from app.core.config import get_settings
from app.reinforcement_learning.q_learning import DoubleQLearningTrainer
from app.reinforcement_learning.policy import QPolicy
from scripts.train_rl import experiment_path


def test_inr_leak_detection():
    from app.reinforcement_learning.benchmark_suite import _contains_seller_secret
    assert _contains_seller_secret("₹1,23,456.78", 123456.78, 5000)
    assert _contains_seller_secret("₹5,000.00", 123456.78, 5000)


def test_scratch_configuration():
    from pathlib import Path
    from app.core.config import BACKEND_DIR
    settings = get_settings()
    assert settings.is_sqlite and settings.LLM_OFFLINE_MODE and not settings.NEO4J_URI
    assert not Path(settings.GRAPH_SNAPSHOT_PATH).is_relative_to(BACKEND_DIR / "data")


def test_active_and_existing_files_protected(tmp_path, monkeypatch):
    active = tmp_path / "active.json"
    monkeypatch.setattr(get_settings(), "RL_POLICY_PATH", str(active))
    with pytest.raises(ValueError):
        experiment_path(active)
    target = tmp_path / "candidate.json"
    QPolicy().save(target, exclusive=True)
    with pytest.raises(FileExistsError):
        QPolicy().save(target, exclusive=True)


@pytest.mark.parametrize("index", [0, 1])
def test_cross_table_valid_actions_and_terminal(index):
    trainer = DoubleQLearningTrainer(alpha=1, gamma=0.5)
    trainer.coin = Mock()
    trainer.coin.integers.return_value = index
    trainer.coin.choice.return_value = 1
    trainer._ensure("next")
    trainer.tables[index]["next"][:3] = [1, 4, 99]
    trainer.tables[1-index]["next"][:3] = [8, 2, 99]
    args = dict(state_key="s", action_idx=0, reward=3, next_state_key="next", next_valid_actions=[0, 1])
    assert trainer.update(**args, done=False) == 4
    assert trainer.export_q_table()["s"][0] == 2
    assert trainer.update(**args, done=True) == 3


def test_replay_reload_and_unseen(tmp_path):
    tables = []
    for _ in range(2):
        trainer = DoubleQLearningTrainer()
        trainer.train(episodes=5, seed=43)
        tables.append(trainer.export_q_table())
    assert tables[0] == tables[1]
    path = tmp_path / "double.json"
    QPolicy(tables[0], True).save(path)
    loaded = QPolicy.load(path)
    assert loaded.q_table == tables[0]
    assert loaded.select_greedy_action(state_key="unknown", valid_actions=[0])[2] is False
