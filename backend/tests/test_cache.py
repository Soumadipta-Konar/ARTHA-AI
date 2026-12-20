"""Unit tests for bounded TTL/LRU caching in embeddings, RAG retrieval, and KG queries."""

from pathlib import Path
import time

from app.core.cache import TTLCache
from app.graph.client import Neo4jGraphClient
from app.rag.dense_retriever import DenseRetriever, RetrievalFilters
from app.rag.embeddings import EmbeddingService
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.rag_pipeline import RAGPipeline
from app.rag.reranker import CrossEncoderReranker
from app.rag.sparse_retriever import SparseRetriever


class _CountingFakeModel:
    def __init__(self) -> None:
        self.calls = 0

    def encode(self, text, **_kwargs):
        self.calls += 1
        return [0.5, 0.5, 0.0]


def test_ttl_cache_eviction_and_expiry():
    cache = TTLCache[str](max_entries=2, ttl_seconds=0.1)
    cache.set("a", "1")
    cache.set("b", "2")
    assert cache.get("a") == "1"  # refreshes LRU order so 'b' is oldest
    cache.set("c", "3")
    assert cache.get("b") is None
    assert cache.get("a") == "1"
    assert cache.get("c") == "3"

    time.sleep(0.15)
    assert cache.get("a") is None
    assert cache.stats()["misses"] >= 2


def test_embedding_service_caches_query_vectors():
    service = EmbeddingService(dimension=3)
    fake_model = _CountingFakeModel()
    service._model = fake_model

    v1 = service.embed_query("  warranty coverage  ")
    v2 = service.embed_query("warranty coverage")
    v1[0] = 99.0  # mutation must not poison cache
    v3 = service.embed_query("warranty coverage")

    assert fake_model.calls == 1
    assert v2 == [0.5, 0.5, 0.0]
    assert v3 == [0.5, 0.5, 0.0]

    service.clear_cache()
    service.embed_query("warranty coverage")
    assert fake_model.calls == 2


def test_rag_pipeline_caches_public_retrieval_and_skips_confidential(db_session):
    from app.rag.document_loader import LoadedDocument
    from app.rag.text_splitter import TextSplitter
    from app.rag.vector_store import VectorStore

    class _DimEmbedder:
        model_name = "fake-dim"
        dimension = 384

        def embed_documents(self, texts):
            return [[0.1] * 384 for _ in texts]

        def embed_query(self, text):
            return [0.1] * 384

    embedder = _DimEmbedder()
    store = VectorStore()
    store.ingest_documents(
        db_session,
        documents=[
            LoadedDocument(
                doc_key="faq.md",
                title="Warranty FAQ",
                doc_type="faq",
                source_path="faq.md",
                content_hash="hash-faq-1",
                metadata={"is_confidential": False},
                content="Valkyrie regulator includes a 24-month off-grid warranty and escrow.",
            )
        ],
        splitter=TextSplitter(chunk_size=300, chunk_overlap=30),
        embedder=embedder,
    )

    rerank_calls = 0

    def _score_fn(pairs):
        nonlocal rerank_calls
        rerank_calls += 1
        return [0.9 for _ in pairs]

    pipeline = RAGPipeline(
        hybrid_retriever=HybridRetriever(
            dense_retriever=DenseRetriever(embedder=embedder),
            sparse_retriever=SparseRetriever(),
        ),
        reranker=CrossEncoderReranker(score_fn=_score_fn),
    )

    out1 = pipeline.retrieve(db_session, query="warranty", top_k=3)
    out2 = pipeline.retrieve(db_session, query="  Warranty  ", top_k=3)
    assert rerank_calls == 1
    assert len(out1.chunks) == len(out2.chunks)

    # Confidential queries must bypass the shared public retrieval cache.
    pipeline.retrieve(
        db_session,
        query="warranty",
        top_k=3,
        filters=RetrievalFilters(include_confidential=True),
    )
    assert rerank_calls == 2


def test_graph_client_caches_local_neighborhood_and_subgraph(tmp_path: Path):
    client = Neo4jGraphClient(uri="", password="")
    sub1 = client.get_public_explorer_subgraph(limit=40)
    sub2 = client.get_public_explorer_subgraph(limit=40)
    assert sub1 == sub2
    assert client._subgraph_cache.stats()["hits"] >= 1

    n1 = client.query_product_neighborhood(skus=["BIO-ADREN-S3"])
    n2 = client.query_product_neighborhood(skus=["bio-adren-s3"])
    assert n1 == n2
    assert client._neighborhood_cache.stats()["hits"] >= 1

    client.clear_cache()
    assert client._neighborhood_cache.stats()["size"] == 0
    assert client._subgraph_cache.stats()["size"] == 0
