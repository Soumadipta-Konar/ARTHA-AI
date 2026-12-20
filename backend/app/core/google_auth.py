"""Google Identity Services ID token verification utilities."""

from dataclasses import dataclass
import logging
import time
from typing import Any, Callable, Mapping, Optional

logger = logging.getLogger(__name__)

CANONICAL_GOOGLE_ISSUER = "https://accounts.google.com"
ALLOWED_GOOGLE_ISSUERS = frozenset({"accounts.google.com", CANONICAL_GOOGLE_ISSUER})


class GoogleTokenVerificationError(Exception):
    """Raised when a Google ID token fails signature, claim, or policy validation."""


@dataclass(frozen=True)
class GoogleIdentity:
    """Validated identity claims extracted from a Google ID token."""

    issuer: str
    subject: str
    email: str
    email_verified: bool
    hosted_domain: Optional[str] = None
    display_name: Optional[str] = None


GoogleTokenVerifier = Callable[[str, str], GoogleIdentity]


def validate_google_claims(
    claims: Mapping[str, Any],
    expected_client_id: str,
    *,
    now: Optional[int] = None,
) -> GoogleIdentity:
    """Validate issuer, audience, expiry, subject, and verified email claims."""
    if not expected_client_id or not expected_client_id.strip():
        raise GoogleTokenVerificationError("Google sign-in is not configured.")

    issuer = str(claims.get("iss") or "").strip()
    if issuer not in ALLOWED_GOOGLE_ISSUERS:
        raise GoogleTokenVerificationError("Invalid Google token issuer.")

    audience = claims.get("aud")
    if not isinstance(audience, str) or audience != expected_client_id.strip():
        raise GoogleTokenVerificationError("Invalid Google token audience.")

    exp = claims.get("exp")
    current_ts = int(time.time()) if now is None else int(now)
    if not isinstance(exp, (int, float)) or isinstance(exp, bool) or exp <= current_ts:
        raise GoogleTokenVerificationError("Google token has expired.")

    subject = str(claims.get("sub") or "").strip()
    if not subject or len(subject) > 255:
        raise GoogleTokenVerificationError("Missing Google account subject identifier.")

    raw_email = claims.get("email")
    if not isinstance(raw_email, str) or "@" not in raw_email:
        raise GoogleTokenVerificationError("Google account email is missing or invalid.")
    email = raw_email.strip().lower()
    if len(email) > 320:
        raise GoogleTokenVerificationError("Google account email exceeds maximum length.")

    if claims.get("email_verified") is not True:
        raise GoogleTokenVerificationError("Google account email is not verified.")

    hd_raw = claims.get("hd")
    hosted_domain = hd_raw.strip().lower()[:255] if isinstance(hd_raw, str) and hd_raw.strip() else None

    name_raw = claims.get("name")
    display_name = name_raw.strip()[:255] if isinstance(name_raw, str) and name_raw.strip() else None

    return GoogleIdentity(
        issuer=CANONICAL_GOOGLE_ISSUER,
        subject=subject,
        email=email,
        email_verified=True,
        hosted_domain=hosted_domain,
        display_name=display_name,
    )


def verify_google_id_token(token: str, client_id: str) -> GoogleIdentity:
    """Verify a Google ID token signature & claims using google-auth."""
    cleaned_client_id = (client_id or "").strip().strip('"').strip("'")
    if not cleaned_client_id:
        raise GoogleTokenVerificationError("Google sign-in is not configured.")
    if not token or not token.strip():
        raise GoogleTokenVerificationError("Missing Google ID token.")

    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token as google_id_token

        claims = google_id_token.verify_oauth2_token(
            token.strip(),
            google_requests.Request(),
            cleaned_client_id,
            clock_skew_in_seconds=10,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Google ID token verification rejected (%s)", type(exc).__name__)
        raise GoogleTokenVerificationError("Invalid or expired Google ID token.") from None

    if not isinstance(claims, Mapping):
        raise GoogleTokenVerificationError("Invalid Google ID token payload.")

    return validate_google_claims(claims, cleaned_client_id)
