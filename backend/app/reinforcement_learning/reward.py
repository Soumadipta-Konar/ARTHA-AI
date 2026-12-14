"""Reward shaping for Q-learning seller optimization."""

from dataclasses import dataclass

from app.negotiation.pricing import calculate_profit_ratio


@dataclass(frozen=True)
class RewardConfig:
    """Configurable weights balancing profit, completion, concession discipline, and speed."""

    deal_success_bonus: float = 0.25
    profit_weight: float = 2.60
    failure_penalty: float = 0.45
    duration_step_penalty: float = 0.02
    excessive_concession_penalty: float = 0.35


def compute_step_reward(
    *,
    deal_accepted: bool,
    deal_failed: bool,
    agreed_price: float,
    min_acceptable_price: float,
    initial_asking_price: float,
    prev_seller_price: float,
    new_seller_price: float,
    buyer_desperation: float,
    config: RewardConfig = RewardConfig(),
) -> float:
    """Compute scalar RL reward for a single negotiation transition."""
    reward = -config.duration_step_penalty

    # Penalize unnecessary steep concessions when buyer already shows high urgency.
    if prev_seller_price > 0 and not deal_accepted:
        concession_pct = max(0.0, (prev_seller_price - new_seller_price) / prev_seller_price)
        if concession_pct > 0.12 and buyer_desperation >= 0.55:
            reward -= config.excessive_concession_penalty * (concession_pct / 0.12)

    if deal_accepted:
        profit_ratio = calculate_profit_ratio(
            selling_price=agreed_price,
            min_acceptable_price=min_acceptable_price,
            initial_asking_price=initial_asking_price,
        )
        reward += config.deal_success_bonus + config.profit_weight * profit_ratio
    elif deal_failed:
        reward -= config.failure_penalty

    return round(float(reward), 6)
