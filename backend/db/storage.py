"""
Content-Addressed Local Document Storage Layer for "AI Báo Cáo Chuyển Đổi".
Stores uploaded PDF/DOCX/HTML/TXT artifacts at `data/pdfs/{sha256[:2]}/{sha256}{ext}`
with strict path-containment verification and SHA-256 integrity checking.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any, Dict, Optional


def _default_base_dir() -> Path:
    env_dir = os.environ.get("DTI_STORAGE_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    return Path(__file__).resolve().parent.parent.parent / "data" / "pdfs"


def get_storage_root(storage_dir: Optional[str] = None) -> Path:
    root = Path(storage_dir) if storage_dir else _default_base_dir()
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def infer_document_media_type(filename: str = "report.pdf", raw_bytes: bytes = b"") -> str:
    fname = (filename or "").strip().lower()
    head = raw_bytes[:1024] if raw_bytes else b""
    if fname.endswith(".pdf") or b"%PDF" in head:
        return "application/pdf"
    if fname.endswith(".docx") or (raw_bytes[:4] == b"PK\x03\x04"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if fname.endswith((".html", ".htm")) or b"<html" in head.lower() or b"<!doctype html" in head.lower():
        return "text/html; charset=utf-8"
    return "text/plain; charset=utf-8"


def _safe_extension(filename: str, media_type: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext in {".pdf", ".docx", ".html", ".htm", ".txt", ".md"}:
        return ext
    if "pdf" in media_type:
        return ".pdf"
    if "wordprocessingml" in media_type:
        return ".docx"
    if "html" in media_type:
        return ".html"
    return ".txt"


def store_document_bytes(
    file_bytes: bytes,
    filename: str = "report.pdf",
    storage_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Deduplicates and writes uploaded document bytes into `{root}/{sha256[:2]}/{sha256}{ext}`.
    Returns metadata dictionary including `sha256`, `rel_path`, `abs_path`, `size_bytes`, `media_type`.
    """
    raw = bytes(file_bytes or b"")
    if not raw:
        raise ValueError("Cannot store empty document payload.")
    root = get_storage_root(storage_dir)
    digest = hashlib.sha256(raw).hexdigest()
    media_type = infer_document_media_type(filename, raw)
    ext = _safe_extension(filename, media_type)
    rel_path = f"{digest[:2]}/{digest}{ext}"
    target = (root / rel_path).resolve()
    if root not in target.parents:
        raise ValueError("Unsafe storage target path detected.")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(raw)
    return {
        "sha256": digest,
        "rel_path": rel_path,
        "abs_path": str(target),
        "size_bytes": len(raw),
        "media_type": media_type,
    }


def read_document_bytes(
    rel_path: str = "",
    expected_sha256: str = "",
    storage_dir: Optional[str] = None,
) -> Optional[bytes]:
    """Reads bytes cleanly from storage_root verifying containment and optional SHA-256 digest."""
    if not rel_path:
        return None
    root = get_storage_root(storage_dir)
    candidate = (root / rel_path).resolve()
    if root not in candidate.parents or not candidate.is_file():
        return None
    data = candidate.read_bytes()
    if expected_sha256:
        actual = hashlib.sha256(data).hexdigest()
        if actual != expected_sha256.strip().lower():
            return None
    return data


def get_storage_stats(storage_dir: Optional[str] = None) -> Dict[str, Any]:
    """Returns non-destructive summary counts of deduplicated files held in content-addressed storage."""
    root = get_storage_root(storage_dir)
    file_count = 0
    total_bytes = 0
    for item in root.rglob("*"):
        if item.is_file():
            file_count += 1
            try:
                total_bytes += item.stat().st_size
            except OSError:
                pass
    return {
        "storage_dir": str(root),
        "mode": os.environ.get("DTI_STORAGE_MODE", "dual"),
        "file_count": file_count,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024.0 * 1024.0), 3),
    }
