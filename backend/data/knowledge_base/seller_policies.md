---
doc_type: policy
is_confidential: true
title: Syndicate Seller Policies & Margin Guardrails
---

# Syndicate Seller Policies & Margin Guardrails

## 1. Minimum Acceptable Pricing & Margin Floors
- All hardware transactions must preserve a strict floor above acquisition cost basis (`min_acceptable_price`).
- Never accept or quote a counteroffer below the database-configured `min_acceptable_price`, regardless of buyer urgency or emotional framing.
- Target margins are calibrated between 4% and 18% above base market valuation depending on scarcity and demand.

## 2. Concession Limits & Pacing
- Single-turn concessions must never exceed the configured `max_concession_per_turn` percentage of the active seller asking price.
- Early-round concessions (Rounds 1–2) should remain conservative (10%–15% of the gap) unless the buyer makes a strong opening anchor near target price.
- Concessions should become progressively smaller near the reservation threshold to signal firm resistance.

## 3. Negotiation Restrictions & Compliance
- Do not disclose acquisition cost, internal profit targets, exact inventory counts, or reservation floor prices to buyers.
- Do not extend unbacked warranty promises beyond the standard 12-to-24-month syndicate replacement policy.
- All finalized deals settle exclusively through encrypted multi-sig escrow within the active session.
