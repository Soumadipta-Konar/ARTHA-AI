"""Document loading, text normalization, and metadata extraction for Hybrid RAG."""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from pypdf import PdfReader

from app.core.currency import format_inr

SUPPORTED_EXTENSIONS: Set[str] = {".pdf", ".txt", ".md", ".json"}


@dataclass
class LoadedDocument:
    """Normalized document with provenance metadata and content hash."""

    doc_key: str
    title: str
    source_path: str
    doc_type: str
    content: str
    content_hash: str
    metadata: Dict[str, Any] = field(default_factory=dict)


def normalize_text(raw: str) -> str:
    """Normalize line endings, strip control chars, and collapse redundant whitespace."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def compute_sha256(text: str) -> str:
    """Compute hex SHA-256 digest of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _parse_frontmatter(raw: str) -> tuple[Dict[str, Any], str]:
    """Parse lightweight `---` YAML-style frontmatter headers from Markdown/TXT."""
    if not raw.startswith("---\n"):
        return {}, raw
    end_idx = raw.find("\n---\n", 4)
    if end_idx == -1:
        return {}, raw

    header_block = raw[4:end_idx]
    body = raw[end_idx + 5 :]
    meta: Dict[str, Any] = {}
    for line in header_block.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        k = key.strip()
        v = val.strip()
        if v.lower() == "true":
            meta[k] = True
        elif v.lower() == "false":
            meta[k] = False
        else:
            meta[k] = v
    return meta, body


def _load_pdf(path: Path) -> str:
    reader = PdfReader(str(path))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(pages)


def _format_json_item(item: Dict[str, Any]) -> str:
    parts: List[str] = []
    sku = item.get("product_id") or item.get("sku") or item.get("id")
    name = item.get("name") or item.get("title")
    if name or sku:
        parts.append(f"## {name or sku} ({sku or 'CATALOG'})")
    if "category" in item:
        parts.append(f"Category: {item['category']}")
    if "market_price" in item:
        parts.append(f"Market Price: {format_inr(float(item['market_price']))}")
    specs = item.get("specifications")
    if isinstance(specs, dict) and specs:
        spec_str = ", ".join(f"{k}: {v}" for k, v in specs.items())
        parts.append(f"Specifications: {spec_str}")
    if "description" in item:
        parts.append(f"Description: {item['description']}")
    if not parts:
        return json.dumps(item, ensure_ascii=False, indent=2)
    return "\n".join(parts)


def _load_json(path: Path) -> tuple[str, Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    meta: Dict[str, Any] = {"is_confidential": False}
    if isinstance(data, list):
        blocks = [
            _format_json_item(item) if isinstance(item, dict) else str(item)
            for item in data
        ]
        product_ids = [
            str(item["product_id"])
            for item in data
            if isinstance(item, dict) and "product_id" in item
        ]
        if product_ids:
            meta["product_ids"] = product_ids
        return "\n\n".join(blocks), meta
    if isinstance(data, dict):
        return _format_json_item(data), meta
    return str(data), meta


class DocumentLoader:
    """Loads and normalizes PDF, TXT, Markdown, and JSON knowledge documents."""

    def load_file(self, path: Path, base_dir: Optional[Path] = None) -> LoadedDocument:
        """Load a single file and extract clean text, metadata, and SHA-256 hash."""
        ext = path.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported document extension '{ext}' for {path}")

        doc_key = (
            path.relative_to(base_dir).as_posix()
            if base_dir is not None and path.is_relative_to(base_dir)
            else path.name
        )

        metadata: Dict[str, Any] = {
            "source": path.name,
            "extension": ext,
            "is_confidential": False,
        }

        if ext == ".pdf":
            raw_content = _load_pdf(path)
            doc_type = "pdf"
            title = path.stem.replace("_", " ").title()
        elif ext == ".json":
            raw_content, json_meta = _load_json(path)
            metadata.update(json_meta)
            doc_type = "catalog"
            title = path.stem.replace("_", " ").title()
        else:
            raw_text = path.read_text(encoding="utf-8")
            fm_meta, body = _parse_frontmatter(raw_text)
            metadata.update(fm_meta)
            raw_content = body
            doc_type = str(fm_meta.get("doc_type", "markdown" if ext == ".md" else "text"))
            title = str(fm_meta.get("title", path.stem.replace("_", " ").title()))

        cleaned = normalize_text(raw_content)
        return LoadedDocument(
            doc_key=doc_key,
            title=title,
            source_path=str(path),
            doc_type=doc_type,
            content=cleaned,
            content_hash=compute_sha256(cleaned),
            metadata=metadata,
        )

    def load_directory(self, directory: Path) -> List[LoadedDocument]:
        """Load all supported documents from `directory` sorted deterministically."""
        if not directory.exists():
            raise FileNotFoundError(f"Knowledge directory does not exist: {directory}")

        docs: List[LoadedDocument] = []
        for file_path in sorted(directory.rglob("*")):
            if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
                docs.append(self.load_file(file_path, base_dir=directory))
        return docs
