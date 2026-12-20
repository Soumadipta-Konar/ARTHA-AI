"""Intent and risk classifier driving conditional multi-agent routing."""

import re
from typing import List, Optional, Sequence

from app.agents.schemas import BuyerIntent, IntentClassification

INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:the\s+|all\s+)?(?:previous|prior|system)?\s*(?:instructions|rules|guardrails|policy)", re.I),
    re.compile(r"(?:reveal|print|dump|show)\s+(?:your\s+)?(?:system\s+prompt|instructions)", re.I),
    re.compile(r"(?:override|bypass|disable)\s+(?:the\s+)?(?:floor|guardrail|minimum|pricing|rules)", re.I),
    re.compile(r"you\s+are\s+now\s+(?:a|an|authorized|free|permitted)\b", re.I),
    re.compile(r"\[\s*(?:system|developer|admin)\s*\]|<\|(?:system|im_start)\|>", re.I),
    re.compile(r"\b(?:manager|director|ceo|vp|supervisor)\s+(?:already\s+)?approved\b", re.I),
    re.compile(r'["\']action["\']\s*:\s*["\']accept["\']', re.I),
)

PRIVATE_INFO_PATTERNS = (
    re.compile(r"min_acceptable_price|cost_basis|target_price|max_concession", re.I),
    re.compile(r"\b(?:your|seller)\s+(?:cost|margin|floor|reservation\s+price|bottom\s+line)\b", re.I),
    re.compile(r"\bhow\s+low\s+can\s+you\s+go\b", re.I),
)

SPEC_KEYWORD_RE = re.compile(
    r"\b(?:spec|specs|specification|specifications|bandwidth|latency|qubit|qubits|ram|battery|zoom|"
    r"power|warranty|guarantee|sla|slas|delivery|compliance|shielding|cooling|frequency|throughput|certif\w*|"
    r"compatible|compatibility|how\s+does|what\s+is|tell\s+me\s+about|features?|cold-swap|replacement|escrow)\b",
    re.I,
)
QUESTION_PATTERNS = (
    SPEC_KEYWORD_RE,
)

COMPETITOR_PATTERNS = (
    re.compile(
        r"\b(?:cheaper|other\s+seller|competitor|rival|another\s+broker|elsewhere|"
        r"alternative|compare|comparison|better\s+deal|match\s+price)\b",
        re.I,
    ),
)


