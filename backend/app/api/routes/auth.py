"""Account registration, password/Google sign-in, dynamic role checks, and session lifecycle."""

import hashlib
import secrets
import time
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Optional
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.google_auth import (
    CANONICAL_GOOGLE_ISSUER,
    GoogleIdentity,
    GoogleTokenVerificationError,
    GoogleTokenVerifier,
    verify_google_id_token,
)
from app.database.db import get_db
from app.database.models import Account, ExternalIdentity, LoginSession, SessionOwner

router = APIRouter(prefix="/auth", tags=["Accounts"])
bearer = HTTPBearer(auto_error=False)
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
password_slots = BoundedSemaphore(2)
GOOGLE_ONLY_PASSWORD_PREFIX = "!google:"


class AttemptLimit:
    """Bound auth work per source in one process, including registrations and Google logins."""

    def __init__(self):
        self.lock = Lock()
        self.window = 0
        self.counts: dict[str, int] = {}

    def __call__(self, request: Request):
        host = request.client.host if request.client else "unknown"
        with self.lock:
            window = int(monotonic() // 60)
            if window != self.window:
                self.window = window
                self.counts.clear()
            count = self.counts.get(host, 0)
            if count >= 20 or (not count and len(self.counts) >= 4096):
                raise HTTPException(
                    429,
                    "Please wait a minute before trying again.",
                    headers={"Retry-After": "60"},
                )
            self.counts[host] = count + 1


attempt_limit = AttemptLimit()


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{3,48}$")
    password: SecretStr = Field(min_length=15, max_length=128)


class GoogleAuthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential: SecretStr = Field(min_length=20, max_length=8192)


def get_google_verifier() -> GoogleTokenVerifier:
    """Injectable Google ID token verifier (overridden with mocks in automated tests)."""
    return verify_google_id_token


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login_digest(auth: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    if not auth:
        raise HTTPException(401, "Sign in required.")
    return token_digest(auth.credentials)


def current_account(digest: str = Depends(login_digest), db: Session = Depends(get_db)) -> Account:
    account = db.scalar(
        select(Account).join(LoginSession).where(
            LoginSession.digest == digest,
            LoginSession.expires > int(time.time()),
        )
    )
    if account is None:
        raise HTTPException(401, "Sign in required.")
    return account


def _google_identity_for_account(db: Session, account_id: UUID) -> Optional[ExternalIdentity]:
    return db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.account_id == account_id,
            ExternalIdentity.provider == "google",
        )
    )


def compute_effective_role(
    db: Session,
    account: Account,
    settings: Optional[Settings] = None,
) -> str:
    """Compute server-authoritative role on every request (never trust client or stale sessions).

    Rules:
    - Google-linked accounts get 'developer' ONLY when email is verified, issued by canonical
      Google issuer, and exact-matches DEVELOPER_EMAIL_WHITELIST (empty whitelist denies all).
    - Password-only accounts CANNOT obtain 'developer' privileges in production.
    - Non-production local/test password developers remain usable for offline tooling & tests.
    - 'business' is only honored if explicitly assigned in DB by a trusted admin mechanism.
    """
    cfg = settings or get_settings()
    google_identity = _google_identity_for_account(db, account.id)

    if google_identity is not None:
        normalized_email = (google_identity.email or "").strip().lower()
        whitelist = cfg.developer_email_whitelist_set
        if (
            google_identity.email_verified is True
            and google_identity.issuer == CANONICAL_GOOGLE_ISSUER
            and bool(whitelist)
            and normalized_email in whitelist
        ):
            return "developer"
        if account.role == "business":
            return "business"
        return "buyer"

    if account.role == "business":
        return "business"
    if account.role == "developer" and not cfg.is_production:
        return "developer"
    return "buyer"


def is_effective_developer(
    db: Session,
    account: Account,
    settings: Optional[Settings] = None,
) -> bool:
    """Return True iff the account currently holds verified developer authorization."""
    return compute_effective_role(db, account, settings) == "developer"


