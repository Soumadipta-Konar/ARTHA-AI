"""FastAPI dependency providers for Hybrid RAG, RL, Multi-Agent, and NegotiationEngine."""

from functools import lru_cache

from app.agents.response_generator import ResponseGenerator
from app.agents.seller_agent import SellerAgent
from app.graph.client import Neo4jGraphClient
from app.llm.router import LLMProviderRouter
from app.negotiation.negotiation_engine import NegotiationEngine
from app.rag.dense_retriever import DenseRetriever
from app.rag.document_loader import DocumentLoader
from app.rag.embeddings import EmbeddingService
from app.rag.graph_rag import HybridGraphRAGRetriever
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.rag_pipeline import RAGPipeline
from app.rag.reranker import CrossEncoderReranker
from app.rag.sparse_retriever import SparseRetriever
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import VectorStore
from app.reinforcement_learning.rl_agent import RLNegotiationAgent


@lru_cache
def get_embedder() -> EmbeddingService:
    """Return shared lazy-loaded SentenceTransformer embedder."""
    return EmbeddingService()


@lru_cache
def get_reranker() -> CrossEncoderReranker:
    """Return shared lazy-loaded CrossEncoder reranker with RRF fallback."""
    return CrossEncoderReranker()


@lru_cache
def get_rl_agent() -> RLNegotiationAgent:
    """Return shared inference-only RL agent loaded from persisted Q-policy."""
    return RLNegotiationAgent()


@lru_cache
def get_graph_client() -> Neo4jGraphClient:
    """Return shared Neo4j AuraDB client with explicit local snapshot fallback."""
    return Neo4jGraphClient()


@lru_cache
def get_llm_router() -> LLMProviderRouter:
    """Return shared multi-provider LLM router (Adaption Labs -> Gemini -> Groq)."""
    return LLMProviderRouter.from_settings()


@lru_cache
def get_rag_pipeline() -> RAGPipeline:
    """Return shared Hybrid RAG pipeline."""
    dense = DenseRetriever(embedder=get_embedder())
    sparse = SparseRetriever()
    hybrid = HybridRetriever(dense_retriever=dense, sparse_retriever=sparse)
    return RAGPipeline(
        hybrid_retriever=hybrid,
        reranker=get_reranker(),
        llm_router=get_llm_router(),
    )


@lru_cache
def get_graph_rag_retriever() -> HybridGraphRAGRetriever:
    """Return Hybrid GraphRAG retriever combining vector/BM25 RRF with KG traversal."""
    return HybridGraphRAGRetriever(
        rag_pipeline=get_rag_pipeline(),
        graph_client=get_graph_client(),
    )


@lru_cache
def get_negotiation_engine() -> NegotiationEngine:
    """Return shared Multi-Agent NegotiationEngine instance."""
    seller_agent = SellerAgent(
        rag_pipeline=get_rag_pipeline(),
        graph_rag=get_graph_rag_retriever(),
        rl_agent=get_rl_agent(),
    )
    response_generator = ResponseGenerator(llm_router=get_llm_router())
    return NegotiationEngine(
        seller_agent=seller_agent,
        response_generator=response_generator,
    )


def get_ingestion_tools() -> tuple[DocumentLoader, TextSplitter, VectorStore]:
    """Return document loader, splitter, and vector store instances."""
    return DocumentLoader(), TextSplitter(), VectorStore()
