"""Original Uploaded Source File Persistence (`report_source_files` + SHA-256 Storage)."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from backend.db.connection import _resolve_storage_dir, get_connection, init_db

def save_report_source_file(
    report_id: str,
    file_bytes: bytes,
    filename: str,
    media_type: str = "application/pdf",
    db_path: Optional[str] = None,
) -> None:
    """Persists original uploaded report bytes to content-addressed storage & SQLite."""
    if not file_bytes:
        return
    from backend.storage import store_document_bytes

    init_db(db_path)
    raw = bytes(file_bytes)
    clean_name = Path(str(filename or f"{report_id}.pdf")).name or f"{report_id}.pdf"
    clean_type = str(media_type or "application/pdf")
    uploaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stored_meta = store_document_bytes(raw, filename=clean_name, storage_dir=_resolve_storage_dir(db_path))
    db_blob = b"" if os.environ.get("DTI_STORAGE_MODE", "dual").strip().lower() == "filesystem_only" else raw
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO report_source_files (
                    report_id, filename, media_type, file_size, file_bytes, sha256, storage_path, uploaded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(report_id) DO UPDATE SET
                    filename = excluded.filename,
                    media_type = excluded.media_type,
                    file_size = excluded.file_size,
                    file_bytes = excluded.file_bytes,
                    sha256 = excluded.sha256,
                    storage_path = excluded.storage_path,
                    uploaded_at = excluded.uploaded_at
                """,
                (
                    report_id,
                    clean_name,
                    clean_type,
                    len(raw),
                    sqlite3.Binary(db_blob),
                    stored_meta["sha256"],
                    stored_meta["rel_path"],
                    uploaded_at,
                ),
            )
    finally:
        conn.close()


def delete_report_source_file(report_id: str, db_path: Optional[str] = None) -> None:
    """Removes stored source file for a report (e.g. when replaced by raw pasted text)."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute("DELETE FROM report_source_files WHERE report_id = ?", (report_id,))
    finally:
        conn.close()


def get_report_source_file(
    report_id: str,
    db_path: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Returns stored original uploaded file dictionary including binary `file_bytes`, or None."""
    from backend.storage import read_document_bytes

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT report_id, filename, media_type, file_size, file_bytes, sha256, storage_path, uploaded_at
            FROM report_source_files
            WHERE report_id = ?
            """,
            (report_id,),
        ).fetchone()
        if not row:
            return None
        disk_bytes = read_document_bytes(
            rel_path=str(row["storage_path"] or ""),
            expected_sha256=str(row["sha256"] or ""),
            storage_dir=_resolve_storage_dir(db_path),
        )
        blob_bytes = bytes(row["file_bytes"]) if row["file_bytes"] else b""
        resolved_bytes = disk_bytes if disk_bytes else blob_bytes
        if not resolved_bytes:
            return None
        return {
            "report_id": row["report_id"],
            "filename": row["filename"],
            "media_type": row["media_type"],
            "file_size": int(row["file_size"] or len(resolved_bytes)),
            "file_bytes": resolved_bytes,
            "sha256": row["sha256"],
            "storage_path": row["storage_path"],
            "uploaded_at": row["uploaded_at"],
        }
    finally:
        conn.close()


def _get_source_file_meta_map(db_path: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """Returns lightweight source-file metadata per report_id without loading BLOB bytes."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT report_id, filename, media_type, file_size, uploaded_at FROM report_source_files"
        ).fetchall()
        return {
            str(r["report_id"]): {
                "filename": r["filename"],
                "media_type": r["media_type"],
                "file_size": int(r["file_size"] or 0),
                "uploaded_at": r["uploaded_at"],
            }
            for r in rows
        }
    finally:
        conn.close()
