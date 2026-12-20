"""Heading-aware recursive text splitter with deterministic chunk deduplication."""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set

from app.rag.document_loader import LoadedDocument, compute_sha256

SKU_PATTERN = re.compile(r"\b([A-Z]{2,6}-[A-Z0-9-]+)\b")


@dataclass
class TextChunk:
    """Chunked document segment preserving source provenance and deduplication hash."""

    doc_key: str
    chunk_index: int
    chunk_hash: str
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)


class TextSplitter:
    """Splits LoadedDocuments into overlapping semantic chunks without duplicates."""

    def __init__(self, *, chunk_size: int = 550, chunk_overlap: int = 80) -> None:
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size.")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split_document(self, doc: LoadedDocument) -> List[TextChunk]:
        """Split a document into deduplicated TextChunks preserving metadata."""
        if not doc.content:
            return []

        sections = self._split_by_headings(doc.content)
        raw_chunks: List[tuple[str, str]] = []
        for section_title, section_text in sections:
            for piece in self._split_text_window(section_text):
                raw_chunks.append((section_title, piece))

        chunks: List[TextChunk] = []
        seen_hashes: Set[str] = set()

        for idx, (section_title, piece) in enumerate(raw_chunks):
            chunk_hash = compute_sha256(f"{doc.doc_key}::{piece}")
            if chunk_hash in seen_hashes:
                continue
            seen_hashes.add(chunk_hash)

            sku_matches = sorted(set(SKU_PATTERN.findall(piece)))
            meta: Dict[str, Any] = {
                **doc.metadata,
                "doc_key": doc.doc_key,
                "doc_type": doc.doc_type,
                "title": doc.title,
                "section": section_title,
                "chunk_index": len(chunks),
            }
            if len(sku_matches) == 1:
                meta["product_id"] = sku_matches[0]
            if sku_matches:
                meta["product_ids"] = sku_matches

            chunks.append(
                TextChunk(
                    doc_key=doc.doc_key,
                    chunk_index=len(chunks),
                    chunk_hash=chunk_hash,
                    content=piece,
                    metadata=meta,
                )
            )
        return chunks

    def _split_by_headings(self, text: str) -> List[tuple[str, str]]:
        """Group markdown `##` / `#` sections so each chunk keeps section context."""
        lines = text.splitlines()
        sections: List[tuple[str, List[str]]] = []
        current_title = "General"
        current_lines: List[str] = []

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("## ") or stripped.startswith("# "):
                if current_lines:
                    body = "\n".join(current_lines).strip()
                    if body:
                        sections.append((current_title, [body]))
                    current_lines = []
                current_title = stripped.lstrip("# ").strip()
                current_lines.append(stripped)
            else:
                current_lines.append(line)

        if current_lines:
            body = "\n".join(current_lines).strip()
            if body:
                sections.append((current_title, [body]))

        return [(title, "\n".join(parts).strip()) for title, parts in sections]

    def _split_text_window(self, text: str) -> List[str]:
        """Split a section into <= chunk_size windows preferring paragraph/sentence boundaries."""
        if len(text) <= self.chunk_size:
            return [text]

        pieces: List[str] = []
        start = 0
        length = len(text)

        while start < length:
            end = min(length, start + self.chunk_size)
            if end < length:
                split_at = max(
                    text.rfind("\n\n", start, end),
                    text.rfind("\n", start, end),
                    text.rfind(". ", start, end),
                    text.rfind(" ", start, end),
                )
                if split_at > start + self.chunk_size // 3:
                    end = split_at + (1 if text[split_at : split_at + 1] == "." else 0)

            chunk_text = text[start:end].strip()
            if chunk_text:
                pieces.append(chunk_text)
            if end >= length:
                break
            start = max(start + 1, end - self.chunk_overlap)

        return pieces
