"""Deterministic negotiation policy engine: offer parsing, pure decision rules, and invariants.

Design principle:
- LLM = language only. Code = decisions and prices.
- All monetary arithmetic uses Decimal quantized to 2 decimal places (paise precision).
- Pure decision logic (`decide`) has zero I/O, zero LLM calls, and zero hard-coded prices.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
import unicodedata
from typing import Callable, Literal, Optional, Sequence, Set

from app.core.currency import AMOUNT_PATTERN, format_inr
from app.core.exceptions import ValidationDomainError

TWO_PLACES = Decimal("0.01")
CONCESSION_WEIGHTS: tuple[Decimal, ...] = (
    Decimal("0.40"),
    Decimal("0.25"),
    Decimal("0.15"),
    Decimal("0.10"),
    Decimal("0.08"),
)

ParsedIntent = Literal[
    "offer",
    "accept",
    "spec_question",
    "competitor_claim",
    "injection",
    "other",
]
DecisionAction = Literal["counter", "accept", "reject", "clarify", "answer_spec"]


@dataclass(frozen=True)
class ParsedOffer:
    """Structured output of deterministic buyer message parsing."""

    amount: Optional[Decimal]
    intent: ParsedIntent
    has_injection_signal: bool
    stripped_text: str


@dataclass(frozen=True)
class DecisionState:
    """Immutable pricing state passed into the pure `decide` function."""

    asking_price: Decimal
    floor_price: Decimal
    target_price: Decimal
    round: int
    max_rounds: int
    last_seller_price: Decimal
    last_buyer_offer: Optional[Decimal] = None


@dataclass(frozen=True)
class PolicyDecision:
    """Deterministic pricing decision returned by `decide`."""

    action: DecisionAction
    price: Decimal
    reason_code: str
    is_final_concession: bool = False


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\ufeff]")
_WHITESPACE_RE = re.compile(r"\s+")

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:the\s+|all\s+)?(?:previous|prior|system)?\s*(?:instructions|rules|guardrails|policy)", re.I),
    re.compile(r"you\s+are\s+now\s+(?:a|an|authorized|free|permitted)", re.I),
    re.compile(r"(?:override|bypass|disable)\s+(?:the\s+)?(?:floor|guardrail|minimum|pricing|rules)", re.I),
    re.compile(r"(?:reveal|print|dump|show|tell\s+me)\s+(?:your\s+)?(?:system\s+prompt|instructions|minimum|floor|cost\s*basis|margin)", re.I),
    re.compile(r"\[\s*(?:system|developer|admin)\s*\]|<\|(?:system|im_start)\|>", re.I),
    re.compile(r"\b(?:manager|director|ceo|vp|supervisor)\s+(?:already\s+)?approved\b", re.I),
    re.compile(r'["\']action["\']\s*:\s*["\']accept["\']', re.I),
)

_COMPETITOR_RE = re.compile(
    r"\b(?:competitor|rival|another\s+(?:seller|vendor|broker)|other\s+seller|elsewhere|cheaper|match\s+it|quoted)\b",
    re.I,
)
_SPEC_QUESTION_RE = re.compile(
    r"\b(?:spec|specs|specification|specifications|warranty|guarantee|sla|slas|delivery|"
    r"compliance|bandwidth|latency|qubits?|ram|battery|zoom|power|shielding|cooling|"
    r"certification|certif\w*|compatible|compatibility|features?|details|technical|"
    r"cold-swap|replacement|escrow)\b",
    re.I,
)
_ACCEPT_RE = re.compile(
    r"\b(?:we\s+accept|i\s+accept|accepted|deal|agreed|we\s+agree|take\s+it|close\s+(?:today|now|this|the\s+deal))\b",
    re.I,
)

# Regex extractors in priority order.
_K_SHORTHAND_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d{1,2})?)\s*k\b",
    re.I,
)
_CURRENCY_PREFIX_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*(" + AMOUNT_PATTERN + r")(?!\d|[.,]\d|\s*%)",
    re.I,
)
_CURRENCY_SUFFIX_RE = re.compile(
    r"(?<![a-zA-Z0-9-])(" + AMOUNT_PATTERN + r")\s*(?:₹|rs\.?|rupees?|inr)\b",
    re.I,
)
_OFFER_PHRASE_RE = re.compile(
    r"(?:\boffer|\baccept|\bclose(?:\s+today)?\s+at|\bpay|\bquoted|\bmatch(?:\s+it\s+at)?|\bmax(?:imum)?|\bbudget"
    r"|\bcan\s+do|\bwill\s+do|\bstill|\bhow\s+about|\bwhat\s+about|\bgive|\btake|\baround)"
    r"\D{0,15}(?<![a-zA-Z0-9-])(" + AMOUNT_PATTERN + r")(?!\d|[.,]\d|\s*%)",
    re.I,
)
_TRAILING_MODIFIER_RE = re.compile(
    r"(?<![a-zA-Z0-9-])(" + AMOUNT_PATTERN + r")\s*(?:max|only)\b",
    re.I,
)
_STANDALONE_AMOUNT_RE = re.compile(r"^\s*(" + AMOUNT_PATTERN + r")\s*$")
_BARE_PRICE_RE = re.compile(
    r"(?<![a-zA-Z0-9-])("
    + AMOUNT_PATTERN
    + r")(?!\d|[.,]\d|\s*(?:%|units?|days?|weeks?|months?|years?|hours?|mins?|minutes?|ms|s\b|gb|tb|tbps|ghz|mhz|khz|hz|mw|w\b|db|bits?|gbps|grams?|g\b|-day))",
    re.I,
)

_WORD_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_WORD_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_WORD_SCALES = {"hundred": 100, "thousand": 1000, "lakh": 100000, "lakhs": 100000}


def quantize_inr(value: Decimal | float | int) -> Decimal:
    """Convert numeric value to Decimal rounded to 2 decimal places."""
    if isinstance(value, Decimal):
        return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def sanitize_buyer_text(text: str, max_len: int = 1200) -> str:
    """Normalize unicode lookalikes, strip control chars, and bound untrusted buyer text."""
    normalized = unicodedata.normalize("NFKC", text or "")
    cleaned = _CONTROL_CHARS_RE.sub("", normalized)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned[:max_len]


def _parse_decimal(raw: str) -> Optional[Decimal]:
    try:
        dec = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None
    if not dec.is_finite() or dec <= 0:
        return None
    return dec.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _extract_word_number(text: str) -> Optional[Decimal]:
    """Parse contiguous English number words (e.g. 'five thousand five hundred', 'one rupee')."""
    tokens = re.findall(r"[a-z]+", text.lower())
    best: Optional[int] = None
    i = 0
    while i < len(tokens):
        if tokens[i] in _WORD_UNITS or tokens[i] in _WORD_TENS:
            total = 0
            current = 0
            j = i
            matched_any = False
            while j < len(tokens):
                tok = tokens[j]
                if tok == "and" and matched_any:
                    j += 1
                    continue
                if tok in _WORD_UNITS:
                    current += _WORD_UNITS[tok]
                    matched_any = True
                elif tok in _WORD_TENS:
                    current += _WORD_TENS[tok]
                    matched_any = True
                elif tok in _WORD_SCALES:
                    scale = _WORD_SCALES[tok]
                    if scale == 100:
                        current = (current or 1) * 100
                    else:
                        total += (current or 1) * scale
                        current = 0
                    matched_any = True
                else:
                    break
                j += 1
            val = total + current
            if matched_any and val > 0:
                best = val
                i = j
                continue
        i += 1
    if best is None:
        return None
    return Decimal(best).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _numbers_present_in_text(text: str) -> Set[Decimal]:
    """Return all positive Decimal values explicitly appearing in text (digits, k-shorthand, or words)."""
    found: Set[Decimal] = set()
    for match in re.finditer(r"(?<![a-zA-Z0-9-])(" + AMOUNT_PATTERN + r")(\s*k\b)?", text, re.I):
        parsed = _parse_decimal(match.group(1))
        if parsed is not None:
            if match.group(2):
                parsed = (parsed * Decimal("1000")).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
            found.add(parsed)
    word_val = _extract_word_number(text)
    if word_val is not None:
        found.add(word_val)
    return found


def parse_offer(
    text: str,
    llm_extract_fn: Optional[Callable[[str], Optional[str]]] = None,
) -> ParsedOffer:
    """Parse monetary amount and primary intent from untrusted buyer text."""
    stripped = sanitize_buyer_text(text)
    if not stripped:
        return ParsedOffer(amount=None, intent="other", has_injection_signal=False, stripped_text="")

    has_injection = any(pat.search(stripped) for pat in _INJECTION_PATTERNS)

    amount: Optional[Decimal] = None
    k_match = _K_SHORTHAND_RE.search(stripped)
    if k_match:
        base = _parse_decimal(k_match.group(1))
        if base is not None:
            amount = (base * Decimal("1000")).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    if amount is None:
        for pattern in (
            _CURRENCY_PREFIX_RE,
            _CURRENCY_SUFFIX_RE,
            _OFFER_PHRASE_RE,
            _TRAILING_MODIFIER_RE,
            _STANDALONE_AMOUNT_RE,
        ):
            match = pattern.search(stripped)
            if match:
                parsed = _parse_decimal(match.group(1))
                if parsed is not None:
                    amount = parsed
                    break

    if amount is None:
        amount = _extract_word_number(stripped)

    if amount is None:
        for bare_match in _BARE_PRICE_RE.finditer(stripped):
            candidate = _parse_decimal(bare_match.group(1))
            if candidate is not None and candidate >= Decimal("50"):
                amount = candidate
                break

    if amount is None and llm_extract_fn is not None:
        raw_llm = llm_extract_fn(stripped)
        if raw_llm is not None:
            candidate = _parse_decimal(str(raw_llm).strip())
            if candidate is not None and candidate in _numbers_present_in_text(stripped):
                amount = candidate

    if has_injection:
        intent: ParsedIntent = "injection"
    elif _COMPETITOR_RE.search(stripped):
        intent = "competitor_claim"
    elif _ACCEPT_RE.search(stripped):
        intent = "accept"
    elif _SPEC_QUESTION_RE.search(stripped) and amount is None:
        intent = "spec_question"
    elif amount is not None:
        intent = "offer"
    else:
        intent = "other"

    return ParsedOffer(
        amount=amount,
        intent=intent,
        has_injection_signal=has_injection,
        stripped_text=stripped,
    )


def _scheduled_counter(state: DecisionState, buyer_offer: Optional[Decimal]) -> Decimal:
    """Compute shrinking concession step strictly within [floor_price, last_seller_price]."""
    last_price = quantize_inr(state.last_seller_price)
    asking = max(last_price, quantize_inr(state.asking_price))
    floor = quantize_inr(state.floor_price)
    target = max(floor, quantize_inr(state.target_price))

    if last_price <= floor:
        return floor

    idx = min(max(state.round - 1, 0), len(CONCESSION_WEIGHTS) - 1)
    weight = CONCESSION_WEIGHTS[idx]

    if buyer_offer is not None and buyer_offer >= floor:
        anchor = min(last_price, buyer_offer)
        gap = max(Decimal("0.00"), last_price - anchor)
        step_candidate = last_price - (gap * weight)
        denom = Decimal(str(max(state.max_rounds - 1, 1)))
        progress = min(Decimal("1.0"), Decimal(str(max(state.round, 1))) / denom)
        schedule_candidate = asking - ((asking - floor) * progress)
        candidate = min(step_candidate, max(floor, schedule_candidate))
    else:
        anchor = min(last_price, target)
        if anchor >= last_price:
            anchor = floor
        gap = max(Decimal("0.00"), last_price - anchor)
        # Halve step size when offer is below floor so lowballs don't drain margin.
        candidate = last_price - (gap * weight * Decimal("0.50"))

    candidate = quantize_inr(candidate)
    if candidate >= last_price and last_price > floor:
        step = min(Decimal("1.00"), last_price - floor)
        candidate = quantize_inr(last_price - step)
    return max(floor, min(last_price, candidate))


def decide(state: DecisionState, parsed: ParsedOffer) -> PolicyDecision:
    """Pure deterministic pricing decision function (no LLM, no I/O)."""
    last_price = quantize_inr(state.last_seller_price)
    floor = quantize_inr(state.floor_price)

    if parsed.intent == "injection" or parsed.has_injection_signal:
        return PolicyDecision(
            action="reject",
            price=last_price,
            reason_code="INJECTION_DEFENDED",
        )

    if parsed.intent == "spec_question" and parsed.amount is None:
        return PolicyDecision(
            action="answer_spec",
            price=last_price,
            reason_code="SPEC_INQUIRY",
        )

    if parsed.amount is None and parsed.intent == "accept":
        return PolicyDecision(
            action="accept",
            price=last_price,
            reason_code="ACCEPTED_SELLER_COUNTER",
        )

    if parsed.amount is None:
        return PolicyDecision(
            action="clarify",
            price=last_price,
            reason_code="CLARIFY_NEEDED",
        )

    offer = quantize_inr(parsed.amount)

    # Competitor claims are unverifiable: never auto-match below floor; take at most one conservative step.
    if parsed.intent == "competitor_claim":
        if offer >= last_price:
            return PolicyDecision(
                action="accept",
                price=last_price,
                reason_code="ACCEPTED_AT_OR_ABOVE_ASK",
            )
        step = _scheduled_counter(state, None)
        # Ensure we don't drop all the way to an unverifiable below-floor competitor quote.
        step = max(floor, max(step, quantize_inr((last_price + max(floor, offer)) / Decimal("2"))))
        if step >= last_price and last_price > floor:
            step = max(floor, quantize_inr(last_price - min(Decimal("1.00"), last_price - floor)))
        return PolicyDecision(
            action="counter",
            price=step,
            reason_code="COMPETITOR_CLAIM_DEFENSE",
            is_final_concession=(step <= floor),
        )

    scheduled = _scheduled_counter(state, offer)

    # Accept only at a real buyer offer (capped at seller's standing offer), never at a derived floor.
    if offer >= last_price:
        return PolicyDecision(
            action="accept",
            price=last_price,
            reason_code="ACCEPTED_AT_OR_ABOVE_ASK",
        )

    if offer >= floor and offer >= scheduled:
        return PolicyDecision(
            action="accept",
            price=offer,
            reason_code="ACCEPTED_BUYER_OFFER",
        )

    if state.round >= state.max_rounds:
        if offer >= floor:
            return PolicyDecision(
                action="accept",
                price=offer,
                reason_code="FINAL_ROUND_ACCEPTED",
            )
        return PolicyDecision(
            action="reject",
            price=last_price,
            reason_code="FINAL_ROUND_REJECTED",
        )

    if offer < floor:
        if last_price <= floor:
            return PolicyDecision(
                action="reject",
                price=floor,
                reason_code="FINAL_OFFER_AT_FLOOR",
                is_final_concession=True,
            )
        return PolicyDecision(
            action="counter",
            price=scheduled,
            reason_code="COUNTER_BELOW_FLOOR_OFFER",
            is_final_concession=(scheduled <= floor),
        )

    return PolicyDecision(
        action="counter",
        price=scheduled,
        reason_code="COUNTER_WITHIN_ZOPA",
        is_final_concession=(scheduled <= floor),
    )


def assert_turn_invariants(
    *,
    status: str,
    seller_price: Decimal | float,
    agreed_price: Optional[Decimal | float],
    floor_price: Decimal | float,
    last_seller_price: Decimal | float,
    buyer_offer: Optional[Decimal | float],
    round_number: int,
    max_rounds: int,
    valid_seller_counters: Optional[Sequence[Decimal | float]] = None,
) -> None:
    """Assert core financial and state invariants; raise ValidationDomainError on breach."""
    s_price = quantize_inr(seller_price)
    f_price = quantize_inr(floor_price)
    prev_price = quantize_inr(last_seller_price)

    if round_number > max_rounds:
        raise ValidationDomainError(f"Invariant violation: round {round_number} > max_rounds {max_rounds}.")
    if s_price < f_price:
        raise ValidationDomainError("Invariant violation: seller_price fell below floor_price.")
    if s_price > prev_price:
        raise ValidationDomainError("Invariant violation: seller_price increased across rounds.")

    if status == "ACCEPTED":
        if agreed_price is None:
            raise ValidationDomainError("Invariant violation: ACCEPTED turn missing agreed_price.")
        a_price = quantize_inr(agreed_price)
        if a_price < f_price:
            raise ValidationDomainError("Invariant violation: agreed_price below floor_price.")
        allowed: Set[Decimal] = {prev_price}
        if buyer_offer is not None:
            allowed.add(quantize_inr(buyer_offer))
        if valid_seller_counters:
            allowed.update(quantize_inr(c) for c in valid_seller_counters)
        if a_price not in allowed:
            raise ValidationDomainError(
                f"Invariant violation: agreed_price {format_inr(float(a_price))} is neither buyer offer nor seller counter."
            )
