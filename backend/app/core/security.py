"""Security utilities: Admin API key authentication and secret sanitization."""

import secrets
from typing import Any, Dict, FrozenSet, Optional

from fastapi import Depends, Header, HTTPException, status

from app.core.config import Settings, get_settings

CONFIDENTIAL_SELLER_FIELDS: FrozenSet[str] = frozenset(
    {
        "cost_basis",
        "min_acceptable_price",
        "target_price",
        "sequential_target_price",
        "max_concession_per_turn",
        "allow_bluffing",
        "reserved_quantity",
    }
)

# Fields hidden from buyer-facing payloads (allowed only in developer analytics/traces).
BUYER_HIDDEN_FIELDS: FrozenSet[str] = CONFIDENTIAL_SELLER_FIELDS | frozenset(
    {
        "nash_price",
        "opportunity_cost",
        "est_buyer_wtp",
        "est_buyer_desperation",
        "q_values",
        "q_value",
        "rl_inference",
        "decision_trace",
        "strategic_memory",
        "agent_events",
        "selected_tools",
        "skipped_tools",
        "override_reason",
        "tactical_posture",
        "posture_reason",
        "fallback_reason",
    }
)

PUBLIC_DOC_REF_FIELDS: FrozenSet[str] = frozenset(
    {
        "doc_key",
        "title",
        "section",
        "excerpt",
    }
)


def verify_admin_api_key(provided_key: Optional[str], expected_key: str) -> bool:
    """Perform constant-time verification of the admin API key."""
    if not provided_key or not expected_key:
        return False
    return secrets.compare_digest(provided_key.encode("utf-8"), expected_key.encode("utf-8"))


def require_admin_api_key(
    x_admin_api_key: Optional[str] = Header(default=None, alias="X-Admin-API-Key"),
    settings: Settings = Depends(get_settings),
) -> str:
    """FastAPI dependency enforcing X-Admin-API-Key authentication."""
    if not verify_admin_api_key(x_admin_api_key, settings.ADMIN_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Admin-API-Key header.",
        )
    return x_admin_api_key  # type: ignore[return-value]


def sanitize_public_doc_ref(ref: Dict[str, Any]) -> Dict[str, Any]:
    """Allowlist strictly public product evidence fields for buyer-facing responses."""
    return {
        key: value
        for key, value in ref.items()
        if key in PUBLIC_DOC_REF_FIELDS and value is not None
    }


def buyer_safe_rationale(status_value: str, seller_action: str) -> str:
    """Return a neutral buyer-facing explanation without internal strategy/floor details."""
    if status_value == "ACCEPTED":
        return "Offer accepted and deal terms confirmed."
    if status_value == "FAILED":
        return "Negotiation concluded without an agreement."
    if seller_action == "REJECT":
        return "Current offer could not be accepted. You may submit a revised offer."
    return "Seller responded with a counteroffer based on current listing terms."


def sanitize_seller_secrets(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively remove confidential seller keys before returning data."""
    return _strip_keys(payload, CONFIDENTIAL_SELLER_FIELDS)


def sanitize_buyer_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively remove seller secrets and internal strategy/telemetry keys for buyers."""
    return _strip_keys(payload, BUYER_HIDDEN_FIELDS)


def _strip_keys(payload: Dict[str, Any], forbidden: FrozenSet[str]) -> Dict[str, Any]:
    sanitized: Dict[str, Any] = {}
    for key, value in payload.items():
        if key in forbidden:
            continue
        if isinstance(value, dict):
            sanitized[key] = _strip_keys(value, forbidden)
        elif isinstance(value, list):
            sanitized[key] = [
                _strip_keys(item, forbidden) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            sanitized[key] = value
    return sanitized
