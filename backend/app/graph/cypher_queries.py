"""Parameterized read-only Cypher query templates and injection guards."""

import re

FORBIDDEN_CYPHER_PATTERN = re.compile(
    r"\b(?:CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|ALTER|CALL|LOAD\s+CSV|FOREACH|APOC)\b",
    re.I,
)
UNBOUNDED_PATH_PATTERN = re.compile(r"\[\s*(?::[A-Za-z_|]+)?\s*\*[\s\]]")


def validate_safe_cypher(cypher: str) -> None:
    """Reject mutating, procedure-calling, or unbounded Cypher queries."""
    if not cypher or not cypher.strip():
        raise ValueError("Cypher query cannot be empty.")
    if FORBIDDEN_CYPHER_PATTERN.search(cypher):
        raise ValueError("Mutating or privileged Cypher keywords are forbidden in runtime read queries.")
    if UNBOUNDED_PATH_PATTERN.search(cypher):
        raise ValueError("Unbounded variable-length Cypher traversals are forbidden.")


# Read-only bounded 1-2 hop public neighborhood query anchored on Product SKU/IDs.
QUERY_PRODUCT_SUBGRAPH = """
MATCH (p:Product)
WHERE p.sku IN $skus AND coalesce(p.is_confidential, false) = false
OPTIONAL MATCH (p)-[r1:BELONGS_TO|HAS_FEATURE|HAS_SPECIFICATION|HAS_WARRANTY|COMPETES_WITH|PAIRS_WITH]-(n1)
WHERE coalesce(n1.is_confidential, false) = false
  AND NOT (n1:SellerPolicy OR n1:NegotiationTactic)
OPTIONAL MATCH (mc:MarketCondition)-[r_mc:AFFECTS]->(p)
WHERE coalesce(mc.is_confidential, false) = false
OPTIONAL MATCH (ev:EvidenceChunk)-[r_sup:SUPPORTS]->(n1)
WHERE coalesce(ev.is_confidential, false) = false
RETURN p.node_id AS product_node_id,
       p.sku AS product_sku,
       p.name AS product_name,
       labels(n1) AS neighbor_labels,
       type(r1) AS rel_type,
       n1.node_id AS neighbor_id,
       n1.name AS neighbor_name,
       properties(n1) AS neighbor_props,
       r1.provenance_type AS rel_provenance,
       r1.evidence_id AS rel_evidence_id,
       mc.node_id AS market_node_id,
       mc.name AS market_name,
       properties(mc) AS market_props,
       ev.chunk_id AS evidence_chunk_id,
       ev.doc_key AS evidence_doc_key,
       properties(ev) AS evidence_props
LIMIT $limit
""".strip()

# Public bounded graph snapshot query for Graph Explorer (excludes confidential seller nodes).
QUERY_PUBLIC_GRAPH_EXPLORER = """
MATCH (s)-[r]->(t)
WHERE coalesce(s.is_confidential, false) = false
  AND coalesce(t.is_confidential, false) = false
  AND coalesce(r.is_confidential, false) = false
  AND NOT (s:SellerPolicy OR s:NegotiationTactic OR t:SellerPolicy OR t:NegotiationTactic)
RETURN s.node_id AS source_id,
       labels(s)[0] AS source_label,
       s.name AS source_name,
       properties(s) AS source_props,
       type(r) AS rel_type,
       r.provenance_type AS rel_provenance,
       t.node_id AS target_id,
       labels(t)[0] AS target_label,
       t.name AS target_name,
       properties(t) AS target_props
LIMIT $limit
""".strip()
