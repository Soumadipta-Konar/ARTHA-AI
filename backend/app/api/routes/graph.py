"""Public Knowledge Graph exploration and status routes (secret-isolated)."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_graph_client
from app.api.routes.auth import developer
from app.graph.client import Neo4jGraphClient

router = APIRouter(
    prefix="/graph",
    tags=["Knowledge Graph"],
    dependencies=[Depends(developer)],
)


@router.get("/health")
def graph_health(
    graph_client: Neo4jGraphClient = Depends(get_graph_client),
) -> Dict[str, Any]:
    """Return real Neo4j AuraDB connectivity and fallback status (developer only)."""
    return graph_client.health_status()


@router.get("/subgraph")
def get_public_subgraph(
    limit: int = Query(default=80, ge=10, le=200),
    graph_client: Neo4jGraphClient = Depends(get_graph_client),
) -> Dict[str, Any]:
    """Return sanitized Knowledge Graph nodes and edges for developer explorer."""
    return graph_client.get_public_explorer_subgraph(limit=limit)
