"""Backwards-compatible facade for `backend.db.storage`."""

from backend.db.storage import (
    _default_base_dir,
    _safe_extension,
    get_storage_root,
    get_storage_stats,
    infer_document_media_type,
    read_document_bytes,
    store_document_bytes,
)

__all__ = [
    "_default_base_dir",
    "_safe_extension",
    "get_storage_root",
    "infer_document_media_type",
    "store_document_bytes",
    "read_document_bytes",
    "get_storage_stats",
]
