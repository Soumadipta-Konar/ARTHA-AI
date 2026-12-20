"""One-command bootstrap for local BLACK MARKET AI demo readiness."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database.db import SessionLocal, init_db
from app.services.seed_service import seed_database
from scripts.ingest_documents import run_ingestion
from scripts.ingest_graph import GraphIngestionPipeline


def bootstrap() -> None:
    """Initialize DB, seed catalog, check RL policy, and ingest RAG knowledge."""
    settings = get_settings()
    init_db()

    db = SessionLocal()
    try:
        seeded = seed_database(db)
        print(f"[Bootstrap] Seeded new products: {seeded}")
    finally:
        db.close()

    policy_path = Path(settings.RL_POLICY_PATH)
    if not policy_path.exists():
        print("[Bootstrap] Active policy missing. Using rule fallback.")
    else:
        print(f"[Bootstrap] Using existing trained RL policy: {policy_path}")

    summary = run_ingestion()
    print(
        f"[Bootstrap] RAG ingestion summary: processed={summary.docs_processed}, "
        f"skipped={summary.docs_skipped}, chunks_added={summary.chunks_added}"
    )

    graph_report = GraphIngestionPipeline().ingest(sync_neo4j=True)
    print(
        f"[Bootstrap] Knowledge Graph summary: nodes={graph_report.nodes_total}, "
        f"edges={graph_report.edges_total}, neo4j_synced={graph_report.neo4j_synced}"
    )


if __name__ == "__main__":
    bootstrap()
