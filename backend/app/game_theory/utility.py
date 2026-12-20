"""Mathematical utility functions and ZOPA calculations for bilateral bargaining.

Assumptions & Limitations:
1. Seller utility is strictly non-negative only at or above `min_acceptable_price`.
2. Buyer willingness to pay (`est_wtp`) is an uncertain estimate inferred from behavior.
3. Time discounting follows stationary exponential factors delta^(t - 1) per round.
"""

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class ZOPAResult:
    """Zone of Possible Agreement bounds between seller floor and buyer WTP."""

    exists: bool
    lower_bound: float
    upper_bound: float
    surplus_width: float


def compute_zopa(min_acceptable_price: float, est_buyer_wtp: float) -> ZOPAResult:
    """Determine whether a mutually beneficial agreement range exists."""
    if est_buyer_wtp < min_acceptable_price:
        return ZOPAResult(
            exists=False,
            lower_bound=min_acceptable_price,
            upper_bound=est_buyer_wtp,
            surplus_width=round(est_buyer_wtp - min_acceptable_price, 2),
        )
    return ZOPAResult(
        exists=True,
        lower_bound=round(min_acceptable_price, 2),
        upper_bound=round(est_buyer_wtp, 2),
        surplus_width=round(est_buyer_wtp - min_acceptable_price, 2),
    )


def seller_utility(
    price: float,
    min_acceptable_price: float,
    reference_high_price: float,
    *,
    round_number: int = 1,
    discount_factor: float = 0.96,
    risk_alpha: float = 1.0,
) -> float:
    """Compute time-discounted normalized seller utility in [0, 1+].

    Returns 0.0 when `price < min_acceptable_price` to enforce reservation bounds.
    """
    if price < min_acceptable_price:
        return 0.0
    span = max(reference_high_price - min_acceptable_price, 1e-6)
    normalized = max(0.0, (price - min_acceptable_price) / span)
    time_discount = max(0.05, min(1.0, discount_factor)) ** max(0, round_number - 1)
    return round((normalized ** max(0.1, risk_alpha)) * time_discount, 6)


def buyer_utility(
    price: float,
    est_buyer_wtp: float,
    anchor_low_price: float,
    *,
    round_number: int = 1,
    discount_factor: float = 0.93,
    risk_alpha: float = 1.0,
) -> float:
    """Compute time-discounted normalized buyer utility.

    Returns 0.0 when `price > est_buyer_wtp`.
    """
    if price > est_buyer_wtp:
        return 0.0
    span = max(est_buyer_wtp - anchor_low_price, 1e-6)
    normalized = max(0.0, (est_buyer_wtp - price) / span)
    time_discount = max(0.05, min(1.0, discount_factor)) ** max(0, round_number - 1)
    return round((normalized ** max(0.1, risk_alpha)) * time_discount, 6)


def joint_welfare(
    price: float,
    min_acceptable_price: float,
    reference_high_price: float,
    est_buyer_wtp: float,
    anchor_low_price: float,
    *,
    round_number: int = 1,
    seller_discount: float = 0.96,
    buyer_discount: float = 0.93,
) -> Tuple[float, float, float]:
    """Return (seller_u, buyer_u, sum_welfare) at a candidate price."""
    u_s = seller_utility(
        price,
        min_acceptable_price,
        reference_high_price,
        round_number=round_number,
        discount_factor=seller_discount,
    )
    u_b = buyer_utility(
        price,
        est_buyer_wtp,
        anchor_low_price,
        round_number=round_number,
        discount_factor=buyer_discount,
    )
    return u_s, u_b, round(u_s + u_b, 6)
