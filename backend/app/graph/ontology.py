"""Domain-specific Knowledge Graph ontology, provenance rules, and schema validation."""

from enum import Enum
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from pydantic import BaseModel, Field


class NodeLabel(str, Enum):
    """Canonical node types in the ARTHA AI negotiation Knowledge Graph."""

    PRODUCT = "Product"
    CATEGORY = "Category"
    FEATURE = "Feature"
    SPECIFICATION = "Specification"
    WARRANTY = "Warranty"
    SELLER_POLICY = "SellerPolicy"
    MARKET_CONDITION = "MarketCondition"
    ALTERNATIVE_PRODUCT = "AlternativeProduct"
    KNOWLEDGE_DOCUMENT = "KnowledgeDocument"
    EVIDENCE_CHUNK = "EvidenceChunk"
    NEGOTIATION_TACTIC = "NegotiationTactic"


CONFIDENTIAL_NODE_LABELS: FrozenSet[NodeLabel] = frozenset(
    {NodeLabel.SELLER_POLICY, NodeLabel.NEGOTIATION_TACTIC}
)


class RelationshipType(str, Enum):
    """Allowed directed relationship types in the Knowledge Graph."""

    BELONGS_TO = "BELONGS_TO"
    HAS_FEATURE = "HAS_FEATURE"
    HAS_SPECIFICATION = "HAS_SPECIFICATION"
    HAS_WARRANTY = "HAS_WARRANTY"
    COMPETES_WITH = "COMPETES_WITH"
    PAIRS_WITH = "PAIRS_WITH"
    APPLIES_TO = "APPLIES_TO"
    AFFECTS = "AFFECTS"
    CONTAINS = "CONTAINS"
    SUPPORTS = "SUPPORTS"
    APPLICABLE_WHEN = "APPLICABLE_WHEN"


class ProvenanceType(str, Enum):
    """Explicit epistemic classification distinguishing fact sources from signals."""

    CURATED_FACT = "curated_fact"
    VERIFIED_EXTRACTED_FACT = "verified_extracted_fact"
    DERIVED_SIGNAL = "derived_signal"
    SIMULATED_RELATIONSHIP = "simulated_relationship"
    UNVERIFIED_CANDIDATE = "unverified_candidate"


ALLOWED_EDGE_PATTERNS: FrozenSet[Tuple[NodeLabel, RelationshipType, NodeLabel]] = frozenset(
    {
        (NodeLabel.PRODUCT, RelationshipType.BELONGS_TO, NodeLabel.CATEGORY),
        (NodeLabel.PRODUCT, RelationshipType.HAS_FEATURE, NodeLabel.FEATURE),
        (NodeLabel.PRODUCT, RelationshipType.HAS_SPECIFICATION, NodeLabel.SPECIFICATION),
        (NodeLabel.PRODUCT, RelationshipType.HAS_WARRANTY, NodeLabel.WARRANTY),
        (NodeLabel.PRODUCT, RelationshipType.COMPETES_WITH, NodeLabel.ALTERNATIVE_PRODUCT),
        (NodeLabel.PRODUCT, RelationshipType.PAIRS_WITH, NodeLabel.PRODUCT),
        (NodeLabel.SELLER_POLICY, RelationshipType.APPLIES_TO, NodeLabel.PRODUCT),
        (NodeLabel.MARKET_CONDITION, RelationshipType.AFFECTS, NodeLabel.PRODUCT),
        (NodeLabel.KNOWLEDGE_DOCUMENT, RelationshipType.CONTAINS, NodeLabel.EVIDENCE_CHUNK),
        (NodeLabel.EVIDENCE_CHUNK, RelationshipType.SUPPORTS, NodeLabel.SPECIFICATION),
        (NodeLabel.EVIDENCE_CHUNK, RelationshipType.SUPPORTS, NodeLabel.WARRANTY),
        (NodeLabel.EVIDENCE_CHUNK, RelationshipType.SUPPORTS, NodeLabel.FEATURE),
        (NodeLabel.EVIDENCE_CHUNK, RelationshipType.SUPPORTS, NodeLabel.MARKET_CONDITION),
        (NodeLabel.EVIDENCE_CHUNK, RelationshipType.SUPPORTS, NodeLabel.ALTERNATIVE_PRODUCT),
        (NodeLabel.EVIDENCE_CHUNK, RelationshipType.SUPPORTS, NodeLabel.PRODUCT),
        (NodeLabel.NEGOTIATION_TACTIC, RelationshipType.APPLICABLE_WHEN, NodeLabel.MARKET_CONDITION),
    }
)


class GraphNode(BaseModel):
    """Normalized Knowledge Graph node with provenance and confidentiality flags."""

    node_id: str = Field(..., min_length=1, max_length=256)
    label: NodeLabel
    name: str = Field(..., min_length=1, max_length=256)
    properties: Dict[str, Any] = Field(default_factory=dict)
    provenance_type: ProvenanceType
    evidence_id: Optional[str] = None
    doc_key: Optional[str] = None
    doc_version: Optional[str] = None
    is_confidential: bool = False


class GraphEdge(BaseModel):
    """Normalized Knowledge Graph relationship with explicit provenance."""

    edge_id: str = Field(..., min_length=1, max_length=320)
    source_id: str = Field(..., min_length=1, max_length=256)
    source_label: NodeLabel
    rel_type: RelationshipType
    target_id: str = Field(..., min_length=1, max_length=256)
    target_label: NodeLabel
    properties: Dict[str, Any] = Field(default_factory=dict)
    provenance_type: ProvenanceType
    evidence_id: Optional[str] = None
    doc_key: Optional[str] = None
    doc_version: Optional[str] = None
    is_confidential: bool = False


class KnowledgeGraphSnapshot(BaseModel):
    """Serializable verified Knowledge Graph snapshot and ingestion audit metadata."""

    schema_version: str = "1.0.0"
    nodes: List[GraphNode] = Field(default_factory=list)
    edges: List[GraphEdge] = Field(default_factory=list)
    rejected_candidates: List[Dict[str, Any]] = Field(default_factory=list)


def validate_edge(edge: GraphEdge) -> tuple[bool, Optional[str]]:
    """Verify relationship conforms to ontology, provenance, and source support rules."""
    if edge.provenance_type == ProvenanceType.UNVERIFIED_CANDIDATE:
        return False, "Unverified candidate relationships cannot enter the verified graph."

    pattern = (edge.source_label, edge.rel_type, edge.target_label)
    if pattern not in ALLOWED_EDGE_PATTERNS:
        return False, f"Disallowed ontology relationship pattern: {pattern}"

    if edge.provenance_type == ProvenanceType.VERIFIED_EXTRACTED_FACT and not edge.evidence_id:
        return False, "Verified extracted facts require an explicit evidence_id."

    return True, None
