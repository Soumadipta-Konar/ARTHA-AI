"""Sentence-Transformers embedding service for dense semantic retrieval."""

from threading import Lock
from typing import List, Optional, Protocol, Tuple

from app.core.cache import TTLCache
from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class EmbedderProtocol(Protocol):
    """Protocol allowing real SentenceTransformer or lightweight test embedders."""

    model_name: str
    dimension: int

    def embed_documents(self, texts: List[str]) -> List[List[float]]: ...

    def embed_query(self, text: str) -> List[float]: ...


class EmbeddingService:
    """Lazy-loaded SentenceTransformer embedder producing L2-normalized vectors."""

    def __init__(
        self,
        *,
        model_name: Optional[str] = None,
        dimension: Optional[int] = None,
    ) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.EMBEDDING_MODEL
        self.dimension = dimension or settings.EMBEDDING_DIMENSION
        self._model = None
        self._lock = Lock()
        self._query_cache: TTLCache[Tuple[float, ...]] = TTLCache(
            max_entries=256,
            ttl_seconds=3600.0,
        )

    def clear_cache(self) -> None:
        """Clear cached query embedding vectors."""
        self._query_cache.clear()

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    logger.info("Loading SentenceTransformer model: %s", self.model_name)
                    try:
                        self._model = SentenceTransformer(self.model_name, local_files_only=True)
                    except Exception:  # noqa: BLE001
                        self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Encode a batch of document chunks into normalized float vectors."""
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(
            texts,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [[float(x) for x in row] for row in vectors]

    def embed_query(self, text: str) -> List[float]:
        """Encode a single query string into a normalized float vector (cached)."""
        cache_key = text.strip()
        cached = self._query_cache.get(cache_key)
        if cached is not None:
            return list(cached)

        model = self._get_model()
        vector = model.encode(
            text,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        result = tuple(float(x) for x in vector)
        self._query_cache.set(cache_key, result)
        return list(result)