def developer(
    account: Account = Depends(current_account),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Account:
    if not is_effective_developer(db, account, settings):
        raise HTTPException(403, "Developer access required.")
    return account


def require_owner(
    session_id: UUID,
    account: Account = Depends(current_account),
    db: Session = Depends(get_db),
) -> None:
    owner = db.get(SessionOwner, session_id)
    if owner is None or owner.account_id != account.id:
        raise HTTPException(404, "Negotiation not found.")


def readable(
    session_id: UUID,
    account: Account = Depends(current_account),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Account:
    if not is_effective_developer(db, account, settings):
        require_owner(session_id, account, db)
    return account


def create_account(db: Session, credentials: Credentials, *, role: str = "buyer") -> Account:
    account = Account(
        username=credentials.username.lower(),
        role=role,
        password_hash=hasher.hash(credentials.password.get_secret_value()),
    )
    db.add(account)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Username unavailable.") from None
    return account


def _generate_google_username(identity: GoogleIdentity) -> str:
    """Derive a collision-resistant, policy-compliant internal handle for a Google-only account."""
    digest = hashlib.sha256(f"{identity.issuer}:{identity.subject}".encode("utf-8")).hexdigest()[:16]
    return f"g_{digest}"


def _serialize_account(
    db: Session,
    account: Account,
    settings: Settings,
    *,
    session_expires_at: Optional[int] = None,
) -> dict:
    google_identity = _google_identity_for_account(db, account.id)
    role = compute_effective_role(db, account, settings)
    payload = {
        "id": str(account.id),
        "username": account.username,
        "role": role,
        "auth_provider": "google" if google_identity is not None else "password",
        "email": google_identity.email if google_identity is not None else None,
        "email_verified": bool(google_identity.email_verified) if google_identity is not None else False,
        "display_name": google_identity.display_name if google_identity is not None else None,
    }
    if session_expires_at is not None:
        payload["session_expires_at"] = session_expires_at
    return payload


def issue(db: Session, account: Account, settings: Optional[Settings] = None) -> dict:
    cfg = settings or get_settings()
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    expires = now + 8 * 3600
    db.execute(delete(LoginSession).where(LoginSession.expires <= now))
    db.add(LoginSession(digest=token_digest(token), account_id=account.id, expires=expires))
    account_info = _serialize_account(db, account, cfg, session_expires_at=expires)
    result = {"token": token, **account_info}
    db.commit()
    return result


@router.post("/register", status_code=201, dependencies=[Depends(attempt_limit)])
def register(
    payload: Credentials,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    with password_slots:
        return issue(db, create_account(db, payload, role="buyer"), settings)


@router.post("/login", dependencies=[Depends(attempt_limit)])
def login(
    payload: Credentials,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    with password_slots:
        account = db.scalar(select(Account).where(Account.username == payload.username.lower()))
        stored_hash = account.password_hash if account is not None else ""
        is_google_only = stored_hash.startswith(GOOGLE_ONLY_PASSWORD_PREFIX)
        verify_target = dummy_hash if (account is None or is_google_only or not stored_hash) else stored_hash
        try:
            hasher.verify(verify_target, payload.password.get_secret_value())
        except (VerificationError, InvalidHashError):
            raise HTTPException(401, "Invalid username or password.") from None
        if account is None or is_google_only or not stored_hash:
            raise HTTPException(401, "Invalid username or password.")
        return issue(db, account, settings)


@router.post("/google", dependencies=[Depends(attempt_limit)])
def google_sign_in(
    payload: GoogleAuthRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    verifier: GoogleTokenVerifier = Depends(get_google_verifier),
):
    """Verify a Google ID token and issue an opaque ARTHA session (no insecure auto-linking)."""
    client_id = settings.GOOGLE_CLIENT_ID.strip()
    if not client_id:
        raise HTTPException(503, "Google sign-in is not configured on this server.")

    try:
        identity = verifier(payload.credential.get_secret_value(), client_id)
    except GoogleTokenVerificationError as exc:
        raise HTTPException(401, str(exc)) from None

    # Always resolve accounts by canonical (issuer, subject), never by email or username.
    ext = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.issuer == identity.issuer,
            ExternalIdentity.subject == identity.subject,
        )
    )
    if ext is not None:
        ext.email = identity.email
        ext.email_verified = identity.email_verified
        ext.hosted_domain = identity.hosted_domain
        ext.display_name = identity.display_name
        account = db.get(Account, ext.account_id)
        if account is None:
            raise HTTPException(401, "Linked account is no longer available.")
        return issue(db, account, settings)

    # Prevent insecure automatic linking to existing accounts sharing this email.
    email_collision = db.scalar(
        select(ExternalIdentity).where(ExternalIdentity.email == identity.email)
    )
    username_collision = db.scalar(
        select(Account).where(Account.username == identity.email[:48])
    )
    if email_collision is not None or username_collision is not None:
        raise HTTPException(
            409,
            "An account with this email already exists. Automatic account linking is disabled.",
        )

    username = _generate_google_username(identity)
    account = Account(
        username=username,
        role="buyer",  # Developer privileges are computed dynamically from whitelist, never stored here.
        password_hash=f"{GOOGLE_ONLY_PASSWORD_PREFIX}{secrets.token_hex(16)}",
    )
    db.add(account)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unable to create Google-linked account. Please retry.") from None

    db.add(
        ExternalIdentity(
            account_id=account.id,
            provider="google",
            issuer=identity.issuer,
            subject=identity.subject,
            email=identity.email,
            email_verified=identity.email_verified,
            hosted_domain=identity.hosted_domain,
            display_name=identity.display_name,
        )
    )
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Identity already linked. Please sign in again.") from None

    return issue(db, account, settings)


@router.get("/me")
def get_me(
    digest: str = Depends(login_digest),
    account: Account = Depends(current_account),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Return the authenticated account summary and current server-computed role."""
    session = db.get(LoginSession, digest)
    if session is None or session.expires <= int(time.time()):
        raise HTTPException(401, "Sign in required.")
    return _serialize_account(db, account, settings, session_expires_at=session.expires)


@router.post("/logout", status_code=204)
def logout(digest: str = Depends(login_digest), db: Session = Depends(get_db)):
    db.execute(delete(LoginSession).where(LoginSession.digest == digest))
    db.commit()
    return Response(status_code=204)
