"""Deterministic, idempotent Knowledge Graph ingestion pipeline with provenance tracking."""

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from app.core.config import BASE_DIR, get_settings
from app.core.logging import get_logger
from app.graph.client import Neo4jGraphClient
from app.graph.ontology import (
    GraphEdge,
    GraphNode,
    KnowledgeGraphSnapshot,
    NodeLabel,
    ProvenanceType,
    RelationshipType,
    validate_edge,
)
from app.rag.document_loader import DocumentLoader, LoadedDocument
from app.rag.text_splitter import TextSplitter

logger = get_logger(__name__)

DEFAULT_KB_DIR = BASE_DIR / "backend" / "data" / "knowledge_base"
SKU_PATTERN = re.compile(r"\b([A-Z]{2,5}-[A-Z0-9]+-[A-Z0-9]+)\b")


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "general"


@dataclass
class GraphIngestionReport:
    """Summary produced after building and optionally syncing the Knowledge Graph."""

    documents_loaded: int
    nodes_total: int
    edges_total: int
    rejected_candidates_count: int
    nodes_by_label: Dict[str, int] = field(default_factory=dict)
    edges_by_type: Dict[str, int] = field(default_factory=dict)
    neo4j_synced: bool = False
    neo4j_sync_details: Dict[str, Any] = field(default_factory=dict)
    snapshot_path: str = ""


