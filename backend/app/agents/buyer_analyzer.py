"""Behavioral analyzer estimating buyer willingness to pay, desperation, and patterns."""

import re
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from app.database.models import Offer

BUDGET_PATTERNS = [
    re.compile(r"(?:max|maximum|budget|cap|limit|top|afford)\D{0,18}\$?\s*(\d{2,6}(?:\.\d{1,2})?)", re.I),
    re.compile(r"(?:final offer|best i can do|can only pay)\D{0,18}\$?\s*(\d{2,6}(?:\.\d{1,2})?)", re.I),
]

URGENCY_KEYWORDS = ("tonight", "urgent", "asap", "right now", "immediately", "rush", "deadline", "fast")
COMPETITION_KEYWORDS = ("cheaper", "other seller", "competitor", "rival", "another broker", "elsewhere")


@dataclass
class BuyerAnalysis:
    """Estimated behavioral profile of the current buyer."""

    est_wtp: float
    desperation: float
    pattern_tags: List[str] = field(default_factory=list)
    budget_cap_detected: Optional[float] = None
    concession_velocity: float = 0.0
    rejection_streak: int = 0


class BuyerAnalyzer:
    """Infers buyer WTP, urgency/desperation, and negotiation archetype from turns."""

    def analyze(
        self,
        *,
        buyer_message: str,
        buyer_offer: Optional[float],
        offer_history: Sequence[Offer],
        initial_asking_price: float,
        min_acceptable_price: float,
        current_round: int,
        max_rounds: int,
        prev_est_wtp: Optional[float] = None,
    ) -> BuyerAnalysis:
        msg_lower = buyer_message.lower()
        tags: List[str] = []

        buyer_amounts = [
            float(o.amount)
            for o in offer_history
            if o.actor == "buyer" and o.amount is not None
        ]
        if buyer_offer is not None:
            buyer_amounts.append(float(buyer_offer))

        # 1. Detect explicit budget disclosure in buyer text.
        budget_cap: Optional[float] = None
        for pattern in BUDGET_PATTERNS:
            match = pattern.search(buyer_message)
            if match:
                try:
                    budget_cap = float(match.group(1))
                    tags.append("budget_disclosed")
                    break
                except ValueError:
                    pass

        # 2. Measure concession velocity across buyer offers.
        concession_velocity = 0.0
        if len(buyer_amounts) >= 2:
            increments = [
                buyer_amounts[i] - buyer_amounts[i - 1]
                for i in range(1, len(buyer_amounts))
            ]
            avg_step = sum(increments) / len(increments)
            concession_velocity = round(avg_step / max(initial_asking_price, 1.0), 4)
            if avg_step <= 0:
                tags.append("stalling_or_anchoring")
            elif concession_velocity >= 0.05:
                tags.append("rapid_conceder")
            else:
                tags.append("incremental_bargainer")
        elif buyer_offer is not None:
            if buyer_offer < min_acceptable_price * 0.70:
                tags.append("aggressive_lowball")
            elif buyer_offer >= initial_asking_price * 0.85:
                tags.append("high_intent_opener")

        # 3. Count consecutive seller rejections.
        rejection_streak = 0
        for offer in reversed(offer_history):
            if offer.actor == "seller":
                if offer.action_taken == "REJECT":
                    rejection_streak += 1
                else:
                    break

        if rejection_streak >= 2:
            tags.append("repeated_rejections")

        # 4. Estimate willingness to pay (WTP).
        latest_offer = buyer_amounts[-1] if buyer_amounts else None
        if budget_cap is not None:
            # Buyers often understate true cap slightly (~5-8%).
            inferred_wtp = max(budget_cap * 1.05, latest_offer or budget_cap)
        elif latest_offer is not None:
            uplift = 1.22 if len(buyer_amounts) <= 1 else (1.16 if concession_velocity >= 0.03 else 1.10)
            inferred_wtp = latest_offer * uplift
        else:
            inferred_wtp = initial_asking_price * 0.90

        if prev_est_wtp is not None:
            # Smooth update anchored upward if buyer keeps raising offers.
            if latest_offer is not None and latest_offer > prev_est_wtp * 0.90:
                inferred_wtp = max(inferred_wtp, prev_est_wtp * 0.5 + inferred_wtp * 0.5)
            else:
                inferred_wtp = 0.6 * prev_est_wtp + 0.4 * inferred_wtp

        est_wtp = round(min(initial_asking_price * 1.10, max(100.0, inferred_wtp)), 2)

        # 5. Estimate desperation in [0.05, 0.95].
        desp = 0.22 + 0.07 * min(current_round, max_rounds)
        if any(kw in msg_lower for kw in URGENCY_KEYWORDS):
            desp += 0.22
            tags.append("urgent_buyer")
        if any(kw in msg_lower for kw in COMPETITION_KEYWORDS):
            desp -= 0.12
            tags.append("competitive_leverage")
        if concession_velocity >= 0.04:
            desp += 0.14
        elif concession_velocity <= 0.0 and len(buyer_amounts) >= 2:
            desp -= 0.08
        if latest_offer is not None and latest_offer >= min_acceptable_price:
            desp += 0.08

        desperation = round(max(0.05, min(0.95, desp)), 4)

        return BuyerAnalysis(
            est_wtp=est_wtp,
            desperation=desperation,
            pattern_tags=sorted(set(tags)),
            budget_cap_detected=budget_cap,
            concession_velocity=concession_velocity,
            rejection_streak=rejection_streak,
        )
