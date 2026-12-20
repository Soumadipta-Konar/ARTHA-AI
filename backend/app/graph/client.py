"""Neo4j AuraDB driver wrapper and explicit local graph fallback index."""

import copy
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import networkx as nx

from app.core.cache import TTLCache
from app.core.config import get_settings
from app.core.logging import get_logger
from app.graph.cypher_queries import (
    QUERY_PRODUCT_SUBGRAPH,
    QUERY_PUBLIC_GRAPH_EXPLORER,
    validate_safe_cypher,
)
from app.graph.ontology import (
    CONFIDENTIAL_NODE_LABELS,
    KnowledgeGraphSnapshot,
    NodeLabel,
    RelationshipType,
)

logger = get_logger(__name__)

PUBLIC_EXPLORER_RELS = frozenset(
    {
        RelationshipType.BELONGS_TO.value,
        RelationshipType.HAS_FEATURE.value,
        RelationshipType.HAS_SPECIFICATION.value,
        RelationshipType.HAS_WARRANTY.value,
        RelationshipType.COMPETES_WITH.value,
        RelationshipType.PAIRS_WITH.value,
        RelationshipType.AFFECTS.value,
        RelationshipType.SUPPORTS.value,
    }
)


class LocalGraphIndex:
    """Explicit in-memory NetworkX fallback graph loaded from verified KnowledgeGraphSnapshot."""

    def __init__(self, snapshot: Optional[KnowledgeGraphSnapshot] = None) -> None:
        self.graph = nx.MultiDiGraph()
        self.snapshot = snapshot
        if snapshot is not None:
            self.load_snapshot(snapshot)

    @classmethod
    def from_snapshot_file(cls, path: Path) -> "LocalGraphIndex":
        if not path.exists():
            return cls(snapshot=None)
        raw = path.read_text(encoding="utf-8")
        snapshot = KnowledgeGraphSnapshot.model_validate_json(raw)
        return cls(snapshot=snapshot)

    def load_snapshot(self, snapshot: KnowledgeGraphSnapshot) -> None:
        self.snapshot = snapshot
        g = nx.MultiDiGraph()
        for node in snapshot.nodes:
            g.add_node(
                node.node_id,
                label=node.label.value,
                name=node.name,
                properties=dict(node.properties),
                provenance_type=node.provenance_type.value,
                evidence_id=node.evidence_id,
                doc_key=node.doc_key,
                doc_version=node.doc_version,
                is_confidential=node.is_confidential,
            )
        for edge in snapshot.edges:
            g.add_edge(
                edge.source_id,
                edge.target_id,
                key=edge.edge_id,
                edge_id=edge.edge_id,
                rel_type=edge.rel_type.value,
                properties=dict(edge.properties),
                provenance_type=edge.provenance_type.value,
                evidence_id=edge.evidence_id,
                doc_key=edge.doc_key,
                doc_version=edge.doc_version,
                is_confidential=edge.is_confidential,
            )
        self.graph = g

    def query_product_neighborhood(
        self,
        *,
        skus: Sequence[str],
        max_hops: int = 2,
        limit: int = 25,
        include_confidential: bool = False,
    ) -> Dict[str, Any]:
        """Bounded 1-2 hop neighborhood traversal over public verified entities."""
        hops = max(1, min(2, max_hops))
        matched_products: List[str] = []
        for nid, data in self.graph.nodes(data=True):
            if data.get("label") == NodeLabel.PRODUCT.value:
                sku = str(data.get("properties", {}).get("sku", "")).upper()
                if sku in {s.upper() for s in skus}:
                    matched_products.append(nid)

        if not matched_products:
            return {"facts": [], "evidence_chunk_ids": [], "related_skus": []}

        facts: List[Dict[str, Any]] = []
        evidence_chunk_ids: List[str] = []
        related_skus: Set[str] = set()
        visited_edges: Set[str] = set()

        frontier: List[Tuple[str, int]] = [(pid, 0) for pid in matched_products]
        seen_nodes: Set[str] = set(matched_products)

        while frontier and len(facts) < limit:
            curr_id, depth = frontier.pop(0)
            if depth >= hops:
                continue

            # Traverse outgoing and incoming verified edges up to bounded hop depth.
            incident = list(self.graph.out_edges(curr_id, keys=True, data=True)) + [
                (u, v, k, d) for u, v, k, d in self.graph.in_edges(curr_id, keys=True, data=True)
            ]
            for u, v, edge_key, edata in incident:
                if edge_key in visited_edges:
                    continue
                if not include_confidential and edata.get("is_confidential"):
                    continue

                other_id = v if u == curr_id else u
                other_node = self.graph.nodes.get(other_id)
                curr_node = self.graph.nodes.get(curr_id)
                if not other_node or not curr_node:
                    continue

                if not include_confidential:
                    if other_node.get("is_confidential"):
                        continue
                    if other_node.get("label") in {lbl.value for lbl in CONFIDENTIAL_NODE_LABELS}:
                        continue

                visited_edges.add(edge_key)
                rel_type = edata.get("rel_type", "")

                if other_node.get("label") == NodeLabel.EVIDENCE_CHUNK.value:
                    cid = other_node.get("properties", {}).get("chunk_id")
                    if cid and cid not in evidence_chunk_ids:
                        evidence_chunk_ids.append(str(cid))

                if other_node.get("label") == NodeLabel.PRODUCT.value:
                    osku = other_node.get("properties", {}).get("sku")
                    if osku:
                        related_skus.add(str(osku))

                facts.append(
                    {
                        "source_id": u,
                        "source_name": self.graph.nodes[u].get("name"),
                        "source_label": self.graph.nodes[u].get("label"),
                        "rel_type": rel_type,
                        "target_id": v,
                        "target_name": self.graph.nodes[v].get("name"),
                        "target_label": self.graph.nodes[v].get("label"),
                        "target_props": self.graph.nodes[v].get("properties", {}),
                        "provenance_type": edata.get("provenance_type"),
                        "evidence_id": edata.get("evidence_id"),
                        "doc_key": edata.get("doc_key"),
                        "hop": depth + 1,
                    }
                )
                if other_id not in seen_nodes and depth + 1 < hops:
                    seen_nodes.add(other_id)
                    frontier.append((other_id, depth + 1))

                if len(facts) >= limit:
                    break

        return {
            "facts": facts[:limit],
            "evidence_chunk_ids": evidence_chunk_ids,
            "related_skus": sorted(related_skus),
        }

    def get_public_subgraph(self, *, limit: int = 80) -> Dict[str, Any]:
        """Return sanitized nodes and edges for visualization/exploration."""
        nodes: Dict[str, Dict[str, Any]] = {}
        edges: List[Dict[str, Any]] = []
        for u, v, _k, edata in self.graph.edges(keys=True, data=True):
            if edata.get("is_confidential"):
                continue
            unode = self.graph.nodes[u]
            vnode = self.graph.nodes[v]
            if unode.get("is_confidential") or vnode.get("is_confidential"):
                continue
            if unode.get("label") in {lbl.value for lbl in CONFIDENTIAL_NODE_LABELS}:
                continue
            if vnode.get("label") in {lbl.value for lbl in CONFIDENTIAL_NODE_LABELS}:
                continue
            if edata.get("rel_type") not in PUBLIC_EXPLORER_RELS:
                continue
            nodes[u] = {
                "id": u,
                "label": unode.get("label"),
                "name": unode.get("name"),
                "provenance_type": unode.get("provenance_type"),
                "properties": unode.get("properties", {}),
            }
            nodes[v] = {
                "id": v,
                "label": vnode.get("label"),
                "name": vnode.get("name"),
                "provenance_type": vnode.get("provenance_type"),
                "properties": vnode.get("properties", {}),
            }
            edges.append(
                {
                    "id": edata.get("edge_id"),
                    "source": u,
                    "target": v,
                    "rel_type": edata.get("rel_type"),
                    "provenance_type": edata.get("provenance_type"),
                    "evidence_id": edata.get("evidence_id"),
                }
            )
            if len(edges) >= limit:
                break
        return {"nodes": list(nodes.values()), "edges": edges}


