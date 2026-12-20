"""Cross-Encoder reranker with graceful fallback to RRF ranking."""

from dataclasses import dataclass
from threading import Lock
from typing import Callable, List, Optional, Sequence, Tuple

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.dense_retriever import RetrievedChunk

logger = get_logger(__name__)


@dataclass
class RerankResult:
    """Result container from reranking, indicating whether fallback was triggered."""

    chunks: List[RetrievedChunk]
    fallback_used: bool = False
    error: Optional[str] = None


class CrossEncoderReranker:
    """Reranks hybrid retrieval candidates using a Cross-Encoder model."""

    def __init__(
        self,
        *,
        model_name: Optional[str] = None,
        score_fn: Optional[Callable[[Sequence[Tuple[str, str]]], List[float]]] = None,
        enabled: bool = True,
    ) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.RERANKER_MODEL
        self._score_fn = score_fn
        self._model = None
        self._lock = Lock()
        self.enabled = enabled

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import CrossEncoder

                    logger.info("Loading CrossEncoder model: %s", self.model_name)
                    try:
                        self._model = CrossEncoder(self.model_name, local_files_only=True)
                    except Exception:  # noqa: BLE001
                        self._model = CrossEncoder(self.model_name)
        return self._model

    def rerank(
        self,
        *,
        query: str,
        chunks: List[RetrievedChunk],
        top_k: Optional[int] = None,
    ) -> RerankResult:
        """Score (query, chunk.content) pairs and return top-k reranked chunks."""
        k = top_k or get_settings().RAG_TOP_K_RERANK
        if not chunks or k <= 0:
            return RerankResult(chunks=[], fallback_used=False)

        if not self.enabled:
            return RerankResult(
                chunks=chunks[:k],
                fallback_used=True,
                error="Cross-encoder reranking disabled.",
            )

        pairs = [(query, chunk.content) for chunk in chunks]
        try:
            if self._score_fn is not None:
                raw_scores = self._score_fn(pairs)
            else:
                model = self._get_model()
                raw_scores = [float(s) for s in model.predict(pairs, show_progress_bar=False)]

            if len(raw_scores) != len(chunks):
                raise ValueError(
                    f"Score length mismatch: got {len(raw_scores)}, expected {len(chunks)}"
                )

            scored_chunks: List[RetrievedChunk] = []
            for chunk, score in zip(chunks, raw_scores):
                chunk.rerank_score = round(float(score), 6)
                scored_chunks.append(chunk)

            scored_chunks.sort(key=lambda c: c.rerank_score or 0.0, reverse=True)
            return RerankResult(chunks=scored_chunks[:k], fallback_used=False)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Cross-encoder reranking unavailable (%s); falling back to RRF ranking.",
                exc,
            )
            return RerankResult(
                chunks=chunks[:k],
                fallback_used=True,
                error=str(exc),
            )