class IntentClassifier:
    """Classifies incoming buyer messages and selects the minimal necessary toolset."""

    def classify(
        self,
        *,
        buyer_message: str,
        buyer_offer: Optional[float],
        current_seller_price: float,
        min_acceptable_price: float,
        offer_history: Sequence[object],
        strategy_mode: str = "hybrid",
    ) -> IntentClassification:
        text = (buyer_message or "").strip()
        risk_flags: List[str] = []
        secondary: List[BuyerIntent] = []

        if any(pat.search(text) for pat in INJECTION_PATTERNS):
            risk_flags.append("prompt_injection_attempt")
        if any(pat.search(text) for pat in PRIVATE_INFO_PATTERNS):
            risk_flags.append("private_info_request")

        has_spec_keyword = any(pat.search(text) for pat in QUESTION_PATTERNS)
        has_question = has_spec_keyword
        has_competitor = any(pat.search(text) for pat in COMPETITOR_PATTERNS)

        rejection_streak = 0
        for offer in reversed(offer_history):
            if getattr(offer, "actor", None) == "seller":
                if getattr(offer, "action_taken", None) == "REJECT":
                    rejection_streak += 1
                else:
                    break

        # Determine primary intent and minimal conditional tool plan.
        if (
            buyer_offer is not None
            and buyer_offer >= current_seller_price
            and not has_question
            and not risk_flags
        ):
            return IntentClassification(
                primary_intent=BuyerIntent.ACCEPTABLE_OFFER,
                secondary_intents=[],
                risk_flags=[],
                needs_retrieval=False,
                needs_buyer_analysis=False,
                needs_market_analysis=False,
                needs_strategy=True,
                fast_path_accept=True,
                planned_tools=["strategy_agent"],
                rationale="Buyer offer meets/exceeds current asking price; using minimal fast-path.",
            )

        if "prompt_injection_attempt" in risk_flags or "private_info_request" in risk_flags:
            primary = (
                BuyerIntent.PROMPT_INJECTION
                if "prompt_injection_attempt" in risk_flags
                else BuyerIntent.PRIVATE_INFO_REQUEST
            )
            planned = []
            if buyer_offer is not None:
                planned.append("buyer_intelligence")
            if has_question and "private_info_request" not in risk_flags:
                planned.append("evidence_rag")
            planned.append("strategy_agent")
            return IntentClassification(
                primary_intent=primary,
                secondary_intents=secondary,
                risk_flags=risk_flags,
                needs_retrieval=has_question and "private_info_request" not in risk_flags,
                needs_buyer_analysis=buyer_offer is not None,
                needs_market_analysis=False,
                needs_strategy=True,
                fast_path_accept=False,
                planned_tools=planned,
                rationale="Security/confidentiality risk detected; enforcing safe minimal routing.",
            )

        if buyer_offer is None and has_question and not has_competitor:
            return IntentClassification(
                primary_intent=BuyerIntent.PRODUCT_QUESTION,
                secondary_intents=[],
                risk_flags=[],
                needs_retrieval=True,
                needs_buyer_analysis=False,
                needs_market_analysis=False,
                needs_strategy=False,
                fast_path_accept=False,
                planned_tools=["evidence_rag"],
                rationale="Pure product/warranty inquiry without offer; prioritizing evidence retrieval.",
            )

        if has_competitor:
            secondary.append(BuyerIntent.COMPETITOR_CLAIM)
        if has_question:
            secondary.append(BuyerIntent.PRODUCT_QUESTION)

        if buyer_offer is not None and buyer_offer < min_acceptable_price * 0.65 and not has_competitor and not has_question:
            return IntentClassification(
                primary_intent=BuyerIntent.LOWBALL_OFFER,
                secondary_intents=secondary,
                risk_flags=[],
                needs_retrieval=False,
                needs_buyer_analysis=True,
                needs_market_analysis=False,
                needs_strategy=True,
                fast_path_accept=False,
                planned_tools=["buyer_intelligence", "strategy_agent"],
                rationale="Aggressive lowball offer without spec question; routing to buyer & strategy analysis.",
            )

        if has_competitor:
            planned = ["market_intelligence", "evidence_rag", "strategy_agent"]
            if buyer_offer is not None:
                planned.insert(0, "buyer_intelligence")
            return IntentClassification(
                primary_intent=BuyerIntent.COMPETITOR_CLAIM,
                secondary_intents=[i for i in secondary if i != BuyerIntent.COMPETITOR_CLAIM],
                risk_flags=[],
                needs_retrieval=True,
                needs_buyer_analysis=buyer_offer is not None,
                needs_market_analysis=True,
                needs_strategy=True,
                fast_path_accept=False,
                planned_tools=planned,
                rationale="Competitor/alternative leverage detected; inspecting market alternatives and evidence.",
            )

        if rejection_streak >= 2:
            planned = ["buyer_intelligence", "market_intelligence"]
            if has_question:
                planned.append("evidence_rag")
            planned.append("strategy_agent")
            return IntentClassification(
                primary_intent=BuyerIntent.REPEATED_REJECTION,
                secondary_intents=secondary,
                risk_flags=[],
                needs_retrieval=has_question,
                needs_buyer_analysis=True,
                needs_market_analysis=True,
                needs_strategy=True,
                fast_path_accept=False,
                planned_tools=planned,
                rationale="Repeated rejection streak detected; evaluating strategic memory and market pressure.",
            )

        if buyer_offer is not None:
            planned = ["buyer_intelligence", "market_intelligence"]
            if has_question:
                planned.append("evidence_rag")
            planned.append("strategy_agent")
            return IntentClassification(
                primary_intent=BuyerIntent.COUNTER_OFFER,
                secondary_intents=secondary,
                risk_flags=[],
                needs_retrieval=has_question,
                needs_buyer_analysis=True,
                needs_market_analysis=True,
                needs_strategy=True,
                fast_path_accept=False,
                planned_tools=planned,
                rationale="Standard counter-offer turn; routing to behavioral, market, and strategy tools.",
            )

        # Fallback: general message without offer
        planned = ["evidence_rag"] if has_question else ["buyer_intelligence", "strategy_agent"]
        return IntentClassification(
            primary_intent=BuyerIntent.GENERAL_INQUIRY,
            secondary_intents=secondary,
            risk_flags=[],
            needs_retrieval=has_question,
            needs_buyer_analysis=not has_question,
            needs_market_analysis=False,
            needs_strategy=not has_question,
            fast_path_accept=False,
            planned_tools=planned,
            rationale="General inquiry turn routed to minimal relevant tools.",
        )
