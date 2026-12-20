"""Asymmetric Nash Bargaining Solution and bargaining power estimation.

Assumptions & Limitations:
1. Disagreement payoffs represent outside options (stock holding value for seller,
   competing vendor price for buyer).
2. Bargaining power beta in [0.2, 0.85] reflects demand, scarcity, and buyer urgency.
3. Grid refinement over 250 ZOPA points ensures support for arbitrary utility curvature.
"""

from dataclasses import dataclass
from typing import Optional

from app.game_theory.utility import buyer_utility, compute_zopa, seller_utility


@dataclass(frozen=True)
class NashSolution:
    """Result of solving the asymmetric Nash Bargaining problem."""

    zopa_exists: bool
    nash_price: Optional[float]
    seller_bargaining_power: float
    seller_utility_at_nash: float
    buyer_utility_at_nash: float
    nash_product: float


def compute_bargaining_power(
    *,
    demand_index: float,
    competition_index: float,
    inventory_qty: int,
    buyer_desperation: float,
) -> float:
    """Compute seller bargaining power beta in [0.20, 0.85]."""
    scarcity_bonus = 0.15 if inventory_qty <= 2 else (0.06 if inventory_qty <= 5 else -0.05)
    raw = (
        0.50
        + 0.22 * (demand_index - 0.5)
        - 0.22 * (competition_index - 0.5)
        + 0.18 * (buyer_desperation - 0.3)
        + scarcity_bonus
    )
    return round(max(0.20, min(0.85, raw)), 4)


def solve_nash_bargaining(
    *,
    min_acceptable_price: float,
    ask_price: float,
    est_buyer_wtp: float,
    anchor_low_price: float,
    seller_bargaining_power: float = 0.55,
    round_number: int = 1,
    seller_discount: float = 0.96,
    buyer_discount: float = 0.93,
    seller_disagreement: float = 0.0,
    buyer_disagreement: float = 0.0,
    seller_alpha: float = 1.0,
    buyer_alpha: float = 1.0,
    grid_points: int = 250,
) -> NashSolution:
    """Maximize (U_s(p) - d_s)^beta * (U_b(p) - d_b)^(1 - beta) over ZOPA."""
    zopa = compute_zopa(min_acceptable_price, est_buyer_wtp)
    beta = max(0.05, min(0.95, seller_bargaining_power))

    if not zopa.exists:
        return NashSolution(
            zopa_exists=False,
            nash_price=None,
            seller_bargaining_power=round(beta, 4),
            seller_utility_at_nash=0.0,
            buyer_utility_at_nash=0.0,
            nash_product=0.0,
        )

    low = zopa.lower_bound
    high = zopa.upper_bound
    if abs(high - low) < 1e-6:
        u_s = seller_utility(
            low,
            min_acceptable_price,
            ask_price,
            round_number=round_number,
            discount_factor=seller_discount,
            risk_alpha=seller_alpha,
        )
        u_b = buyer_utility(
            low,
            est_buyer_wtp,
            anchor_low_price,
            round_number=round_number,
            discount_factor=buyer_discount,
            risk_alpha=buyer_alpha,
        )
        return NashSolution(
            zopa_exists=True,
            nash_price=round(low, 2),
            seller_bargaining_power=round(beta, 4),
            seller_utility_at_nash=u_s,
            buyer_utility_at_nash=u_b,
            nash_product=round((max(0.0, u_s - seller_disagreement) ** beta) * (max(0.0, u_b - buyer_disagreement) ** (1.0 - beta)), 6),
        )

    best_price = (low + high) / 2.0
    best_product = -1.0
    best_us = 0.0
    best_ub = 0.0

    steps = max(20, grid_points)
    for idx in range(steps + 1):
        p = low + (high - low) * (idx / steps)
        u_s = seller_utility(
            p,
            min_acceptable_price,
            ask_price,
            round_number=round_number,
            discount_factor=seller_discount,
            risk_alpha=seller_alpha,
        )
        u_b = buyer_utility(
            p,
            est_buyer_wtp,
            anchor_low_price,
            round_number=round_number,
            discount_factor=buyer_discount,
            risk_alpha=buyer_alpha,
        )
        net_s = u_s - seller_disagreement
        net_b = u_b - buyer_disagreement
        if net_s <= 0.0 or net_b <= 0.0:
            product = 0.0
        else:
            product = (net_s ** beta) * (net_b ** (1.0 - beta))

        if product > best_product:
            best_product = product
            best_price = p
            best_us = u_s
            best_ub = u_b

    return NashSolution(
        zopa_exists=True,
        nash_price=round(best_price, 2),
        seller_bargaining_power=round(beta, 4),
        seller_utility_at_nash=round(best_us, 6),
        buyer_utility_at_nash=round(best_ub, 6),
        nash_product=round(max(0.0, best_product), 6),
    )
