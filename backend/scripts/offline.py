"""Isolated local API for development and browser tests."""

import os
import shutil
import tempfile
from pathlib import Path


def configure(directory: Path) -> None:
    """Call before importing any app modules, including the database engine."""
    source = Path(__file__).resolve().parents[1] / "data/models/graph_snapshot.json"
    snapshot = directory / "graph_snapshot.json"
    if source.exists():
        shutil.copyfile(source, snapshot)
    os.environ.update(
        GRAPH_SNAPSHOT_PATH=str(snapshot.resolve()),
        DATABASE_URL=f"sqlite:///{(directory / 'sessions.db').resolve().as_posix()}",
        APP_ENV="test", LLM_OFFLINE_MODE="true", PREWARM_RAG_MODELS="false",
        HF_HUB_OFFLINE="1", NEO4J_URI="", NEO4J_PASSWORD="", NEO4J_USERNAME="",
        GEMINI_API_KEY="", GROQ_API_KEY="", ADAPTION_API_KEY="",
        ADMIN_API_KEY=os.urandom(32).hex(),
    )


if __name__ == "__main__":
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--developer", action="store_true", help="Prompt for a disposable developer login")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        configure(Path(tmp))
        test_password = os.environ.pop("ARTHA_E2E_PASSWORD", None)
        if test_password or args.developer:
            from app.database.db import init_db
            from scripts.create_developer import prompt, provision
            init_db()
            if args.developer:
                prompt()
            else:
                provision("test-developer", test_password)
        uvicorn.run("app.main:app", host="127.0.0.1", port=8017)