class GraphIngestionPipeline:
    """Builds a deduplicated, provenance-tagged KnowledgeGraphSnapshot from KB files."""

    def __init__(
        self,
        *,
        loader: Optional[DocumentLoader] = None,
        splitter: Optional[TextSplitter] = None,
    ) -> None:
        self.loader = loader or DocumentLoader()
        self.splitter = splitter or TextSplitter(chunk_size=500, chunk_overlap=60)

    def build_snapshot(self, kb_dir: Path = DEFAULT_KB_DIR) -> KnowledgeGraphSnapshot:
        """Load catalog + markdown KB files and extract verified nodes and relationships."""
        nodes_map: Dict[str, GraphNode] = {}
        edges_map: Dict[str, GraphEdge] = {}
        rejected: List[Dict[str, Any]] = []

        def _add_node(node: GraphNode) -> None:
            if node.node_id not in nodes_map:
                nodes_map[node.node_id] = node

        def _add_edge(edge: GraphEdge) -> None:
            ok, reason = validate_edge(edge)
            if not ok:
                rejected.append({"edge_id": edge.edge_id, "reason": reason})
                return
            if edge.edge_id not in edges_map:
                edges_map[edge.edge_id] = edge

        # 1. Deterministic ingestion from structured products.json catalog.
        products_path = kb_dir / "products.json"
        known_skus: List[str] = []
        sku_to_category: Dict[str, str] = {}
        if products_path.exists():
            catalog = json.loads(products_path.read_text(encoding="utf-8"))
            for item in catalog:
                sku = str(item["product_id"]).upper()
                known_skus.append(sku)
                name = str(item["name"])
                category = str(item["category"])
                sku_to_category[sku] = category
                prod_nid = f"product:{sku}"
                cat_nid = f"category:{_slugify(category)}"

                _add_node(
                    GraphNode(
                        node_id=prod_nid,
                        label=NodeLabel.PRODUCT,
                        name=name,
                        properties={
                            "sku": sku,
                            "category": category,
                            "market_price": float(item["market_price"]),
                            "description": str(item.get("description", "")),
                        },
                        provenance_type=ProvenanceType.CURATED_FACT,
                        doc_key="products.json",
                    )
                )
                _add_node(
                    GraphNode(
                        node_id=cat_nid,
                        label=NodeLabel.CATEGORY,
                        name=category,
                        properties={"slug": _slugify(category)},
                        provenance_type=ProvenanceType.CURATED_FACT,
                        doc_key="products.json",
                    )
                )
                _add_edge(
                    GraphEdge(
                        edge_id=f"{prod_nid}->BELONGS_TO->{cat_nid}",
                        source_id=prod_nid,
                        source_label=NodeLabel.PRODUCT,
                        rel_type=RelationshipType.BELONGS_TO,
                        target_id=cat_nid,
                        target_label=NodeLabel.CATEGORY,
                        provenance_type=ProvenanceType.CURATED_FACT,
                        doc_key="products.json",
                    )
                )

                specs = item.get("specifications") or {}
                for spec_k, spec_v in specs.items():
                    spec_nid = f"spec:{sku}:{_slugify(str(spec_k))}"
                    _add_node(
                        GraphNode(
                            node_id=spec_nid,
                            label=NodeLabel.SPECIFICATION,
                            name=f"{spec_k}: {spec_v}",
                            properties={"product_sku": sku, "key": str(spec_k), "value": str(spec_v)},
                            provenance_type=ProvenanceType.CURATED_FACT,
                            doc_key="products.json",
                        )
                    )
                    _add_edge(
                        GraphEdge(
                            edge_id=f"{prod_nid}->HAS_SPECIFICATION->{spec_nid}",
                            source_id=prod_nid,
                            source_label=NodeLabel.PRODUCT,
                            rel_type=RelationshipType.HAS_SPECIFICATION,
                            target_id=spec_nid,
                            target_label=NodeLabel.SPECIFICATION,
                            provenance_type=ProvenanceType.CURATED_FACT,
                            doc_key="products.json",
                        )
                    )

                    if str(spec_k).lower() == "warranty_months":
                        w_nid = f"warranty:{sku}:{spec_v}m"
                        _add_node(
                            GraphNode(
                                node_id=w_nid,
                                label=NodeLabel.WARRANTY,
                                name=f"{spec_v}-Month Regulator Seal Warranty",
                                properties={"product_sku": sku, "months": int(spec_v)},
                                provenance_type=ProvenanceType.CURATED_FACT,
                                doc_key="products.json",
                            )
                        )
                        _add_edge(
                            GraphEdge(
                                edge_id=f"{prod_nid}->HAS_WARRANTY->{w_nid}",
                                source_id=prod_nid,
                                source_label=NodeLabel.PRODUCT,
                                rel_type=RelationshipType.HAS_WARRANTY,
                                target_id=w_nid,
                                target_label=NodeLabel.WARRANTY,
                                provenance_type=ProvenanceType.CURATED_FACT,
                                doc_key="products.json",
                            )
                        )

        # 2. Load documents + chunks and extract evidence-backed relationships.
        docs: List[LoadedDocument] = self.loader.load_directory(kb_dir)
        for doc in docs:
            is_conf = bool(doc.metadata.get("is_confidential", False))
            doc_nid = f"doc:{doc.doc_key}"
            doc_version = doc.content_hash[:12]

            _add_node(
                GraphNode(
                    node_id=doc_nid,
                    label=NodeLabel.KNOWLEDGE_DOCUMENT,
                    name=doc.title,
                    properties={"doc_type": doc.doc_type, "source_path": doc.source_path},
                    provenance_type=ProvenanceType.CURATED_FACT,
                    doc_key=doc.doc_key,
                    doc_version=doc_version,
                    is_confidential=is_conf,
                )
            )

            chunks = self.splitter.split_document(doc)
            for chunk in chunks:
                ev_id = chunk.chunk_hash[:16]
                chunk_nid = f"chunk:{ev_id}"
                section = str(chunk.metadata.get("section", "General"))
                _add_node(
                    GraphNode(
                        node_id=chunk_nid,
                        label=NodeLabel.EVIDENCE_CHUNK,
                        name=f"{doc.doc_key} :: {section}",
                        properties={
                            "chunk_id": ev_id,
                            "chunk_hash": chunk.chunk_hash,
                            "doc_key": doc.doc_key,
                            "section": section,
                            "content": chunk.content,
                        },
                        provenance_type=ProvenanceType.CURATED_FACT,
                        evidence_id=ev_id,
                        doc_key=doc.doc_key,
                        doc_version=doc_version,
                        is_confidential=is_conf,
                    )
                )
                _add_edge(
                    GraphEdge(
                        edge_id=f"{doc_nid}->CONTAINS->{chunk_nid}",
                        source_id=doc_nid,
                        source_label=NodeLabel.KNOWLEDGE_DOCUMENT,
                        rel_type=RelationshipType.CONTAINS,
                        target_id=chunk_nid,
                        target_label=NodeLabel.EVIDENCE_CHUNK,
                        provenance_type=ProvenanceType.CURATED_FACT,
                        evidence_id=ev_id,
                        doc_key=doc.doc_key,
                        doc_version=doc_version,
                        is_confidential=is_conf,
                    )
                )

                mentioned_skus = sorted(
                    {m.upper() for m in SKU_PATTERN.findall(chunk.content) if m.upper() in known_skus}
                )
                # Also match product names in markdown sections
                lowered = chunk.content.lower()
                for sku in known_skus:
                    prod_node = nodes_map.get(f"product:{sku}")
                    if prod_node and prod_node.name.split()[0].lower() in lowered:
                        if sku not in mentioned_skus:
                            mentioned_skus.append(sku)

                # Link EvidenceChunk -> SUPPORTS -> Product and matching Specifications
                for sku in mentioned_skus:
                    prod_nid = f"product:{sku}"
                    _add_edge(
                        GraphEdge(
                            edge_id=f"{chunk_nid}->SUPPORTS->{prod_nid}",
                            source_id=chunk_nid,
                            source_label=NodeLabel.EVIDENCE_CHUNK,
                            rel_type=RelationshipType.SUPPORTS,
                            target_id=prod_nid,
                            target_label=NodeLabel.PRODUCT,
                            provenance_type=ProvenanceType.VERIFIED_EXTRACTED_FACT,
                            evidence_id=ev_id,
                            doc_key=doc.doc_key,
                            doc_version=doc_version,
                            is_confidential=is_conf,
                        )
                    )

                # Match distinctive specification values (>= 6 chars) to link EvidenceChunk -> SUPPORTS -> Specification
                if not is_conf:
                    for nid, node in list(nodes_map.items()):
                        if node.label == NodeLabel.SPECIFICATION:
                            s_sku = str(node.properties.get("product_sku", ""))
                            s_val = str(node.properties.get("value", "")).strip()
                            if len(s_val) >= 6 and s_val.lower() in lowered:
                                if s_sku and s_sku not in mentioned_skus:
                                    mentioned_skus.append(s_sku)
                                _add_edge(
                                    GraphEdge(
                                        edge_id=f"{chunk_nid}->SUPPORTS->{nid}",
                                        source_id=chunk_nid,
                                        source_label=NodeLabel.EVIDENCE_CHUNK,
                                        rel_type=RelationshipType.SUPPORTS,
                                        target_id=nid,
                                        target_label=NodeLabel.SPECIFICATION,
                                        provenance_type=ProvenanceType.VERIFIED_EXTRACTED_FACT,
                                        evidence_id=ev_id,
                                        doc_key=doc.doc_key,
                                        doc_version=doc_version,
                                    )
                                )
                            elif str(node.properties.get("key", "")) == "qubits" and f"{s_val}-qubit" in lowered:
                                if s_sku and s_sku not in mentioned_skus:
                                    mentioned_skus.append(s_sku)
                                _add_edge(
                                    GraphEdge(
                                        edge_id=f"{chunk_nid}->SUPPORTS->{nid}",
                                        source_id=chunk_nid,
                                        source_label=NodeLabel.EVIDENCE_CHUNK,
                                        rel_type=RelationshipType.SUPPORTS,
                                        target_id=nid,
                                        target_label=NodeLabel.SPECIFICATION,
                                        provenance_type=ProvenanceType.VERIFIED_EXTRACTED_FACT,
                                        evidence_id=ev_id,
                                        doc_key=doc.doc_key,
                                        doc_version=doc_version,
                                    )
                                )

                # Extract Warranty entities from warranty FAQ chunks
                if doc.doc_key == "product_faq.md" and "warranty" in lowered:
                    std_w_nid = "warranty:standard:12m"
                    _add_node(
                        GraphNode(
                            node_id=std_w_nid,
                            label=NodeLabel.WARRANTY,
                            name="12-Month Hardware Integrity & 14-Day Cold-Swap Warranty",
                            properties={
                                "months": 12,
                                "cold_swap_days": 14,
                                "exclusions": "EMP or combat damage",
                            },
                            provenance_type=ProvenanceType.VERIFIED_EXTRACTED_FACT,
                            evidence_id=ev_id,
                            doc_key=doc.doc_key,
                            doc_version=doc_version,
                        )
                    )
                    _add_edge(
                        GraphEdge(
                            edge_id=f"{chunk_nid}->SUPPORTS->{std_w_nid}",
                            source_id=chunk_nid,
                            source_label=NodeLabel.EVIDENCE_CHUNK,
                            rel_type=RelationshipType.SUPPORTS,
                            target_id=std_w_nid,
                            target_label=NodeLabel.WARRANTY,
                            provenance_type=ProvenanceType.VERIFIED_EXTRACTED_FACT,
                            evidence_id=ev_id,
                            doc_key=doc.doc_key,
                            doc_version=doc_version,
                        )
                    )
                    for sku in known_skus:
                        if sku != "BIO-ADREN-S3":
                            _add_edge(
                                GraphEdge(
                                    edge_id=f"product:{sku}->HAS_WARRANTY->{std_w_nid}",
                                    source_id=f"product:{sku}",
                                    source_label=NodeLabel.PRODUCT,
                                    rel_type=RelationshipType.HAS_WARRANTY,
                                    target_id=std_w_nid,
                                    target_label=NodeLabel.WARRANTY,
                                    provenance_type=ProvenanceType.VERIFIED_EXTRACTED_FACT,
                                    evidence_id=ev_id,
                                    doc_key=doc.doc_key,
                                    doc_version=doc_version,
                                )
                            )

                # Extract cross-product PAIRS_WITH relationships (e.g., DECK-PHANTOM-V4 <-> CYB-NEURO-X9)
                if "pair" in lowered and len(mentioned_skus) >= 2:
                    primary = mentioned_skus[0]
                    for partner in mentioned_skus[1:]:
                        _add_edge(
                            GraphEdge(
                                edge_id=f"product:{primary}->PAIRS_WITH->product:{partner}",
                                source_id=f"product:{primary}",
                                source_label=NodeLabel.PRODUCT,
                                rel_type=RelationshipType.PAIRS_WITH,
                                target_id=f"product:{partner}",
                                target_label=NodeLabel.PRODUCT,
                                properties={"note": section},
                                provenance_type=ProvenanceType.VERIFIED_EXTRACTED_FACT,
                                evidence_id=ev_id,
                                doc_key=doc.doc_key,
                                doc_version=doc_version,
                            )
                        )

                # Extract MarketConditions & Alternatives from market_conditions.md
                if doc.doc_type == "market":
                    mc_nid = f"market:{_slugify(section)}"
                    _add_node(
                        GraphNode(
                            node_id=mc_nid,
                            label=NodeLabel.MARKET_CONDITION,
                            name=section,
                            properties={"summary": chunk.content},
                            provenance_type=ProvenanceType.SIMULATED_RELATIONSHIP,
                            evidence_id=ev_id,
                            doc_key=doc.doc_key,
                            doc_version=doc_version,
                        )
                    )
                    _add_edge(
                        GraphEdge(
                            edge_id=f"{chunk_nid}->SUPPORTS->{mc_nid}",
                            source_id=chunk_nid,
                            source_label=NodeLabel.EVIDENCE_CHUNK,
                            rel_type=RelationshipType.SUPPORTS,
                            target_id=mc_nid,
                            target_label=NodeLabel.MARKET_CONDITION,
                            provenance_type=ProvenanceType.VERIFIED_EXTRACTED_FACT,
                            evidence_id=ev_id,
                            doc_key=doc.doc_key,
                            doc_version=doc_version,
                        )
                    )
                    for sku in mentioned_skus:
                        _add_edge(
                            GraphEdge(
                                edge_id=f"{mc_nid}->AFFECTS->product:{sku}",
                                source_id=mc_nid,
                                source_label=NodeLabel.MARKET_CONDITION,
                                rel_type=RelationshipType.AFFECTS,
                                target_id=f"product:{sku}",
                                target_label=NodeLabel.PRODUCT,
                                provenance_type=ProvenanceType.SIMULATED_RELATIONSHIP,
                                evidence_id=ev_id,
                                doc_key=doc.doc_key,
                                doc_version=doc_version,
                            )
                        )
                        if "rival" in lowered or "discount" in lowered:
                            alt_nid = f"alt:rival-{_slugify(sku)}"
                            _add_node(
                                GraphNode(
                                    node_id=alt_nid,
                                    label=NodeLabel.ALTERNATIVE_PRODUCT,
                                    name=f"Unshielded Rival {sku} Alternative",
                                    properties={"discount_band": "10%-15%", "note": chunk.content},
                                    provenance_type=ProvenanceType.SIMULATED_RELATIONSHIP,
                                    evidence_id=ev_id,
                                    doc_key=doc.doc_key,
                                    doc_version=doc_version,
                                )
                            )
                            _add_edge(
                                GraphEdge(
                                    edge_id=f"product:{sku}->COMPETES_WITH->{alt_nid}",
                                    source_id=f"product:{sku}",
                                    source_label=NodeLabel.PRODUCT,
                                    rel_type=RelationshipType.COMPETES_WITH,
                                    target_id=alt_nid,
                                    target_label=NodeLabel.ALTERNATIVE_PRODUCT,
                                    provenance_type=ProvenanceType.SIMULATED_RELATIONSHIP,
                                    evidence_id=ev_id,
                                    doc_key=doc.doc_key,
                                    doc_version=doc_version,
                                )
                            )

                # Confidential SellerPolicy & NegotiationTactic nodes (isolated from buyer queries!)
                if is_conf and doc.doc_type == "policy":
                    pol_nid = f"policy:{_slugify(section)}"
                    _add_node(
                        GraphNode(
                            node_id=pol_nid,
                            label=NodeLabel.SELLER_POLICY,
                            name=section,
                            properties={"summary": chunk.content},
                            provenance_type=ProvenanceType.CURATED_FACT,
                            evidence_id=ev_id,
                            doc_key=doc.doc_key,
                            doc_version=doc_version,
                            is_confidential=True,
                        )
                    )
                    for sku in known_skus:
                        _add_edge(
                            GraphEdge(
                                edge_id=f"{pol_nid}->APPLIES_TO->product:{sku}",
                                source_id=pol_nid,
                                source_label=NodeLabel.SELLER_POLICY,
                                rel_type=RelationshipType.APPLIES_TO,
                                target_id=f"product:{sku}",
                                target_label=NodeLabel.PRODUCT,
                                provenance_type=ProvenanceType.CURATED_FACT,
                                evidence_id=ev_id,
                                doc_key=doc.doc_key,
                                doc_version=doc_version,
                                is_confidential=True,
                            )
                        )
                elif is_conf and doc.doc_type == "strategy":
                    tac_nid = f"tactic:{_slugify(section)}"
                    _add_node(
                        GraphNode(
                            node_id=tac_nid,
                            label=NodeLabel.NEGOTIATION_TACTIC,
                            name=section,
                            properties={"summary": chunk.content},
                            provenance_type=ProvenanceType.CURATED_FACT,
                            evidence_id=ev_id,
                            doc_key=doc.doc_key,
                            doc_version=doc_version,
                            is_confidential=True,
                        )
                    )

        return KnowledgeGraphSnapshot(
            nodes=sorted(nodes_map.values(), key=lambda n: n.node_id),
            edges=sorted(edges_map.values(), key=lambda e: e.edge_id),
            rejected_candidates=rejected,
        )

    def ingest(
        self,
        *,
        kb_dir: Path = DEFAULT_KB_DIR,
        snapshot_path: Optional[Path] = None,
        neo4j_client: Optional[Neo4jGraphClient] = None,
        sync_neo4j: bool = True,
    ) -> GraphIngestionReport:
        """Build snapshot, persist JSON locally, and sync to Neo4j AuraDB if configured."""
        settings = get_settings()
        out_path = snapshot_path or Path(settings.GRAPH_SNAPSHOT_PATH)
        snapshot = self.build_snapshot(kb_dir=kb_dir)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")

        nodes_by_label: Dict[str, int] = {}
        for n in snapshot.nodes:
            nodes_by_label[n.label.value] = nodes_by_label.get(n.label.value, 0) + 1

        edges_by_type: Dict[str, int] = {}
        for e in snapshot.edges:
            edges_by_type[e.rel_type.value] = edges_by_type.get(e.rel_type.value, 0) + 1

        neo4j_synced = False
        sync_details: Dict[str, Any] = {}
        client = neo4j_client or Neo4jGraphClient(snapshot_path=out_path)
        if sync_neo4j and client.is_configured:
            try:
                sync_details = client.upsert_snapshot(snapshot)
                neo4j_synced = True
            except Exception as exc:  # noqa: BLE001
                logger.warning("Neo4j AuraDB upsert failed (%s); local snapshot saved.", exc)
                sync_details = {"error": str(exc)}
        elif not client.is_configured:
            sync_details = {"reason": "neo4j_not_configured"}

        client.reload_local_fallback(snapshot)

        doc_count = sum(1 for n in snapshot.nodes if n.label == NodeLabel.KNOWLEDGE_DOCUMENT)
        report = GraphIngestionReport(
            documents_loaded=doc_count,
            nodes_total=len(snapshot.nodes),
            edges_total=len(snapshot.edges),
            rejected_candidates_count=len(snapshot.rejected_candidates),
            nodes_by_label=nodes_by_label,
            edges_by_type=edges_by_type,
            neo4j_synced=neo4j_synced,
            neo4j_sync_details=sync_details,
            snapshot_path=str(out_path),
        )
        logger.info(
            "Graph ingestion complete: nodes=%d edges=%d neo4j_synced=%s",
            report.nodes_total,
            report.edges_total,
            report.neo4j_synced,
        )
        return report
