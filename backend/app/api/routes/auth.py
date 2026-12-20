"""Buyer registration, sign-in and server-side access checks."""

import hashlib
import secrets
import time
from time import monotonic
from threading import BoundedSemaphore, Lock
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.database.models import Account, LoginSession, SessionOwner

router = APIRouter(prefix="/auth", tags=["Accounts"])
bearer = HTTPBearer(auto_error=False)
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
password_slots = BoundedSemaphore(2)


class AttemptLimit:
    """Bound password work per source in one process, including registrations."""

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
                raise HTTPException(429, "Please wait a minute before trying again.", headers={"Retry-After": "60"})
            self.counts[host] = count + 1


attempt_limit = AttemptLimit()


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{3,48}$")
    password: SecretStr = Field(min_length=15, max_length=128)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login_digest(auth: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    if not auth:
        raise HTTPException(401, "Sign in required.")
    return token_digest(auth.credentials)


def current_account(digest: str = Depends(login_digest), db: Session = Depends(get_db)) -> Account:
    account = db.scalar(select(Account).join(LoginSession).where(
        LoginSession.digest == digest, LoginSession.expires > int(time.time())
    ))
    if account is None:
        raise HTTPException(401, "Sign in required.")
    return account


def developer(account: Account = Depends(current_account)) -> Account:
    if account.role != "developer":
        raise HTTPException(403, "Developer access required.")
    return account


def require_owner(session_id: UUID, account: Account = Depends(current_account),
                  db: Session = Depends(get_db)) -> None:
    owner = db.get(SessionOwner, session_id)
    if owner is None or owner.account_id != account.id:
        raise HTTPException(404, "Negotiation not found.")


def readable(session_id: UUID, account: Account = Depends(current_account),
             db: Session = Depends(get_db)) -> Account:
    if account.role != "developer":
        require_owner(session_id, account, db)
    return account


def create_account(db: Session, credentials: Credentials, *, role: str = "buyer") -> Account:
    account = Account(username=credentials.username.lower(), role=role,
                      password_hash=hasher.hash(credentials.password.get_secret_value()))
    db.add(account)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Username unavailable.") from None
    return account


def issue(db: Session, account: Account) -> dict:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute(delete(LoginSession).where(LoginSession.expires <= now))
    db.add(LoginSession(digest=token_digest(token), account_id=account.id, expires=now + 8 * 3600))
    result = dict(token=token, role=account.role, username=account.username)
    db.commit()
    return result


@router.post("/register", status_code=201, dependencies=[Depends(attempt_limit)])
def register(payload: Credentials, db: Session = Depends(get_db)):
    with password_slots:
        return issue(db, create_account(db, payload))


@router.post("/login", dependencies=[Depends(attempt_limit)])
def login(payload: Credentials, db: Session = Depends(get_db)):
    with password_slots:
        account = db.scalar(select(Account).where(Account.username == payload.username.lower()))
        try:
            hasher.verify(account.password_hash if account else dummy_hash, payload.password.get_secret_value())
        except VerificationError:
            raise HTTPException(401, "Invalid username or password.") from None
        if account is None:
            raise HTTPException(401, "Invalid username or password.")
        return issue(db, account)


@router.post("/logout", status_code=204)
def logout(digest: str = Depends(login_digest), db: Session = Depends(get_db)):
    db.execute(delete(LoginSession).where(LoginSession.digest == digest))
    db.commit()
    return Response(status_code=204)
