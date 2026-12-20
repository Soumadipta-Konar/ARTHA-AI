"""CLI script to build the Knowledge Graph snapshot and sync to Neo4j AuraDB."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.graph.ingestion import DEFAULT_KB_DIR, GraphIngestionPipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest KB into ARTHA AI Knowledge Graph.")
    parser.add_argument("--dir", type=Path, default=DEFAULT_KB_DIR)
    parser.add_argument("--no-neo4j", action="store_true", help="Build local snapshot only.")
    args = parser.parse_args()

    pipeline = GraphIngestionPipeline()
    report = pipeline.ingest(kb_dir=args.dir, sync_neo4j=not args.no_neo4j)
    print(json.dumps(asdict(report), indent=2))


if __name__ == "__main__":
    main()
