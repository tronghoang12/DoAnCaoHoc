"""SQLite Connection Factory, Schema Migrations, Triggers & Core Typed Helpers."""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

def _resolve_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _resolve_storage_dir(db_path: Optional[str] = None) -> Optional[str]:
    env_dir = os.environ.get("DTI_STORAGE_DIR", "").strip()
    if env_dir:
        return env_dir
    if db_path:
        return str(Path(db_path).resolve().parent / "source_files")
    return None


BASE_DIR = _resolve_base_dir()
DEFAULT_DB_PATH = BASE_DIR / "db" / "ai_bao_cao_chuyen_doi.sqlite"

FIELD_ORDER_18 = [
    "CX1", "CX2", "CX3",
    "ST1", "ST2", "ST3",
    "IN1", "IN2", "IN3",
    "OP1", "OP2", "OP3",
    "CU1", "CU2", "CU3",
    "DA1", "DA2", "DA3",
]

VALID_EXPERT_REVIEWED_STATUSES = ("ACCEPTED", "MODIFIED", "REJECTED", "INDEPENDENT_GOLD")
HUMAN_REVIEWED_STATUSES = ("ACCEPTED", "MODIFIED", "REJECTED")


def _opt_float(val: Any, digits: Optional[int] = None) -> Optional[float]:
    """Safely converts a value to float while preserving None and 0.0 accurately."""
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return round(f, digits) if digits is not None else f


def _opt_int(val: Any) -> Optional[int]:
    """Safely converts a value to int while preserving None and 0 accurately."""
    if val is None:
        return None
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return None


def _extract_faithfulness_pair(
    raw_score: Any,
    raw_rate: Any,
    overall_dict: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[float], Optional[float]]:
    """
    Returns (faithfulness_score [0.0..1.0], faithfulness_rate [0.0..100.0])
    preserving 0.0 and None without ever using `or 1.0` / `or 100.0`.
    """
    ov = overall_dict or {}
    fs = _opt_float(raw_score)
    fr = _opt_float(raw_rate)

    if fs is None and fr is None:
        fs = _opt_float(ov.get("faithfulness_score"))
        fr = _opt_float(ov.get("faithfulness_quote_rate_percent", ov.get("faithfulness_rate")))

    if fs is None and fr is None:
        return None, None

    if fs == 0.0 or fr == 0.0:
        return 0.0, 0.0

    if fs is not None:
        if fs <= 1.0:
            return round(fs, 4), round(fs * 100.0, 2)
        return round(fs / 100.0, 4), round(fs, 2)

    assert fr is not None
    if fr <= 1.0:
        return round(fr, 4), round(fr * 100.0, 2)
    return round(fr / 100.0, 4), round(fr, 2)


def _get_db_path(db_path: Optional[str] = None) -> Path:
    if db_path:
        p = Path(db_path)
    else:
        p = _resolve_base_dir() / "db" / "ai_bao_cao_chuyen_doi.sqlite"
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists() and not db_path and getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bundled_db = Path(meipass) / "db" / "ai_bao_cao_chuyen_doi.sqlite"
            if bundled_db.exists():
                try:
                    shutil.copy2(bundled_db, p)
                except Exception:
                    pass
    return p


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = _get_db_path(db_path)
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Optional[str] = None) -> None:
    """
    Initializes the SQLite database and creates `reports`, `indicator_scores`,
    and `indicator_review_history` tables if they do not exist.
    """
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    report_id TEXT PRIMARY KEY,
                    ticker TEXT,
                    company_name TEXT,
                    industry_id TEXT,
                    fiscal_year INTEGER,
                    analysis_status TEXT DEFAULT 'COMPLETED',
                    dti_ar_score REAL,
                    maturity_level TEXT,
                    reliability_rate REAL,
                    reliability_grade TEXT,
                    faithfulness_rate REAL,
                    faithfulness_score REAL,
                    report_json TEXT,
                    pages_json TEXT,
                    expert_scores_json TEXT,
                    updated_at TEXT
                )
                """
            )
            existing_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(reports)").fetchall()
            }
            if "analysis_status" not in existing_cols:
                conn.execute(
                    "ALTER TABLE reports ADD COLUMN analysis_status TEXT DEFAULT 'COMPLETED'"
                )
            if "faithfulness_score" not in existing_cols:
                conn.execute("ALTER TABLE reports ADD COLUMN faithfulness_score REAL")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS indicator_scores (
                    report_id TEXT NOT NULL,
                    field_code TEXT NOT NULL,
                    pillar_code TEXT,
                    ai_score INTEGER,
                    expert_score INTEGER,
                    score_suggested INTEGER,
                    score_final INTEGER,
                    status_flag TEXT,
                    expert_review_status TEXT DEFAULT 'PENDING',
                    reviewer_name TEXT,
                    reviewed_at TEXT,
                    review_version INTEGER DEFAULT 0,
                    expert_note TEXT,
                    field_reliability_score REAL,
                    quote_match_score REAL,
                    faithfulness_score REAL,
                    evidence_quote TEXT,
                    page_no INTEGER,
                    updated_at TEXT,
                    PRIMARY KEY (report_id, field_code)
                )
                """
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS indicator_review_history (
                    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_id TEXT NOT NULL,
                    field_code TEXT NOT NULL,
                    previous_ai_score INTEGER,
                    new_ai_score INTEGER,
                    expert_score INTEGER,
                    expert_review_status TEXT NOT NULL,
                    reviewer_name TEXT,
                    review_note TEXT,
                    review_version INTEGER DEFAULT 1,
                    created_at TEXT NOT NULL
                )
                """
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS report_source_files (
                    report_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    file_size INTEGER DEFAULT 0,
                    file_bytes BLOB NOT NULL,
                    sha256 TEXT,
                    storage_path TEXT,
                    uploaded_at TEXT NOT NULL
                )
                """
            )
            src_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(report_source_files)").fetchall()
            }
            if "sha256" not in src_cols:
                conn.execute("ALTER TABLE report_source_files ADD COLUMN sha256 TEXT")
            if "storage_path" not in src_cols:
                conn.execute("ALTER TABLE report_source_files ADD COLUMN storage_path TEXT")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS batch_jobs (
                    job_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    total_files INTEGER DEFAULT 0,
                    completed_files INTEGER DEFAULT 0,
                    failed_files INTEGER DEFAULT 0,
                    mode TEXT DEFAULT 'local_builtin',
                    industry_id TEXT DEFAULT 'CN',
                    results_json TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_delete_report_cascade
                AFTER DELETE ON reports
                BEGIN
                    DELETE FROM indicator_scores WHERE report_id = OLD.report_id;
                    DELETE FROM indicator_review_history WHERE report_id = OLD.report_id;
                END;
                """
            )

            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_delete_report_files_cascade
                AFTER DELETE ON reports
                BEGIN
                    DELETE FROM report_source_files WHERE report_id = OLD.report_id;
                END;
                """
            )
    finally:
        conn.close()
