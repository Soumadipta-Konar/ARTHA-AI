"""Provision a new developer on an initialized database. No account upgrades."""

from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.routes.auth import Credentials, create_account
from app.database.db import SessionLocal


def provision(username, password):
    try:
        credentials = Credentials(username=username, password=password)
    except ValidationError:
        raise SystemExit("Use a 3–48 character username and a 15–128 character password.") from None
    with SessionLocal() as db:
        try:
            create_account(db, credentials, role="developer")
            db.commit()
        except HTTPException:
            raise SystemExit("Username unavailable. No changes made.") from None


def prompt():
    from app.core.config import get_settings
    if not get_settings().is_sqlite:
        raise SystemExit("This local provisioning command requires SQLite.")
    name = input("New developer username: ")
    password = getpass("Password: ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords differ.")
    provision(name, password)
    print("Developer account created.")


if __name__ == "__main__":
    prompt()
