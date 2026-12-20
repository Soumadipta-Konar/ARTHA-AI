"""Shared Pytest fixtures for BLACK MARKET AI backend tests."""

from pathlib import Path
from typing import Generator

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from tempfile import TemporaryDirectory
from scripts.offline import configure

_isolated = TemporaryDirectory(ignore_cleanup_errors=True)
configure(Path(_isolated.name))

from app.database.db import build_engine, init_db


@pytest.fixture()
def db_engine(tmp_path: Path) -> Generator[Engine, None, None]:
    """Provide an isolated temporary SQLite engine with schema initialized."""
    db_file = tmp_path / "test_black_market.db"
    eng = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(eng)
    try:
        yield eng
    finally:
        eng.dispose()


@pytest.fixture()
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy session bound to the temporary test DB."""
    SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=db_engine, class_=Session)
    session = SessionTesting()
    try:
        yield session
    finally:
        session.close()
