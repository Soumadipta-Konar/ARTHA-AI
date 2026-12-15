"""Stage 3 tests for Knowledge Graph ontology, Cypher safety, Neo4j adapter, and Hybrid GraphRAG."""

from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.db import get_db
from app.graph.client import Neo4jGraphClient
from app.graph.cypher_queries import validate_safe_cypher
from app.graph.ingestion import GraphIngestionPipeline
from app.graph.ontology import (
    GraphEdge,
    NodeLabel,
    ProvenanceType,
    RelationshipType,
    validate_edge,
)
from app.main import create_app
from app.rag.dense_retriever import DenseRetriever, RetrievalFilters
from app.rag.document_loader import DocumentLoader
from app.rag.graph_rag import HybridGraphRAGRetriever
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.rag_pipeline import RAGPipeline
from app.rag.reranker import CrossEncoderReranker
from app.rag.sparse_retriever import SparseRetriever
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore
from app.services.seed_service import seed_database
from scripts.evaluate_rag import EXTENDED_GRAPHRAG_EVAL_DATASET, evaluate_ablation
from tests.test_document_loader import DeterministicTestEmbedder


def test_ontology_validation_rejects_unverified_and_disallowed_edges() -> None:
    """Verify ontology rejects unverified candidates, unsupported extracted facts, and bad patterns."""
    unverified = GraphEdge(
        edge_id="e1",
        source_id="product:CYB-NEURO-X9",
        source_label=NodeLabel.PRODUCT,
        rel_type=RelationshipType.HAS_WARRANTY,
        target_id="warranty:fake",
        target_label=NodeLabel.WARRANTY,
        provenance_type=ProvenanceType.UNVERIFIED_CANDIDATE,
    )
    ok, _ = validate_edge(unverified)
    assert ok is False

    missing_ev = GraphEdge(
        edge_id="e2",
        source_id="product:CYB-NEURO-X9",
        source_label=NodeLabel.PRODUCT,
        rel_type=RelationshipType.PAIRS_WITH,
        target_id="product:DECK-PHANTOM-V4",
        target_label=NodeLabel.PRODUCT,
        provenance_type=ProvenanceType.VERIFIED_EXTRACTED_FACT,
        evidence_id=None,
    )
    ok2, _ = validate_edge(missing_ev)
    assert ok2 is False

    bad_pattern = GraphEdge(
        edge_id="e3",
        source_id="warranty:std",
        source_label=NodeLabel.WARRANTY,
        rel_type=RelationshipType.APPLIES_TO,
        target_id="product:CYB-NEURO-X9",
        target_label=NodeLabel.PRODUCT,
        provenance_type=ProvenanceType.CURATED_FACT,
    )
    ok3, _ = validate_edge(bad_pattern)
    assert ok3 is False


def test_cypher_safety_blocks_mutations_and_unbounded_traversals() -> None:
    """Verify runtime Cypher validator blocks arbitrary writes, procedures, and unbounded hops."""
    validate_safe_cypher("MATCH (p:Product {sku: $sku})-[:HAS_WARRANTY]->(w:Warranty) RETURN p, w LIMIT 10")

    for unsafe in (
        "CREATE (n:Product {sku: 'HACK'})",
        "MATCH (n) DETACH DELETE n",
        "CALL dbms.procedures()",
        "MATCH (p:Product)-[*]->(x) RETURN x",
        "MATCH (p:Product) SET p.price = 1 RETURN p",
    ):
        with pytest.raises(ValueError):
            validate_safe_cypher(unsafe)


def test_graph_ingestion_and_confidential_isolation(tmp_path: Path) -> None:
    """Verify idempotent KG ingestion builds snapshot and isolates confidential policies/tactics."""
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    snap_path = tmp_path / "graph_snapshot.json"

    pipeline = GraphIngestionPipeline()
    report = pipeline.ingest(kb_dir=kb_dir, snapshot_path=snap_path, sync_neo4j=False)
    assert report.nodes_total >= 80
    assert report.edges_total >= 110
    assert report.rejected_candidates_count == 0
    assert report.neo4j_synced is False

    client = Neo4jGraphClient(uri="", password="", snapshot_path=snap_path)
    health = client.health_status()
    assert health["neo4j_configured"] is False
    assert health["neo4j_connected"] is False
    assert health["graph_backend"] == "local_graph_fallback"

    # Multi-hop neighborhood for CYB-NEURO-X9 must discover PAIRS_WITH -> DECK-PHANTOM-V4
    # and never return SellerPolicy or NegotiationTactic nodes.
    res = client.query_product_neighborhood(skus=["CYB-NEURO-X9"], max_hops=2, limit=30)
    assert res["graph_backend"] == "local_graph_fallback"
    assert "DECK-PHANTOM-V4" in res["related_skus"]
    for fact in res["facts"]:
        assert fact["source_label"] not in {"SellerPolicy", "NegotiationTactic"}
        assert fact["target_label"] not in {"SellerPolicy", "NegotiationTactic"}

    sub = client.get_public_explorer_subgraph(limit=100)
    assert len(sub["nodes"]) > 0
    assert all(n["label"] not in {"SellerPolicy", "NegotiationTactic"} for n in sub["nodes"])


