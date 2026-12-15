"""Pydantic schemas for administrative endpoints."""

from typing import Optional

from pydantic import BaseModel


class RagIngestRequest(BaseModel):
    """Optional parameters for admin Hybrid RAG ingestion."""

    rebuild: bool = False
    directory: Optional[str] = None


class RagIngestResponse(BaseModel):
    """Summary returned after an admin RAG ingestion or rebuild run."""

    rebuild: bool
    docs_processed: int
    docs_skipped: int
    chunks_added: int
    chunks_skipped: int
    total_chunks_in_store: int


class GraphIngestResponse(BaseModel):
    """Summary returned after building and optionally syncing Knowledge Graph."""

    documents_loaded: int
    nodes_total: int
    edges_total: int
    rejected_candidates_count: int
    neo4j_synced: bool
    neo4j_sync_details: dict = {}
