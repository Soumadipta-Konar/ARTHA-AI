"""Idempotent helper to add auth external-identity table without altering existing data.

Usage (from backend/ directory, local disposable DB only):
    python -m scripts.migrate_auth_schema

Refuses to run automatically against production unless --confirm-production is passed.
"""

import argparse
from app.core.config import get_settings
from app.database.db import engine
from app.database.models import ExternalIdentity


def migrate(confirm_production: bool = False) -> None:
    settings = get_settings()
    if settings.is_production and not confirm_production:
        raise SystemExit(
            "Refusing to run in production without explicit --confirm-production flag. "
            "Take a verified backup first."
        )
    # Only creates artha_external_identities if absent; preserves all existing rows.
    ExternalIdentity.__table__.create(bind=engine, checkfirst=True)
    print(f"Auth schema ready (dialect={engine.dialect.name}).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create artha_external_identities table if missing.")
    parser.add_argument("--confirm-production", action="store_true")
    args = parser.parse_args()
    migrate(confirm_production=args.confirm_production)


if __name__ == "__main__":
    main()
