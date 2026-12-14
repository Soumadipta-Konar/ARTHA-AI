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


def sanitize_seller_secrets(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively remove confidential seller keys before returning buyer-facing data."""
    sanitized: Dict[str, Any] = {}
    for key, value in payload.items():
        if key in CONFIDENTIAL_SELLER_FIELDS:
            continue
        if isinstance(value, dict):
            sanitized[key] = sanitize_seller_secrets(value)
        elif isinstance(value, list):
            sanitized[key] = [
                sanitize_seller_secrets(item) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            sanitized[key] = value
    return sanitized