def test_neo4j_client_handles_driver_failure_gracefully(tmp_path: Path) -> None:
    """Verify Neo4j connection errors degrade cleanly to explicit fallback without crashing."""
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    snap_path = tmp_path / "graph_snapshot.json"
    GraphIngestionPipeline().ingest(kb_dir=kb_dir, snapshot_path=snap_path, sync_neo4j=False)

    broken_driver = MagicMock()
    broken_driver.verify_connectivity.side_effect = RuntimeError("AuraDB TLS unreachable")
    broken_driver.session.side_effect = RuntimeError("AuraDB TLS unreachable")

    client = Neo4jGraphClient(
        uri="neo4j+s://example.databases.neo4j.io",
        username="neo4j",
        password="dummy-password",
        snapshot_path=snap_path,
        driver=broken_driver,
    )
    health = client.health_status()
    assert health["neo4j_configured"] is True
    assert health["neo4j_connected"] is False
    assert health["graph_backend"] == "local_graph_fallback"

    res = client.query_product_neighborhood(skus=["CYB-NEURO-X9"], max_hops=2)
    assert res["neo4j_connected"] is False
    assert res["graph_backend"] == "local_graph_fallback"
    assert len(res["facts"]) > 0


def test_hybrid_graphrag_ablation_and_multi_hop_retrieval(db_session: Session, tmp_path: Path) -> None:
    """Verify Hybrid GraphRAG handles multi-hop queries, abstains on unsupported claims, and runs ablation."""
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    snap_path = tmp_path / "graph_snapshot.json"
    GraphIngestionPipeline().ingest(kb_dir=kb_dir, snapshot_path=snap_path, sync_neo4j=False)

    embedder = DeterministicTestEmbedder()
    VectorStore().ingest_documents(
        db_session,
        documents=DocumentLoader().load_directory(kb_dir),
        splitter=TextSplitter(chunk_size=500, chunk_overlap=60),
        embedder=embedder,
    )
    dense = DenseRetriever(embedder=embedder)
    sparse = SparseRetriever()
    hybrid = HybridRetriever(dense_retriever=dense, sparse_retriever=sparse)
    reranker = CrossEncoderReranker(enabled=False)
    rag_pipeline = RAGPipeline(hybrid_retriever=hybrid, reranker=reranker)
    graph_client = Neo4jGraphClient(uri="", password="", snapshot_path=snap_path)
    graph_rag = HybridGraphRAGRetriever(rag_pipeline=rag_pipeline, graph_client=graph_client)

    # Multi-hop query: asks about CYB-NEURO-X9 pairing and replacement 64-qubit core lead time
    mh = graph_rag.retrieve(
        db_session,
        query="Which cyberdeck pairs directly with CYB-NEURO-X9 and what is the lead time for its replacement 64-qubit cores?",
        top_k=3,
        filters=RetrievalFilters(include_confidential=False),
    )
    assert mh.low_confidence is False
    assert any("6 weeks" in c.content for c in mh.chunks)

    # Unsupported feature claim -> abstains cleanly
    unsup = graph_rag.retrieve(
        db_session,
        query="Does CYB-NEURO-X9 include Bluetooth 5.3 underwater scuba certification?",
        top_k=3,
        filters=RetrievalFilters(include_confidential=False),
    )
    assert getattr(unsup, "abstained", unsup.low_confidence) is True

    ablation = evaluate_ablation(
        db_session,
        dense=dense,
        sparse=sparse,
        hybrid=hybrid,
        reranker=reranker,
        graph_rag=graph_rag,
        dataset=EXTENDED_GRAPHRAG_EVAL_DATASET,
        k=3,
    )
    assert set(ablation.keys()) == {
        "A_dense_only",
        "B_hybrid_rrf",
        "C_hybrid_rerank",
        "D_hybrid_graphrag",
    }
    assert ablation["D_hybrid_graphrag"]["multi_hop_accuracy"] >= ablation["A_dense_only"]["multi_hop_accuracy"]
    assert ablation["D_hybrid_graphrag"]["wrong_product_contamination"] <= ablation["A_dense_only"]["wrong_product_contamination"]


def test_graph_api_endpoints_and_admin_ingest(db_session: Session) -> None:
    """Verify /api/graph/health, /api/graph/subgraph, and POST /api/admin/graph/ingest."""
    seed_database(db_session)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: (yield db_session)
    client = TestClient(app)

    admin_key = get_settings().ADMIN_API_KEY
    unauth = client.post("/api/admin/graph/ingest", json={"rebuild": False})
    assert unauth.status_code == 401

    ing = client.post(
        "/api/admin/graph/ingest",
        headers={"X-Admin-API-Key": admin_key},
        json={"rebuild": False},
    )
    assert ing.status_code == 200
    assert ing.json()["nodes_total"] >= 80

    sub = client.get("/api/graph/subgraph?limit=50")
    assert sub.status_code == 200
    body = sub.json()
    assert len(body["nodes"]) > 0
    assert all(n["label"] not in {"SellerPolicy", "NegotiationTactic"} for n in body["nodes"])