class Neo4jGraphClient:
    """Managed Neo4j AuraDB client with safe parameterized Cypher and explicit fallback."""

    def __init__(
        self,
        *,
        uri: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        database: Optional[str] = None,
        snapshot_path: Optional[Path] = None,
        driver: Optional[Any] = None,
    ) -> None:
        settings = get_settings()
        self.uri = uri if uri is not None else settings.NEO4J_URI
        self.username = username if username is not None else settings.NEO4J_USERNAME
        self.password = password if password is not None else settings.NEO4J_PASSWORD
        self.database = database if database is not None else settings.NEO4J_DATABASE
        self.query_timeout = settings.GRAPH_QUERY_TIMEOUT_SECONDS
        self.snapshot_path = snapshot_path or Path(settings.GRAPH_SNAPSHOT_PATH)
        self._driver = driver
        self._lock = Lock()
        self._local_fallback: Optional[LocalGraphIndex] = None
        self._neighborhood_cache: TTLCache[Dict[str, Any]] = TTLCache(
            max_entries=128,
            ttl_seconds=300.0,
        )
        self._subgraph_cache: TTLCache[Dict[str, Any]] = TTLCache(
            max_entries=16,
            ttl_seconds=300.0,
        )

    def clear_cache(self) -> None:
        """Invalidate cached Neo4j / fallback graph query results."""
        self._neighborhood_cache.clear()
        self._subgraph_cache.clear()

    @property
    def is_configured(self) -> bool:
        return bool(self.uri and self.password)

    def _get_driver(self):
        if self._driver is not None:
            return self._driver
        if not self.is_configured:
            return None
        with self._lock:
            if self._driver is None and self.is_configured:
                from neo4j import GraphDatabase

                is_remote = any(tok in self.uri for tok in ("neo4j+s", "aura", "databases.neo4j.io"))
                conn_timeout = 5.0 if is_remote else 2.0
                self._driver = GraphDatabase.driver(
                    self.uri,
                    auth=(self.username, self.password),
                    connection_timeout=conn_timeout,
                    max_connection_lifetime=300,
                )
        return self._driver

    def get_local_fallback(self) -> LocalGraphIndex:
        if self._local_fallback is None:
            self._local_fallback = LocalGraphIndex.from_snapshot_file(self.snapshot_path)
        return self._local_fallback

    def reload_local_fallback(self, snapshot: Optional[KnowledgeGraphSnapshot] = None) -> None:
        if snapshot is not None:
            self._local_fallback = LocalGraphIndex(snapshot=snapshot)
        else:
            self._local_fallback = LocalGraphIndex.from_snapshot_file(self.snapshot_path)

    def health_status(self) -> Dict[str, Any]:
        """Check real Neo4j connectivity without misrepresenting fallback as live Neo4j."""
        if not self.is_configured:
            local = self.get_local_fallback()
            return {
                "neo4j_configured": False,
                "neo4j_connected": False,
                "graph_backend": (
                    "local_graph_fallback" if local.graph.number_of_nodes() > 0 else "uninitialized"
                ),
                "local_nodes_count": local.graph.number_of_nodes(),
                "local_edges_count": local.graph.number_of_edges(),
            }

        try:
            driver = self._get_driver()
            driver.verify_connectivity()
            return {
                "neo4j_configured": True,
                "neo4j_connected": True,
                "graph_backend": "neo4j_auradb",
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("Neo4j connectivity check failed: %s", exc)
            local = self.get_local_fallback()
            return {
                "neo4j_configured": True,
                "neo4j_connected": False,
                "graph_backend": (
                    "local_graph_fallback" if local.graph.number_of_nodes() > 0 else "unavailable"
                ),
                "error": str(exc),
                "local_nodes_count": local.graph.number_of_nodes(),
            }

    def execute_read(
        self, cypher: str, parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Execute a validated read-only parameterized Cypher query against Neo4j."""
        validate_safe_cypher(cypher)
        driver = self._get_driver()
        if driver is None:
            raise ConnectionError("Neo4j driver is not configured.")

        import neo4j

        params = dict(parameters or {})
        with driver.session(
            database=self.database, default_access_mode=neo4j.READ_ACCESS
        ) as session:
            result = session.run(cypher, params, timeout=self.query_timeout)
            return [dict(record) for record in result]

    def upsert_snapshot(self, snapshot: KnowledgeGraphSnapshot) -> Dict[str, int]:
        """Idempotently upsert verified nodes and relationships into Neo4j AuraDB."""
        driver = self._get_driver()
        if driver is None:
            raise ConnectionError("Neo4j driver is not configured; cannot upsert to AuraDB.")

        nodes_by_label: Dict[str, List[Dict[str, Any]]] = {}
        for n in snapshot.nodes:
            payload = {
                "node_id": n.node_id,
                "name": n.name,
                "provenance_type": n.provenance_type.value,
                "evidence_id": n.evidence_id,
                "doc_key": n.doc_key,
                "doc_version": n.doc_version,
                "is_confidential": n.is_confidential,
                **n.properties,
            }
            nodes_by_label.setdefault(n.label.value, []).append(payload)

        edges_by_type: Dict[str, List[Dict[str, Any]]] = {}
        for e in snapshot.edges:
            edges_by_type.setdefault(e.rel_type.value, []).append(
                {
                    "edge_id": e.edge_id,
                    "source_id": e.source_id,
                    "target_id": e.target_id,
                    "provenance_type": e.provenance_type.value,
                    "evidence_id": e.evidence_id,
                    "doc_key": e.doc_key,
                    "doc_version": e.doc_version,
                    "is_confidential": e.is_confidential,
                    "props": e.properties,
                }
            )

        upserted_nodes = 0
        upserted_edges = 0
        self.clear_cache()
        with driver.session(database=self.database) as session:
            for label_name, rows in nodes_by_label.items():
                # Label name is strictly from NodeLabel Enum (never user input).
                NodeLabel(label_name)
                cypher_node = (
                    f"UNWIND $rows AS row "
                    f"MERGE (n:{label_name} {{node_id: row.node_id}}) "
                    f"SET n += row"
                )
                session.execute_write(lambda tx, q=cypher_node, r=rows: tx.run(q, rows=r).consume())
                upserted_nodes += len(rows)

            for rel_name, rows in edges_by_type.items():
                RelationshipType(rel_name)
                cypher_edge = (
                    f"UNWIND $rows AS row "
                    f"MATCH (s {{node_id: row.source_id}}), (t {{node_id: row.target_id}}) "
                    f"MERGE (s)-[r:{rel_name} {{edge_id: row.edge_id}}]->(t) "
                    f"SET r.provenance_type = row.provenance_type, "
                    f"r.evidence_id = row.evidence_id, "
                    f"r.doc_key = row.doc_key, "
                    f"r.doc_version = row.doc_version, "
                    f"r.is_confidential = row.is_confidential, "
                    f"r += row.props"
                )
                session.execute_write(lambda tx, q=cypher_edge, r=rows: tx.run(q, rows=r).consume())
                upserted_edges += len(rows)

        return {"nodes_upserted": upserted_nodes, "edges_upserted": upserted_edges}

    def query_product_neighborhood(
        self,
        *,
        skus: Sequence[str],
        max_hops: int = 2,
        limit: int = 25,
    ) -> Dict[str, Any]:
        """Query product neighborhood via Neo4j AuraDB if connected, else explicit local fallback."""
        clean_skus = [s.upper() for s in skus if s]
        if not clean_skus:
            return {
                "facts": [],
                "evidence_chunk_ids": [],
                "related_skus": [],
                "graph_backend": "none",
                "neo4j_connected": False,
            }

        cache_key = (tuple(sorted(clean_skus)), max_hops, limit, self.is_configured)
        cached = self._neighborhood_cache.get(cache_key)
        if cached is not None:
            return copy.deepcopy(cached)

        if self.is_configured:
            try:
                rows = self.execute_read(
                    QUERY_PRODUCT_SUBGRAPH,
                    {"skus": clean_skus, "limit": min(limit, 50)},
                )
                facts: List[Dict[str, Any]] = []
                evidence_chunk_ids: List[str] = []
                related_skus: Set[str] = set()
                for row in rows:
                    nlabels = row.get("neighbor_labels") or []
                    nlabel = nlabels[0] if nlabels else "Entity"
                    if row.get("neighbor_id") and row.get("rel_type"):
                        facts.append(
                            {
                                "source_id": row.get("product_node_id"),
                                "source_name": row.get("product_name"),
                                "source_label": "Product",
                                "rel_type": row.get("rel_type"),
                                "target_id": row.get("neighbor_id"),
                                "target_name": row.get("neighbor_name"),
                                "target_label": nlabel,
                                "target_props": row.get("neighbor_props") or {},
                                "provenance_type": row.get("rel_provenance"),
                                "evidence_id": row.get("rel_evidence_id"),
                                "hop": 1,
                            }
                        )
                    if nlabel == "Product":
                        rsku = (row.get("neighbor_props") or {}).get("sku")
                        if rsku:
                            related_skus.add(str(rsku))
                    if row.get("market_node_id"):
                        facts.append(
                            {
                                "source_id": row.get("market_node_id"),
                                "source_name": row.get("market_name"),
                                "source_label": "MarketCondition",
                                "rel_type": "AFFECTS",
                                "target_id": row.get("product_node_id"),
                                "target_name": row.get("product_name"),
                                "target_label": "Product",
                                "target_props": row.get("market_props") or {},
                                "provenance_type": "simulated_relationship",
                                "hop": 1,
                            }
                        )
                    ev_cid = row.get("evidence_chunk_id")
                    if ev_cid and ev_cid not in evidence_chunk_ids:
                        evidence_chunk_ids.append(str(ev_cid))

                res_payload = {
                    "facts": facts[:limit],
                    "evidence_chunk_ids": evidence_chunk_ids,
                    "related_skus": sorted(related_skus),
                    "graph_backend": "neo4j_auradb",
                    "neo4j_connected": True,
                }
                self._neighborhood_cache.set(cache_key, copy.deepcopy(res_payload))
                return res_payload
            except Exception as exc:  # noqa: BLE001
                logger.warning("Neo4j runtime query failed (%s); degrading to local fallback.", exc)

        local = self.get_local_fallback()
        if local.graph.number_of_nodes() == 0:
            return {
                "facts": [],
                "evidence_chunk_ids": [],
                "related_skus": [],
                "graph_backend": "unavailable",
                "neo4j_connected": False,
            }
        res = local.query_product_neighborhood(skus=clean_skus, max_hops=max_hops, limit=limit)
        res["graph_backend"] = "local_graph_fallback"
        res["neo4j_connected"] = False
        self._neighborhood_cache.set(cache_key, copy.deepcopy(res))
        return res

    def get_public_explorer_subgraph(self, *, limit: int = 80) -> Dict[str, Any]:
        """Return public subgraph from Neo4j if connected, else local snapshot fallback (cached)."""
        cache_key = (limit, self.is_configured)
        cached = self._subgraph_cache.get(cache_key)
        if cached is not None:
            return copy.deepcopy(cached)

        if self.is_configured:
            try:
                rows = self.execute_read(QUERY_PUBLIC_GRAPH_EXPLORER, {"limit": limit})
                nodes: Dict[str, Dict[str, Any]] = {}
                edges: List[Dict[str, Any]] = []
                for idx, row in enumerate(rows):
                    sid = str(row["source_id"])
                    tid = str(row["target_id"])
                    nodes[sid] = {
                        "id": sid,
                        "label": row.get("source_label"),
                        "name": row.get("source_name"),
                        "provenance_type": (row.get("source_props") or {}).get("provenance_type"),
                        "properties": row.get("source_props") or {},
                    }
                    nodes[tid] = {
                        "id": tid,
                        "label": row.get("target_label"),
                        "name": row.get("target_name"),
                        "provenance_type": (row.get("target_props") or {}).get("provenance_type"),
                        "properties": row.get("target_props") or {},
                    }
                    edges.append(
                        {
                            "id": f"neo4j-edge-{idx}",
                            "source": sid,
                            "target": tid,
                            "rel_type": row.get("rel_type"),
                            "provenance_type": row.get("rel_provenance"),
                        }
                    )
                sub_payload = {
                    "nodes": list(nodes.values()),
                    "edges": edges,
                    "graph_backend": "neo4j_auradb",
                    "neo4j_connected": True,
                }
                self._subgraph_cache.set(cache_key, copy.deepcopy(sub_payload))
                return sub_payload
            except Exception as exc:  # noqa: BLE001
                logger.warning("Neo4j explorer query failed (%s); falling back to local graph.", exc)

        local = self.get_local_fallback()
        sub = local.get_public_subgraph(limit=limit)
        sub["graph_backend"] = (
            "local_graph_fallback" if local.graph.number_of_nodes() > 0 else "unavailable"
        )
        sub["neo4j_connected"] = False
        if sub["graph_backend"] != "unavailable":
            self._subgraph_cache.set(cache_key, copy.deepcopy(sub))
        return sub

    def close(self) -> None:
        if self._driver is not None:
            try:
                self._driver.close()
            except Exception:  # noqa: BLE001
                pass
            self._driver = None
