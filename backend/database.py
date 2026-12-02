"""
SQLite Database Layer for "AI Báo Cáo Chuyển Đổi" (MP Transformation).
Stores analyzed annual reports, 18 DTI indicator labels, PDF pages, expert HITL reviews,
review audit history (`indicator_review_history`), dynamically recalculates objective
Entropy weights across the corpus, and computes System Validation Metrics (Table 3.5).
Strictly separates AI vs Expert scores, automated `status_flag` vs human `expert_review_status`,
and preserves `0.0` vs `None` (`NULL`) without fallback constants.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _resolve_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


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


def _extract_18_score_dict(
    labeled_18_indicators: List[Dict[str, Any]],
    score_key: str = "score_suggested",
) -> Optional[Dict[str, Optional[int]]]:
    """
    Extracts a mapping from field_code -> score (0..3 or None).
    Returns None if all 18 indicators are None (e.g. INSUFFICIENT_DATA).
    """
    scores: Dict[str, Optional[int]] = {}
    by_code = {item.get("field_code"): item for item in (labeled_18_indicators or [])}
    all_none = True
    for code in FIELD_ORDER_18:
        item = by_code.get(code, {})
        val = item.get(score_key)
        if val is None and score_key == "score_suggested":
            val = item.get("ai_score")
        elif val is None and score_key == "ai_score":
            val = item.get("score_suggested")
        elif val is None and score_key == "score_final":
            val = item.get("expert_score")
            if val is None:
                val = item.get("score_suggested", item.get("ai_score"))
        parsed = _opt_int(val)
        if parsed is not None:
            all_none = False
        scores[code] = parsed
    if all_none:
        return None
    return scores


def _extract_reviewed_expert_score_dict(
    labeled_18_indicators: List[Dict[str, Any]],
) -> Optional[Dict[str, int]]:
    """
    Returns a 18-field score dictionary ONLY if at least one field has a valid
    independent/human expert review (`expert_review_status` in VALID_EXPERT_REVIEWED_STATUSES
    and `expert_score is not None`). Otherwise returns None.
    """
    by_code = {item.get("field_code"): item for item in (labeled_18_indicators or [])}
    has_any_reviewed = False
    scores: Dict[str, int] = {}
    for code in FIELD_ORDER_18:
        item = by_code.get(code, {})
        rev_status = str(item.get("expert_review_status") or "PENDING").upper()
        exp_val = _opt_int(item.get("expert_score"))
        ai_val = _opt_int(item.get("ai_score", item.get("score_suggested")))
        if exp_val is not None and rev_status in VALID_EXPERT_REVIEWED_STATUSES:
            has_any_reviewed = True
            scores[code] = exp_val
        else:
            scores[code] = ai_val if ai_val is not None else 0
    return scores if has_any_reviewed else None


def _recalculate_all_reports_entropy_weights(db_path: Optional[str] = None) -> None:
    """
    Dynamically recalculates objective Entropy weights and combined AHP-Entropy weights
    across all readable stored reports in SQLite, updating each report's weights and DTI_AR scores.
    Preserves None for unreadable / INSUFFICIENT_DATA reports and pending expert scores.
    """
    from backend.weighting_reliability import (
        compute_combined_weights_18,
        compute_dti_ar_score,
    )

    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT report_id, analysis_status, report_json, expert_scores_json FROM reports"
        ).fetchall()
        if not rows:
            return

        parsed_rows = []
        score_matrix: List[Dict[str, Optional[float]]] = []
        for row in rows:
            r_json = json.loads(row["report_json"]) if row["report_json"] else {}
            e_json = json.loads(row["expert_scores_json"]) if row["expert_scores_json"] else {}
            indicators = r_json.get("labeled_18_indicators", [])
            meta = r_json.get("report_metadata", {})
            a_status = str(
                row["analysis_status"]
                or meta.get("analysis_status")
                or "COMPLETED"
            ).upper()
            s_dict = _extract_18_score_dict(indicators, score_key="score_suggested")
            if a_status != "INSUFFICIENT_DATA" and s_dict is not None:
                score_matrix.append(
                    {k: (float(v) if v is not None else 0.0) for k, v in s_dict.items()}
                )
            parsed_rows.append((row["report_id"], a_status, r_json, e_json))

        combined_weights = compute_combined_weights_18(
            reports_score_matrix=score_matrix if score_matrix else None, alpha=0.5
        )

        with conn:
            for report_id, a_status, r_json, e_json in parsed_rows:
                indicators = r_json.get("labeled_18_indicators", [])
                for item in indicators:
                    fc = item.get("field_code")
                    if fc in combined_weights:
                        w_info = combined_weights[fc]
                        if isinstance(w_info, dict):
                            item["weight_ahp"] = round(float(w_info.get("weight_ahp", 1.0 / 18)), 6)
                            item["weight_entropy"] = round(float(w_info.get("weight_entropy", 1.0 / 18)), 6)
                            item["weight_combined"] = round(float(w_info.get("weight_combined", 1.0 / 18)), 6)

                ai_scores_map = _extract_18_score_dict(indicators, score_key="score_suggested")
                overall = r_json.setdefault("overall_evaluation", {})

                if a_status == "INSUFFICIENT_DATA" or ai_scores_map is None:
                    overall["dti_ar_score_100"] = None
                    overall["dti_ar_score"] = None
                    overall["dti_ar_score_3"] = None
                    overall["dti_ar_score_final"] = None
                    overall["maturity_level"] = "Chưa đủ dữ liệu (INSUFFICIENT_DATA)"
                    overall["maturity_level_final"] = "Chưa đủ dữ liệu (INSUFFICIENT_DATA)"
                    dti_score_to_store = None
                    maturity_to_store = "Chưa đủ dữ liệu (INSUFFICIENT_DATA)"
                else:
                    ai_dti = compute_dti_ar_score(ai_scores_map, combined_weights)
                    overall["dti_ar_score_100"] = ai_dti.get("dti_ar_score_100")
                    overall["dti_ar_score"] = ai_dti.get("dti_ar_score_100")
                    overall["dti_ar_score_3"] = ai_dti.get("dti_ar_score_3")
                    overall["maturity_level"] = ai_dti.get("maturity_level", "")
                    overall["pillar_scores"] = ai_dti.get("pillar_scores", {})

                    reviewed_exp_map = _extract_reviewed_expert_score_dict(indicators)
                    if reviewed_exp_map is not None:
                        final_dti = compute_dti_ar_score(reviewed_exp_map, combined_weights)
                        overall["dti_ar_score_final"] = final_dti.get("dti_ar_score_100")
                        overall["maturity_level_final"] = final_dti.get("maturity_level", "")
                        overall["pillar_scores_final"] = final_dti.get("pillar_scores", {})
                    else:
                        overall["dti_ar_score_final"] = None
                        overall["maturity_level_final"] = "Chờ chuyên gia duyệt (PENDING)"
                        overall["pillar_scores_final"] = {}

                    dti_score_to_store = _opt_float(overall["dti_ar_score_100"], 2)
                    maturity_to_store = str(overall["maturity_level"])

                conn.execute(
                    """
                    UPDATE reports
                    SET dti_ar_score = ?,
                        maturity_level = ?,
                        report_json = ?
                    WHERE report_id = ?
                    """,
                    (
                        dti_score_to_store,
                        maturity_to_store,
                        json.dumps(r_json, ensure_ascii=False),
                        report_id,
                    ),
                )
    finally:
        conn.close()


def get_review_history(
    report_id: str,
    field_code: Optional[str] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Returns audit history entries from `indicator_review_history` for a report."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        if field_code:
            rows = conn.execute(
                """
                SELECT history_id, report_id, field_code, previous_ai_score, new_ai_score,
                       expert_score, expert_review_status, reviewer_name, review_note,
                       review_version, created_at
                FROM indicator_review_history
                WHERE report_id = ? AND field_code = ?
                ORDER BY history_id ASC
                """,
                (report_id, field_code.upper()),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT history_id, report_id, field_code, previous_ai_score, new_ai_score,
                       expert_score, expert_review_status, reviewer_name, review_note,
                       review_version, created_at
                FROM indicator_review_history
                WHERE report_id = ?
                ORDER BY history_id ASC
                """,
                (report_id,),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def save_analyzed_report(
    result_dict: Dict[str, Any],
    pages: Optional[List[Dict[str, Any]]] = None,
    expert_scores: Optional[Dict[str, Optional[int]]] = None,
    db_path: Optional[str] = None,
    recalculate_entropy: bool = True,
    reviewer_name: Optional[str] = None,
    reviewed_at: Optional[str] = None,
    expert_review_status: Optional[str] = None,
    source_file_bytes: Optional[bytes] = None,
    source_filename: Optional[str] = None,
    source_media_type: Optional[str] = None,
    clear_source_file: bool = False,
) -> Dict[str, Any]:
    """
    Saves an analyzed report result dictionary, extracted pages, and optional independent expert
    scores into `reports` and `indicator_scores` in SQLite.
    - Never copies `ai_score` into `expert_score` when `expert_scores` is None (`expert_score = None`, `expert_review_status = 'PENDING'`).
    - On re-analysis of an existing report, preserves any prior human expert reviews (`ACCEPTED`, `MODIFIED`, `REJECTED`)
      and logs an audit entry in `indicator_review_history`.
    """
    init_db(db_path)
    from backend.dti_schema import MATURITY_LABELS

    meta = result_dict.setdefault("report_metadata", {})
    overall = result_dict.setdefault("overall_evaluation", {})
    indicators = result_dict.get("labeled_18_indicators", [])

    report_id = (
        result_dict.get("report_id")
        or meta.get("report_id")
        or f"{meta.get('ticker', 'DN')}_{meta.get('fiscal_year', 2024)}"
    )
    meta["report_id"] = report_id
    result_dict["report_id"] = report_id

    ticker = str(meta.get("ticker", "N/A")).upper()
    company_name = str(meta.get("company_name", ticker))
    industry_id = str(meta.get("industry_id", "CN")).upper()
    fiscal_year = int(meta.get("fiscal_year", 2024))
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Inspect existing indicator rows in DB to preserve human expert reviews on re-analysis
    existing_human_reviews: Dict[str, Dict[str, Any]] = {}
    conn = get_connection(db_path)
    try:
        existing_ind_rows = conn.execute(
            "SELECT * FROM indicator_scores WHERE report_id = ?",
            (report_id,),
        ).fetchall()
        for r in existing_ind_rows:
            r_dict = dict(r)
            fc = str(r_dict.get("field_code") or "").upper()
            rev_st = str(r_dict.get("expert_review_status") or "PENDING").upper()
            if fc and rev_st in HUMAN_REVIEWED_STATUSES and r_dict.get("expert_score") is not None:
                existing_human_reviews[fc] = r_dict

        if not existing_human_reviews:
            existing_rep = conn.execute(
                "SELECT report_json FROM reports WHERE report_id = ?",
                (report_id,),
            ).fetchone()
            if existing_rep and existing_rep["report_json"]:
                old_json = json.loads(existing_rep["report_json"])
                for old_item in old_json.get("labeled_18_indicators", []):
                    fc = str(old_item.get("field_code") or "").upper()
                    rev_st = str(old_item.get("expert_review_status") or "PENDING").upper()
                    exp_s = _opt_int(old_item.get("expert_score"))
                    if fc and rev_st in HUMAN_REVIEWED_STATUSES and exp_s is not None:
                        existing_human_reviews[fc] = {
                            "field_code": fc,
                            "ai_score": _opt_int(old_item.get("ai_score", old_item.get("score_suggested"))),
                            "expert_score": exp_s,
                            "expert_review_status": rev_st,
                            "reviewer_name": old_item.get("reviewer_name") or old_item.get("reviewed_by"),
                            "reviewed_at": old_item.get("reviewed_at"),
                            "review_version": int(old_item.get("review_version") or 1),
                            "expert_note": old_item.get("expert_note") or old_item.get("expert_comment") or "",
                        }
    finally:
        conn.close()

    normalized_expert_input: Dict[str, Optional[int]] = {}
    if expert_scores is not None:
        for k, v in expert_scores.items():
            normalized_expert_input[str(k).upper()] = _opt_int(v)

    stored_expert_scores: Dict[str, Optional[int]] = {}
    history_entries_to_insert: List[Tuple[Any, ...]] = []

    analysis_status = str(
        meta.get("analysis_status")
        or result_dict.get("analysis_status")
        or "COMPLETED"
    ).upper()

    for item in indicators:
        fc = str(item.get("field_code") or "").upper()
        if not fc:
            continue

        raw_ai = item.get("ai_score") if "ai_score" in item else item.get("score_suggested")
        if analysis_status == "INSUFFICIENT_DATA":
            ai_score_val: Optional[int] = None
        else:
            ai_score_val = _opt_int(raw_ai)

        item["ai_score"] = ai_score_val
        item["score_suggested"] = ai_score_val

        # Automated verification status_flag (separate from human expert_review_status)
        auto_flag = str(
            item.get("status_flag")
            or (item.get("reliability_breakdown") or {}).get("status_flag")
            or ("INSUFFICIENT_DATA" if ai_score_val is None else "NO_EVIDENCE")
        ).upper()
        item["status_flag"] = auto_flag

        if fc in existing_human_reviews:
            # Preserve prior human expert decision on re-analysis
            prev = existing_human_reviews[fc]
            exp_val = _opt_int(prev["expert_score"])
            rev_status = str(prev["expert_review_status"]).upper()
            rev_name = str(prev.get("reviewer_name") or "Chuyên gia MP Transformation")
            rev_time = str(prev.get("reviewed_at") or updated_at)
            rev_ver = int(prev.get("review_version") or 1)
            rev_note = str(prev.get("expert_note") or "")
            prev_ai_val = _opt_int(prev.get("ai_score"))

            item["expert_score"] = exp_val
            item["expert_ground_truth_score"] = exp_val
            item["score_final"] = exp_val if exp_val is not None else ai_score_val
            item["maturity_label_final"] = (
                MATURITY_LABELS.get(exp_val, item.get("maturity_label", ""))
                if exp_val is not None
                else item.get("maturity_label", "")
            )
            item["expert_review_status"] = rev_status
            item["reviewer_name"] = rev_name
            item["reviewed_by"] = rev_name
            item["reviewed_at"] = rev_time
            item["review_version"] = rev_ver
            item["expert_note"] = rev_note
            item["expert_comment"] = rev_note
            stored_expert_scores[fc] = exp_val

            history_entries_to_insert.append(
                (
                    report_id,
                    fc,
                    prev_ai_val,
                    ai_score_val,
                    exp_val,
                    rev_status,
                    rev_name,
                    rev_note or "Bảo toàn kết quả thẩm định chuyên gia khi phân tích lại",
                    rev_ver,
                    updated_at,
                )
            )
        elif fc in normalized_expert_input and normalized_expert_input[fc] is not None:
            exp_val = normalized_expert_input[fc]
            assert exp_val is not None
            rev_status = str(
                expert_review_status
                or (
                    item.get("expert_review_status")
                    if str(item.get("expert_review_status") or "").upper() in VALID_EXPERT_REVIEWED_STATUSES
                    else "INDEPENDENT_GOLD"
                )
            ).upper()
            rev_name = str(
                reviewer_name
                or item.get("reviewer_name")
                or item.get("reviewed_by")
                or "Hội đồng Chuyên gia Độc lập DTI"
            )
            rev_time = str(reviewed_at or item.get("reviewed_at") or updated_at)
            rev_ver = int(item.get("review_version") or 1)
            rev_note = str(
                item.get("expert_note")
                or item.get("expert_comment")
                or "Nhãn chuẩn đối sánh độc lập (Benchmark Gold Standard)"
            )

            item["expert_score"] = exp_val
            item["expert_ground_truth_score"] = exp_val
            item["score_final"] = exp_val
            item["maturity_label_final"] = MATURITY_LABELS.get(exp_val, item.get("maturity_label", ""))
            item["expert_review_status"] = rev_status
            item["reviewer_name"] = rev_name
            item["reviewed_by"] = rev_name
            item["reviewed_at"] = rev_time
            item["review_version"] = rev_ver
            item["expert_note"] = rev_note
            item["expert_comment"] = rev_note
            stored_expert_scores[fc] = exp_val
        else:
            # Unreviewed indicator: expert_score MUST be None and status MUST be PENDING
            item["expert_score"] = None
            item["expert_ground_truth_score"] = None
            item["score_final"] = ai_score_val
            item["expert_review_status"] = "PENDING"
            item["reviewer_name"] = None
            item["reviewed_by"] = None
            item["reviewed_at"] = None
            item["review_version"] = 0
            item["expert_note"] = ""
            item["expert_comment"] = ""
            stored_expert_scores[fc] = None

    raw_dti = overall.get("dti_ar_score_100", overall.get("dti_ar_score"))
    if analysis_status == "INSUFFICIENT_DATA" or raw_dti is None:
        dti_ar_score: Optional[float] = None
        overall["dti_ar_score_100"] = None
        overall["dti_ar_score"] = None
        maturity_level = str(overall.get("maturity_level") or "Chưa đủ dữ liệu (INSUFFICIENT_DATA)")
    else:
        dti_ar_score = _opt_float(raw_dti, 2)
        maturity_level = str(overall.get("maturity_level") or "Mức 0 - Chưa chuyển đổi số")

    reliability_rate = _opt_float(
        overall.get("report_reliability_rate_percent", overall.get("report_reliability")), 2
    )
    if reliability_rate is None:
        reliability_rate = 0.0
    reliability_grade = str(overall.get("reliability_grade") or "Hạng C - Cần chuyên gia rà soát")

    faithfulness_score, faithfulness_rate = _extract_faithfulness_pair(
        overall.get("faithfulness_score"),
        overall.get("faithfulness_quote_rate_percent", overall.get("faithfulness_rate")),
        overall,
    )
    overall["faithfulness_score"] = faithfulness_score
    overall["faithfulness_quote_rate_percent"] = faithfulness_rate

    result_dict["updated_at"] = updated_at
    meta["analysis_status"] = analysis_status

    has_new_source_bytes = bool(source_file_bytes)
    clean_source_name = (
        Path(str(source_filename or f"{report_id}.pdf")).name if has_new_source_bytes else None
    )
    clean_source_type = (
        str(source_media_type or "application/pdf") if has_new_source_bytes else None
    )

    conn = get_connection(db_path)
    try:
        with conn:
            if has_new_source_bytes:
                assert source_file_bytes is not None
                from backend.storage import store_document_bytes

                raw_source = bytes(source_file_bytes)
                stored_meta = store_document_bytes(
                    raw_source,
                    filename=str(clean_source_name or f"{report_id}.pdf"),
                    storage_dir=_resolve_storage_dir(db_path),
                )
                db_blob = (
                    b""
                    if os.environ.get("DTI_STORAGE_MODE", "dual").strip().lower() == "filesystem_only"
                    else raw_source
                )
                meta["source_filename"] = clean_source_name
                meta["source_media_type"] = clean_source_type
                meta["source_sha256"] = stored_meta["sha256"]
                meta["source_storage_path"] = stored_meta["rel_path"]
                meta["has_original_file"] = True
                meta["has_original_pdf"] = (
                    clean_source_type == "application/pdf"
                    or raw_source[:1024].find(b"%PDF") != -1
                )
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
                        clean_source_name,
                        clean_source_type,
                        len(raw_source),
                        sqlite3.Binary(db_blob),
                        stored_meta["sha256"],
                        stored_meta["rel_path"],
                        updated_at,
                    ),
                )
            elif clear_source_file:
                meta["source_filename"] = None
                meta["source_media_type"] = None
                meta["has_original_file"] = False
                meta["has_original_pdf"] = False
                conn.execute("DELETE FROM report_source_files WHERE report_id = ?", (report_id,))
            else:
                prev_src = conn.execute(
                    "SELECT filename, media_type FROM report_source_files WHERE report_id = ?",
                    (report_id,),
                ).fetchone()
                if prev_src:
                    meta["source_filename"] = prev_src["filename"]
                    meta["source_media_type"] = prev_src["media_type"]
                    meta["has_original_file"] = True
                    meta["has_original_pdf"] = str(prev_src["media_type"] or "") == "application/pdf"

            conn.execute(
                """
                INSERT INTO reports (
                    report_id, ticker, company_name, industry_id, fiscal_year,
                    analysis_status, dti_ar_score, maturity_level, reliability_rate, reliability_grade,
                    faithfulness_rate, faithfulness_score, report_json, pages_json, expert_scores_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(report_id) DO UPDATE SET
                    ticker = excluded.ticker,
                    company_name = excluded.company_name,
                    industry_id = excluded.industry_id,
                    fiscal_year = excluded.fiscal_year,
                    analysis_status = excluded.analysis_status,
                    dti_ar_score = excluded.dti_ar_score,
                    maturity_level = excluded.maturity_level,
                    reliability_rate = excluded.reliability_rate,
                    reliability_grade = excluded.reliability_grade,
                    faithfulness_rate = excluded.faithfulness_rate,
                    faithfulness_score = excluded.faithfulness_score,
                    report_json = excluded.report_json,
                    pages_json = excluded.pages_json,
                    expert_scores_json = excluded.expert_scores_json,
                    updated_at = excluded.updated_at
                """,
                (
                    report_id,
                    ticker,
                    company_name,
                    industry_id,
                    fiscal_year,
                    analysis_status,
                    dti_ar_score,
                    maturity_level,
                    reliability_rate,
                    reliability_grade,
                    faithfulness_rate,
                    faithfulness_score,
                    json.dumps(result_dict, ensure_ascii=False),
                    json.dumps(pages or [], ensure_ascii=False),
                    json.dumps(stored_expert_scores, ensure_ascii=False),
                    updated_at,
                ),
            )

            for item in indicators:
                fc = str(item.get("field_code") or "").upper()
                if not fc:
                    continue
                q_match = _opt_float(item.get("quote_match_score"), 4)
                conn.execute(
                    """
                    INSERT INTO indicator_scores (
                        report_id, field_code, pillar_code, ai_score, expert_score,
                        score_suggested, score_final, status_flag, expert_review_status,
                        reviewer_name, reviewed_at, review_version, expert_note,
                        field_reliability_score, quote_match_score, faithfulness_score,
                        evidence_quote, page_no, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(report_id, field_code) DO UPDATE SET
                        pillar_code = excluded.pillar_code,
                        ai_score = excluded.ai_score,
                        expert_score = excluded.expert_score,
                        score_suggested = excluded.score_suggested,
                        score_final = excluded.score_final,
                        status_flag = excluded.status_flag,
                        expert_review_status = excluded.expert_review_status,
                        reviewer_name = excluded.reviewer_name,
                        reviewed_at = excluded.reviewed_at,
                        review_version = excluded.review_version,
                        expert_note = excluded.expert_note,
                        field_reliability_score = excluded.field_reliability_score,
                        quote_match_score = excluded.quote_match_score,
                        faithfulness_score = excluded.faithfulness_score,
                        evidence_quote = excluded.evidence_quote,
                        page_no = excluded.page_no,
                        updated_at = excluded.updated_at
                    """,
                    (
                        report_id,
                        fc,
                        str(item.get("pillar_code") or fc[:2]),
                        _opt_int(item.get("ai_score")),
                        _opt_int(item.get("expert_score")),
                        _opt_int(item.get("score_suggested")),
                        _opt_int(item.get("score_final")),
                        str(item.get("status_flag") or "NO_EVIDENCE"),
                        str(item.get("expert_review_status") or "PENDING"),
                        item.get("reviewer_name"),
                        item.get("reviewed_at"),
                        int(item.get("review_version") or 0),
                        str(item.get("expert_note") or ""),
                        _opt_float(item.get("field_reliability_score"), 4),
                        q_match,
                        q_match,
                        str(item.get("evidence_quote") or ""),
                        _opt_int(item.get("page_no")),
                        updated_at,
                    ),
                )

            for h_entry in history_entries_to_insert:
                conn.execute(
                    """
                    INSERT INTO indicator_review_history (
                        report_id, field_code, previous_ai_score, new_ai_score,
                        expert_score, expert_review_status, reviewer_name,
                        review_note, review_version, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    h_entry,
                )
    finally:
        conn.close()

    if recalculate_entropy:
        _recalculate_all_reports_entropy_weights(db_path)

    return get_report_detail(report_id, db_path=db_path) or result_dict


def seed_default_sample_reports(
    force: bool = False,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    On startup, if `reports` table is empty (or `force=True`), automatically analyzes and saves
    all 6 sample reports from `backend.pdf_processor.SAMPLE_REPORTS` using `analyze_report_pipeline`,
    attaching independent expert benchmark annotations (`INDEPENDENT_GOLD`).
    """
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM reports").fetchone()
        count = int(row["cnt"]) if row else 0
    finally:
        conn.close()

    if count >= 6 and not force:
        return get_all_reports_summary(db_path=db_path)

    from backend.pdf_processor import SAMPLE_REPORTS
    from backend.rag_llm_engine import analyze_report_pipeline

    samples = (
        list(SAMPLE_REPORTS.values())
        if isinstance(SAMPLE_REPORTS, dict)
        else list(SAMPLE_REPORTS)
    )

    existing_scores: List[Dict[str, float]] = [
        {k: float(v) for k, v in s.get("expert_ground_truth_scores", {}).items()}
        for s in samples
        if s.get("expert_ground_truth_scores")
    ]

    for sample in samples:
        pages = sample.get("pages", [])
        metadata = {
            "report_id": sample.get("report_id"),
            "ticker": sample.get("ticker"),
            "company_name": sample.get("company_name"),
            "industry_id": sample.get("industry_id"),
            "fiscal_year": sample.get("fiscal_year"),
        }
        expert_gt = dict(sample.get("expert_ground_truth_scores") or {})
        result_dict = analyze_report_pipeline(
            pages=pages,
            metadata=metadata,
            mode="local_builtin",
            existing_reports_scores=existing_scores,
        )
        save_analyzed_report(
            result_dict=result_dict,
            pages=pages,
            expert_scores=expert_gt if expert_gt else None,
            db_path=db_path,
            recalculate_entropy=False,
            reviewer_name="Hội đồng Chuyên gia Độc lập DTI" if expert_gt else None,
            reviewed_at="2025-01-15T09:00:00Z" if expert_gt else None,
            expert_review_status="INDEPENDENT_GOLD" if expert_gt else None,
        )

    _recalculate_all_reports_entropy_weights(db_path)
    return get_all_reports_summary(db_path=db_path)


def get_all_reports_summary(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Returns summary metadata and KPI scores for all analyzed reports in SQLite."""
    init_db(db_path)
    from backend.dti_schema import INDUSTRIES

    src_meta_map = _get_source_file_meta_map(db_path)

    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT report_id, ticker, company_name, industry_id, fiscal_year,
                   analysis_status, dti_ar_score, maturity_level, reliability_rate,
                   reliability_grade, faithfulness_rate, faithfulness_score,
                   report_json, expert_scores_json, updated_at
            FROM reports
            ORDER BY CASE industry_id WHEN 'NH' THEN 1 WHEN 'CN' THEN 2 WHEN 'SX' THEN 3 ELSE 4 END,
                     fiscal_year DESC, ticker ASC
            """
        ).fetchall()

        summaries: List[Dict[str, Any]] = []
        for row in rows:
            r_json = json.loads(row["report_json"]) if row["report_json"] else {}
            overall = r_json.get("overall_evaluation", {})
            meta = r_json.get("report_metadata", {})
            industry_id = row["industry_id"]
            a_status = str(
                row["analysis_status"]
                or meta.get("analysis_status")
                or "COMPLETED"
            ).upper()

            dti_val = (
                None
                if a_status == "INSUFFICIENT_DATA" and row["dti_ar_score"] is None
                else _opt_float(
                    row["dti_ar_score"]
                    if row["dti_ar_score"] is not None
                    else overall.get("dti_ar_score_100"),
                    2,
                )
            )
            dti_final_val = _opt_float(overall.get("dti_ar_score_final"), 2)
            rel_val = _opt_float(
                row["reliability_rate"]
                if row["reliability_rate"] is not None
                else overall.get("report_reliability_rate_percent"),
                2,
            )
            f_score, f_rate = _extract_faithfulness_pair(
                row["faithfulness_score"], row["faithfulness_rate"], overall
            )

            summaries.append(
                {
                    "report_id": row["report_id"],
                    "ticker": row["ticker"],
                    "company_name": row["company_name"],
                    "industry_id": industry_id,
                    "industry_name": INDUSTRIES.get(industry_id, meta.get("industry_name", industry_id)),
                    "fiscal_year": row["fiscal_year"],
                    "analysis_status": a_status,
                    "dti_ar_score": dti_val,
                    "dti_ar_score_100": dti_val,
                    "dti_ar_score_final": dti_final_val,
                    "maturity_level": row["maturity_level"],
                    "reliability_rate": rel_val,
                    "report_reliability_rate_percent": rel_val,
                    "reliability_grade": row["reliability_grade"],
                    "faithfulness_rate": f_rate,
                    "faithfulness_score": f_score,
                    "faithfulness_quote_rate_percent": f_rate,
                    "verified_fields_count": int(overall.get("verified_fields_count", 0)),
                    "fields_requiring_review": overall.get("fields_requiring_review", []),
                    "pillar_scores": overall.get("pillar_scores", {}),
                    "total_pages": int(meta.get("total_pages", 0)),
                    "total_chunks": int(meta.get("total_chunks", 0)),
                    "relevant_chunks_count": int(meta.get("relevant_chunks_count", 0)),
                    "source_filename": (
                        src_meta_map[row["report_id"]]["filename"]
                        if row["report_id"] in src_meta_map
                        else meta.get("source_filename")
                    ),
                    "has_original_file": row["report_id"] in src_meta_map,
                    "has_original_pdf": (
                        row["report_id"] in src_meta_map
                        and str(src_meta_map[row["report_id"]].get("media_type") or "") == "application/pdf"
                    ),
                    "updated_at": row["updated_at"],
                }
            )
        return summaries
    finally:
        conn.close()


def get_report_detail(
    report_id: str,
    db_path: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Returns the full detail for a specific report including 18 labeled indicators, review history, and PDF pages."""
    init_db(db_path)
    from backend.dti_schema import INDUSTRIES

    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT report_id, ticker, company_name, industry_id, fiscal_year,
                   analysis_status, dti_ar_score, maturity_level, reliability_rate,
                   reliability_grade, faithfulness_rate, faithfulness_score,
                   report_json, pages_json, expert_scores_json, updated_at
            FROM reports
            WHERE report_id = ?
            """,
            (report_id,),
        ).fetchone()
        if not row:
            return None

        ind_rows = conn.execute(
            "SELECT * FROM indicator_scores WHERE report_id = ?",
            (report_id,),
        ).fetchall()
        ind_db_map = {str(r["field_code"]).upper(): dict(r) for r in ind_rows}

        hist_rows = conn.execute(
            """
            SELECT history_id, report_id, field_code, previous_ai_score, new_ai_score,
                   expert_score, expert_review_status, reviewer_name, review_note,
                   review_version, created_at
            FROM indicator_review_history
            WHERE report_id = ?
            ORDER BY history_id ASC
            """,
            (report_id,),
        ).fetchall()
        review_history = [dict(h) for h in hist_rows]

        src_row = conn.execute(
            "SELECT filename, media_type, file_size, uploaded_at FROM report_source_files WHERE report_id = ?",
            (report_id,),
        ).fetchone()
    finally:
        conn.close()

    r_json = json.loads(row["report_json"]) if row["report_json"] else {}
    pages = json.loads(row["pages_json"]) if row["pages_json"] else []
    expert_scores = json.loads(row["expert_scores_json"]) if row["expert_scores_json"] else {}

    meta = r_json.setdefault("report_metadata", {})
    overall = r_json.setdefault("overall_evaluation", {})
    meta.setdefault("report_id", row["report_id"])
    meta.setdefault("ticker", row["ticker"])
    meta.setdefault("company_name", row["company_name"])
    meta.setdefault("industry_id", row["industry_id"])
    meta.setdefault("industry_name", INDUSTRIES.get(row["industry_id"], row["industry_id"]))
    meta.setdefault("fiscal_year", row["fiscal_year"])
    if src_row:
        meta["source_filename"] = src_row["filename"]
        meta["source_media_type"] = src_row["media_type"]
        meta["source_file_size"] = int(src_row["file_size"] or 0)
        meta["has_original_file"] = True
        meta["has_original_pdf"] = str(src_row["media_type"] or "") == "application/pdf"
    else:
        meta.setdefault("has_original_file", False)
        meta.setdefault("has_original_pdf", False)

    a_status = str(
        row["analysis_status"]
        or meta.get("analysis_status")
        or "COMPLETED"
    ).upper()
    meta["analysis_status"] = a_status

    # Sync indicator_scores table fields and per-field review history into labeled_18_indicators
    hist_by_field: Dict[str, List[Dict[str, Any]]] = {}
    for h in review_history:
        fc_h = str(h.get("field_code") or "").upper()
        hist_by_field.setdefault(fc_h, []).append(h)

    synced_expert_scores: Dict[str, Optional[int]] = {}
    for item in r_json.get("labeled_18_indicators", []):
        fc = str(item.get("field_code") or "").upper()
        if fc in ind_db_map:
            db_ind = ind_db_map[fc]
            ai_s = _opt_int(db_ind.get("ai_score"))
            exp_s = _opt_int(db_ind.get("expert_score"))
            rev_st = str(db_ind.get("expert_review_status") or "PENDING").upper()
            if rev_st not in VALID_EXPERT_REVIEWED_STATUSES:
                exp_s = None
                rev_st = "PENDING"
            item["ai_score"] = ai_s
            item["score_suggested"] = ai_s
            item["expert_score"] = exp_s
            item["expert_ground_truth_score"] = exp_s
            item["score_final"] = exp_s if exp_s is not None else ai_s
            item["status_flag"] = str(db_ind.get("status_flag") or item.get("status_flag") or "NO_EVIDENCE")
            item["expert_review_status"] = rev_st
            item["reviewer_name"] = db_ind.get("reviewer_name")
            item["reviewed_by"] = db_ind.get("reviewer_name")
            item["reviewed_at"] = db_ind.get("reviewed_at")
            item["review_version"] = int(db_ind.get("review_version") or 0)
            item["expert_note"] = str(db_ind.get("expert_note") or "")
            item["expert_comment"] = str(db_ind.get("expert_note") or "")
            synced_expert_scores[fc] = exp_s
        else:
            rev_st = str(item.get("expert_review_status") or "PENDING").upper()
            exp_s = _opt_int(item.get("expert_score"))
            if rev_st not in VALID_EXPERT_REVIEWED_STATUSES:
                exp_s = None
                rev_st = "PENDING"
            item["expert_score"] = exp_s
            item["expert_review_status"] = rev_st
            synced_expert_scores[fc] = exp_s
        item["review_history"] = hist_by_field.get(fc, [])

    dti_val = (
        None
        if a_status == "INSUFFICIENT_DATA" and row["dti_ar_score"] is None
        else _opt_float(
            row["dti_ar_score"]
            if row["dti_ar_score"] is not None
            else overall.get("dti_ar_score_100"),
            2,
        )
    )
    rel_val = _opt_float(
        row["reliability_rate"]
        if row["reliability_rate"] is not None
        else overall.get("report_reliability_rate_percent"),
        2,
    )
    f_score, f_rate = _extract_faithfulness_pair(
        row["faithfulness_score"], row["faithfulness_rate"], overall
    )
    overall["faithfulness_score"] = f_score
    overall["faithfulness_quote_rate_percent"] = f_rate

    r_json["report_id"] = row["report_id"]
    r_json["ticker"] = row["ticker"]
    r_json["company_name"] = row["company_name"]
    r_json["industry_id"] = row["industry_id"]
    r_json["industry_name"] = meta["industry_name"]
    r_json["fiscal_year"] = row["fiscal_year"]
    r_json["analysis_status"] = a_status
    r_json["dti_ar_score"] = dti_val
    r_json["maturity_level"] = row["maturity_level"]
    r_json["reliability_rate"] = rel_val
    r_json["reliability_grade"] = row["reliability_grade"]
    r_json["faithfulness_rate"] = f_rate
    r_json["faithfulness_score"] = f_score
    r_json["pages"] = pages
    r_json["expert_scores"] = synced_expert_scores if synced_expert_scores else expert_scores
    r_json["review_history"] = review_history
    r_json["updated_at"] = row["updated_at"]
    return r_json


def update_expert_review(
    report_id: str,
    reviews: List[Dict[str, Any]],
    reviewer_name: str = "Chuyên gia MP Transformation",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Updates `expert_score`, `score_final`, and `expert_review_status` in the report's
    `labeled_18_indicators` and `indicator_scores` table, increments `review_version`,
    appends audit records to `indicator_review_history`, and recalculates DTI_AR final score.
    """
    init_db(db_path)
    detail = get_report_detail(report_id, db_path=db_path)
    if not detail:
        raise ValueError(f"Report '{report_id}' not found in database.")

    from backend.dti_schema import MATURITY_LABELS
    from backend.weighting_reliability import compute_dti_ar_score

    clean_reviewer = str(reviewer_name or "").strip() or "Chuyên gia MP Transformation"

    review_map: Dict[str, Dict[str, Any]] = {}
    for rev in reviews or []:
        fc = str(rev.get("field_code", "")).upper().strip()
        if fc:
            review_map[fc] = rev

    indicators = detail.get("labeled_18_indicators", [])
    expert_scores: Dict[str, Optional[int]] = dict(detail.get("expert_scores", {}))
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    history_rows_to_insert: List[Tuple[Any, ...]] = []
    updated_ind_items: List[Dict[str, Any]] = []

    for item in indicators:
        fc = str(item.get("field_code") or "").upper()
        if fc in review_map:
            rev = review_map[fc]
            ai_s = _opt_int(item.get("ai_score", item.get("score_suggested")))
            raw_new = rev.get("score_final", rev.get("expert_score", ai_s if ai_s is not None else 0))
            new_score = max(0, min(3, int(raw_new)))
            action = str(rev.get("action", rev.get("expert_review_status", "accept"))).lower().strip()
            comment = str(rev.get("comment", rev.get("expert_note", rev.get("review_note", "")))).strip()

            if action in ("accept", "accepted"):
                status_str = "ACCEPTED"
            elif action in ("modify", "modified"):
                status_str = "MODIFIED"
            elif action in ("reject", "rejected"):
                status_str = "REJECTED"
            elif action in ("independent_gold",):
                status_str = "INDEPENDENT_GOLD"
            else:
                status_str = "MODIFIED" if (ai_s is not None and new_score != ai_s) else "ACCEPTED"

            prev_ver = int(item.get("review_version") or 0)
            new_ver = prev_ver + 1

            item["expert_score"] = new_score
            item["expert_ground_truth_score"] = new_score
            item["score_final"] = new_score
            item["maturity_label_final"] = MATURITY_LABELS.get(new_score, item.get("maturity_label", ""))
            item["expert_review_status"] = status_str
            item["expert_note"] = comment
            item["expert_comment"] = comment
            item["reviewer_name"] = clean_reviewer
            item["reviewed_by"] = clean_reviewer
            item["reviewed_at"] = now_iso
            item["review_version"] = new_ver
            expert_scores[fc] = new_score

            history_rows_to_insert.append(
                (
                    report_id,
                    fc,
                    ai_s,
                    ai_s,
                    new_score,
                    status_str,
                    clean_reviewer,
                    comment,
                    new_ver,
                    now_iso,
                )
            )
            updated_ind_items.append(item)

    reviewed_exp_map = _extract_reviewed_expert_score_dict(indicators)
    overall = detail.setdefault("overall_evaluation", {})
    if reviewed_exp_map is not None:
        final_dti = compute_dti_ar_score(reviewed_exp_map)
        overall["dti_ar_score_final"] = final_dti.get("dti_ar_score_100")
        overall["maturity_level_final"] = final_dti.get("maturity_level", "")
    overall["last_reviewed_by"] = clean_reviewer
    overall["last_reviewed_at"] = now_iso

    detail_to_save = dict(detail)
    detail_to_save.pop("pages", None)
    detail_to_save.pop("expert_scores", None)
    detail_to_save.pop("review_history", None)

    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                UPDATE reports
                SET report_json = ?,
                    expert_scores_json = ?,
                    updated_at = ?
                WHERE report_id = ?
                """,
                (
                    json.dumps(detail_to_save, ensure_ascii=False),
                    json.dumps(expert_scores, ensure_ascii=False),
                    now_iso,
                    report_id,
                ),
            )
            for item in updated_ind_items:
                fc = str(item["field_code"]).upper()
                conn.execute(
                    """
                    UPDATE indicator_scores
                    SET expert_score = ?,
                        score_final = ?,
                        expert_review_status = ?,
                        reviewer_name = ?,
                        reviewed_at = ?,
                        review_version = ?,
                        expert_note = ?,
                        updated_at = ?
                    WHERE report_id = ? AND field_code = ?
                    """,
                    (
                        _opt_int(item.get("expert_score")),
                        _opt_int(item.get("score_final")),
                        str(item.get("expert_review_status")),
                        clean_reviewer,
                        now_iso,
                        int(item.get("review_version") or 1),
                        str(item.get("expert_note") or ""),
                        now_iso,
                        report_id,
                        fc,
                    ),
                )
            for h_row in history_rows_to_insert:
                conn.execute(
                    """
                    INSERT INTO indicator_review_history (
                        report_id, field_code, previous_ai_score, new_ai_score,
                        expert_score, expert_review_status, reviewer_name,
                        review_note, review_version, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    h_row,
                )
    finally:
        conn.close()

    _recalculate_all_reports_entropy_weights(db_path)
    updated = get_report_detail(report_id, db_path=db_path)
    assert updated is not None
    return updated


def get_validation_metrics_from_db(
    db_path: Optional[str] = None,
    report_id: Optional[str] = None,
    auto_seed_default: bool = False,
) -> Dict[str, Any]:
    """
    Computes system and per-report validation metrics from SQLite:
    - ONLY includes `(ai_score, expert_score)` pairs in Kappa, Spearman, and MAE where
      `expert_score is not None` AND `expert_review_status in ('ACCEPTED', 'MODIFIED', 'REJECTED', 'INDEPENDENT_GOLD')`.
    - When all fields are `PENDING` (0 reviewed pairs), returns `cohen_kappa_w: None`,
      `spearman_rho: None`, `mae_score: None`, `reviewed_pairs_count: 0`,
      `validation_status: 'INSUFFICIENT_EXPERT_DATA'`.
    - Preserves `faithfulness_score = 0.0` as `0.0` (never `or 1.0` / `or 100.0`).
    """
    init_db(db_path)
    from backend.nlp_phobert_ner import PhoBERTFilter
    from backend.weighting_reliability import (
        _compute_quadratic_weighted_kappa,
        compute_combined_weights_18,
        compute_cronbach_alpha,
        compute_default_ahp_weights_18,
        compute_dti_ar_score,
        compute_inter_annotator_agreement,
        compute_item_total_correlations,
        compute_reliability_calibration_bins,
        compute_spearman_rho,
    )
    from backend.dti_schema import PILLARS, FIELD_CODES_18

    conn = get_connection(db_path)
    try:
        if report_id:
            rows = conn.execute(
                """
                SELECT report_id, ticker, company_name, industry_id, fiscal_year,
                       analysis_status, dti_ar_score, reliability_rate,
                       faithfulness_rate, faithfulness_score,
                       report_json, expert_scores_json
                FROM reports
                WHERE report_id = ?
                ORDER BY report_id ASC
                """,
                (report_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT report_id, ticker, company_name, industry_id, fiscal_year,
                       analysis_status, dti_ar_score, reliability_rate,
                       faithfulness_rate, faithfulness_score,
                       report_json, expert_scores_json
                FROM reports
                ORDER BY report_id ASC
                """
            ).fetchall()
    finally:
        conn.close()

    if not rows and auto_seed_default and db_path is None and report_id is None:
        seed_default_sample_reports(db_path=db_path)
        conn = get_connection(db_path)
        try:
            rows = conn.execute(
                """
                SELECT report_id, ticker, company_name, industry_id, fiscal_year,
                       analysis_status, dti_ar_score, reliability_rate,
                       faithfulness_rate, faithfulness_score,
                       report_json, expert_scores_json
                FROM reports
                ORDER BY report_id ASC
                """
            ).fetchall()
        finally:
            conn.close()

    conn = get_connection(db_path)
    try:
        all_ind_rows = conn.execute("SELECT * FROM indicator_scores").fetchall()
        if report_id:
            all_hist_rows = conn.execute(
                "SELECT report_id, field_code, expert_score, expert_review_status, reviewer_name FROM indicator_review_history WHERE report_id = ? ORDER BY history_id ASC",
                (report_id,),
            ).fetchall()
        else:
            all_hist_rows = conn.execute(
                "SELECT report_id, field_code, expert_score, expert_review_status, reviewer_name FROM indicator_review_history ORDER BY history_id ASC"
            ).fetchall()
    finally:
        conn.close()

    ind_by_rep_fc: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for ir in all_ind_rows:
        d_ir = dict(ir)
        ind_by_rep_fc[(str(d_ir["report_id"]), str(d_ir["field_code"]).upper())] = d_ir

    scale_ai_matrix: List[List[float]] = []
    flat_ai_reviewed: List[int] = []
    flat_exp_reviewed: List[int] = []
    calibration_records: List[Dict[str, Any]] = []
    paired_report_dti_ai: List[float] = []
    paired_report_dti_exp: List[float] = []
    faithfulness_rates: List[float] = []
    faithfulness_scores: List[float] = []
    reliability_rates: List[float] = []
    per_report_comparison: List[Dict[str, Any]] = []

    for row in rows:
        rid = str(row["report_id"])
        r_json = json.loads(row["report_json"]) if row["report_json"] else {}
        indicators = r_json.get("labeled_18_indicators", [])
        by_code = {str(item.get("field_code") or "").upper(): item for item in indicators}
        overall = r_json.get("overall_evaluation", {})
        meta = r_json.get("report_metadata", {})
        a_status = str(
            row["analysis_status"]
            or meta.get("analysis_status")
            or "COMPLETED"
        ).upper()

        ai_vec_18: List[Optional[int]] = []
        rep_ai_reviewed: List[int] = []
        rep_exp_reviewed: List[int] = []
        rep_ai_map: Dict[str, int] = {}
        rep_exp_map: Dict[str, int] = {}

        for fc in FIELD_ORDER_18:
            item = by_code.get(fc, {})
            db_ind = ind_by_rep_fc.get((rid, fc))
            if db_ind is not None:
                s_ai = _opt_int(db_ind.get("ai_score", db_ind.get("score_suggested")))
                s_exp = _opt_int(db_ind.get("expert_score"))
                rev_status = str(db_ind.get("expert_review_status") or "PENDING").upper()
                f_rel = _opt_float(db_ind.get("field_reliability_score", item.get("field_reliability_score")))
            else:
                s_ai = _opt_int(item.get("ai_score", item.get("score_suggested")))
                s_exp = _opt_int(item.get("expert_score"))
                rev_status = str(item.get("expert_review_status") or "PENDING").upper()
                f_rel = _opt_float(item.get("field_reliability_score"))

            if a_status == "INSUFFICIENT_DATA":
                s_ai = None

            ai_vec_18.append(s_ai)
            if s_ai is not None:
                rep_ai_map[fc] = s_ai

            if (
                s_ai is not None
                and s_exp is not None
                and rev_status in VALID_EXPERT_REVIEWED_STATUSES
            ):
                rep_ai_reviewed.append(s_ai)
                rep_exp_reviewed.append(s_exp)
                flat_ai_reviewed.append(s_ai)
                flat_exp_reviewed.append(s_exp)
                rep_exp_map[fc] = s_exp
                if f_rel is not None:
                    calibration_records.append(
                        {"confidence": f_rel, "is_correct": (s_ai == s_exp)}
                    )

        if a_status != "INSUFFICIENT_DATA" and len(rep_ai_map) == 18:
            scale_ai_matrix.append([float(rep_ai_map[fc]) for fc in FIELD_ORDER_18])

        f_score, f_rate = _extract_faithfulness_pair(
            row["faithfulness_score"], row["faithfulness_rate"], overall
        )
        if f_rate is not None:
            faithfulness_rates.append(f_rate)
        if f_score is not None:
            faithfulness_scores.append(f_score)

        rel_val = _opt_float(
            row["reliability_rate"]
            if row["reliability_rate"] is not None
            else overall.get("report_reliability_rate_percent"),
            2,
        )
        if rel_val is not None:
            reliability_rates.append(rel_val)

        dti_ai_val = (
            None
            if a_status == "INSUFFICIENT_DATA"
            else _opt_float(
                overall.get("dti_ar_score_100", row["dti_ar_score"]),
                2,
            )
        )

        if len(rep_ai_reviewed) > 0:
            rep_kappa = _compute_quadratic_weighted_kappa(rep_ai_reviewed, rep_exp_reviewed)
            rep_mae = round(
                sum(abs(a - b) for a, b in zip(rep_ai_reviewed, rep_exp_reviewed))
                / len(rep_ai_reviewed),
                4,
            )
            rep_spearman = compute_spearman_rho(
                [float(x) for x in rep_ai_reviewed],
                [float(x) for x in rep_exp_reviewed],
            )
            rep_exact = sum(1 for a, b in zip(rep_ai_reviewed, rep_exp_reviewed) if a == b)
            merged_exp_for_dti = {
                fc: rep_exp_map.get(fc, rep_ai_map.get(fc, 0)) for fc in FIELD_ORDER_18
            }
            dti_exp_val = compute_dti_ar_score(merged_exp_for_dti)["dti_ar_score_100"]
            if dti_ai_val is not None and dti_exp_val is not None:
                paired_report_dti_ai.append(float(dti_ai_val))
                paired_report_dti_exp.append(float(dti_exp_val))
            rep_val_status = "VALID"
        else:
            rep_kappa = None
            rep_mae = None
            rep_spearman = None
            rep_exact = None
            dti_exp_val = None
            rep_val_status = "INSUFFICIENT_EXPERT_DATA"

        per_report_comparison.append(
            {
                "report_id": rid,
                "ticker": row["ticker"],
                "company_name": row["company_name"],
                "industry_id": row["industry_id"],
                "fiscal_year": row["fiscal_year"],
                "analysis_status": a_status,
                "dti_ar_ai": dti_ai_val,
                "dti_ar_expert": dti_exp_val,
                "reliability_rate": rel_val,
                "faithfulness_rate": f_rate,
                "faithfulness_score": f_score,
                "reviewed_pairs_count": len(rep_ai_reviewed),
                "exact_match_count": rep_exact,
                "cohen_kappa_w": rep_kappa,
                "spearman_rho": rep_spearman,
                "mae_score": rep_mae,
                "validation_status": rep_val_status,
            }
        )

    # Tầng 1: Cronbach's Alpha & Item-Total Correlations
    cronbach_info = compute_cronbach_alpha(scale_ai_matrix)
    cronbach_alpha_val = cronbach_info["cronbach_alpha"]
    alpha_status = cronbach_info["alpha_status"]
    alpha_label = cronbach_info["alpha_label"]

    cronbach_alpha_by_pillar: Dict[str, Optional[float]] = {}
    for p_idx, p in enumerate(PILLARS):
        p_code = p["pillar_code"]
        start_col = p_idx * 3
        if len(scale_ai_matrix) >= 2:
            sub_mat = [r[start_col : start_col + 3] for r in scale_ai_matrix]
            cronbach_alpha_by_pillar[p_code] = compute_cronbach_alpha(sub_mat)["cronbach_alpha"]
        else:
            cronbach_alpha_by_pillar[p_code] = None

    item_total_correlations = compute_item_total_correlations(scale_ai_matrix, list(FIELD_CODES_18))

    # Tầng 2: Cohen's Kappa, Spearman's rho, MAE trên các cặp đã được chuyên gia duyệt độc lập
    reviewed_pairs_count = len(flat_ai_reviewed)
    if reviewed_pairs_count == 0:
        cohen_kappa_val = None
        mae_val = None
        spearman_rho_val = None
        exact_agreement = None
        within1_agreement = None
        validation_status = "INSUFFICIENT_EXPERT_DATA"
    else:
        cohen_kappa_val = _compute_quadratic_weighted_kappa(flat_ai_reviewed, flat_exp_reviewed)
        mae_val = round(
            sum(abs(a - b) for a, b in zip(flat_ai_reviewed, flat_exp_reviewed))
            / reviewed_pairs_count,
            4,
        )
        exact_agreement = round(
            sum(1 for a, b in zip(flat_ai_reviewed, flat_exp_reviewed) if a == b)
            / reviewed_pairs_count,
            4,
        )
        within1_agreement = round(
            sum(1 for a, b in zip(flat_ai_reviewed, flat_exp_reviewed) if abs(a - b) <= 1)
            / reviewed_pairs_count,
            4,
        )
        if len(paired_report_dti_ai) >= 2:
            spearman_rho_val = compute_spearman_rho(paired_report_dti_ai, paired_report_dti_exp)
        elif report_id is not None and reviewed_pairs_count >= 2:
            spearman_rho_val = compute_spearman_rho(
                [float(x) for x in flat_ai_reviewed],
                [float(x) for x in flat_exp_reviewed],
            )
        else:
            spearman_rho_val = None
        validation_status = "VALID"

    # Tầng 3: PhoBERT & AHP Consistency & Faithfulness
    phobert_eval = PhoBERTFilter().evaluate_on_benchmark()
    raw_f1 = _opt_float(phobert_eval.get("f1_score", phobert_eval.get("f1")), 4)
    raw_p = _opt_float(phobert_eval.get("precision"), 4)
    raw_r = _opt_float(phobert_eval.get("recall"), 4)
    raw_acc = _opt_float(phobert_eval.get("accuracy"), 4)
    phobert_metrics = {
        "precision": raw_p,
        "recall": raw_r,
        "f1": raw_f1,
        "f1_score": raw_f1,
        "accuracy": raw_acc,
        "total_samples": int(phobert_eval.get("total_samples") or 0),
        "model_name": str(phobert_eval.get("model_name") or ""),
        "engine_mode": str(phobert_eval.get("engine_mode") or ""),
        "is_neural_phobert_loaded": bool(phobert_eval.get("is_neural_phobert_loaded", False)),
    }

    ahp_info = compute_default_ahp_weights_18()
    pillar_cr = float(ahp_info.get("pillar_cr", 0.0))
    indicator_crs = ahp_info.get("indicator_crs", {})
    ahp_cr_summary = {
        "pillar_matrix_cr": round(pillar_cr, 4),
        "indicator_matrices_cr": indicator_crs,
        "max_cr": round(float(ahp_info.get("max_cr", pillar_cr)), 4),
        "threshold": 0.10,
        "is_consistent": bool(ahp_info.get("is_consistent", pillar_cr < 0.10)),
    }

    faithfulness_rate_avg = (
        round(sum(faithfulness_rates) / len(faithfulness_rates), 2)
        if faithfulness_rates
        else None
    )
    faithfulness_score_avg = (
        round(sum(faithfulness_scores) / len(faithfulness_scores), 4)
        if faithfulness_scores
        else None
    )
    reliability_rate_avg = (
        round(sum(reliability_rates) / len(reliability_rates), 2)
        if reliability_rates
        else None
    )

    meets_thresholds = {
        "cronbach_alpha": bool(cronbach_alpha_val is not None and cronbach_alpha_val >= 0.70),
        "cohen_kappa_weighted": bool(cohen_kappa_val is not None and cohen_kappa_val >= 0.70),
        "spearman_rho": bool(spearman_rho_val is not None and spearman_rho_val >= 0.80),
        "mae": bool(mae_val is not None and mae_val <= 0.35),
        "f1_score": bool(raw_f1 is not None and raw_f1 >= 0.85),
        "faithfulness_rate": bool(faithfulness_rate_avg is not None and faithfulness_rate_avg >= 90.0),
        "ahp_consistency": bool(pillar_cr < 0.10),
    }
    meets_thresholds["all_passed"] = all(
        bool(v) for k, v in meets_thresholds.items() if k != "all_passed"
    )

    # Compute Reliability Calibration Bins (ECE / Brier) & Blind Multi-Reviewer IAA
    calibration_summary = compute_reliability_calibration_bins(calibration_records, num_bins=5)

    reviews_by_field: Dict[Tuple[str, str], Dict[str, int]] = {}
    reviewer_names_set = set()
    for hr in all_hist_rows:
        h_status = str(hr["expert_review_status"] or "").upper()
        h_exp = _opt_int(hr["expert_score"])
        h_rev = str(hr["reviewer_name"] or "").strip()
        if h_exp is None or not h_rev or h_status not in VALID_EXPERT_REVIEWED_STATUSES:
            continue
        reviewer_names_set.add(h_rev)
        key = (str(hr["report_id"]), str(hr["field_code"]).upper())
        reviews_by_field.setdefault(key, {})[h_rev] = h_exp

    iaa_pairs: List[Dict[str, Any]] = []
    for key, rev_map in reviews_by_field.items():
        if len(rev_map) >= 2:
            sorted_revs = sorted(rev_map.keys())
            for i in range(len(sorted_revs)):
                for j in range(i + 1, len(sorted_revs)):
                    iaa_pairs.append(
                        {
                            "reviewer_a": rev_map[sorted_revs[i]],
                            "reviewer_b": rev_map[sorted_revs[j]],
                        }
                    )
    inter_annotator_agreement = compute_inter_annotator_agreement(iaa_pairs)

    return {
        "cronbach_alpha": cronbach_alpha_val,
        "alpha_status": alpha_status,
        "alpha_label": alpha_label,
        "cronbach_alpha_by_pillar": cronbach_alpha_by_pillar,
        "pillar_cronbach_alpha": cronbach_alpha_by_pillar,
        "item_total_correlations": item_total_correlations,
        "cohen_kappa_weighted": cohen_kappa_val,
        "cohen_kappa_w": cohen_kappa_val,
        "spearman_rho": spearman_rho_val,
        "mae": mae_val,
        "mae_score": mae_val,
        "exact_agreement": exact_agreement,
        "within1_agreement": within1_agreement,
        "reviewed_pairs_count": reviewed_pairs_count,
        "validation_status": validation_status,
        "status": validation_status,
        "phobert_metrics": phobert_metrics,
        "ahp_cr_summary": ahp_cr_summary,
        "faithfulness_rate_avg": faithfulness_rate_avg,
        "faithfulness_score_avg": faithfulness_score_avg,
        "faithfulness_score": faithfulness_score_avg,
        "reliability_rate_avg": reliability_rate_avg,
        "calibration_summary": calibration_summary,
        "inter_annotator_agreement": inter_annotator_agreement,
        "reviewers_summary": {
            "distinct_reviewers_count": len(reviewer_names_set),
            "reviewer_names": sorted(reviewer_names_set),
        },
        "report_count": len(rows),
        "meets_thesis_thresholds": meets_thresholds,
        "per_report_comparison": per_report_comparison,
    }


def get_system_validation_dashboard(
    db_path: Optional[str] = None,
    report_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Returns the complete Table 3.5 validation dashboard payload.
    Auto-seeds the 6 default benchmark sample reports ONLY if called on the default DB when empty.
    """
    return get_validation_metrics_from_db(
        db_path=db_path,
        report_id=report_id,
        auto_seed_default=(db_path is None and report_id is None),
    )


def create_batch_job(
    job_id: str,
    total_files: int,
    mode: str = "local_builtin",
    industry_id: str = "CN",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Creates a persisted batch analysis job row in SQLite."""
    init_db(db_path)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO batch_jobs (
                    job_id, status, total_files, completed_files, failed_files,
                    mode, industry_id, results_json, error_message, created_at, updated_at
                ) VALUES (?, ?, ?, 0, 0, ?, ?, ?, '', ?, ?)
                """,
                (job_id, "PROCESSING", int(total_files), mode, industry_id, "[]", now_iso, now_iso),
            )
    finally:
        conn.close()
    return get_batch_job(job_id, db_path=db_path) or {"job_id": job_id, "status": "PROCESSING"}


def update_batch_job(
    job_id: str,
    status: str,
    completed_files: int,
    failed_files: int,
    results: List[Dict[str, Any]],
    error_message: str = "",
    db_path: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    init_db(db_path)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                UPDATE batch_jobs
                SET status = ?, completed_files = ?, failed_files = ?,
                    results_json = ?, error_message = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (
                    status,
                    int(completed_files),
                    int(failed_files),
                    json.dumps(results, ensure_ascii=False),
                    error_message,
                    now_iso,
                    job_id,
                ),
            )
    finally:
        conn.close()
    return get_batch_job(job_id, db_path=db_path)


def get_batch_job(job_id: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM batch_jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
        if not row:
            return None
        return {
            "job_id": row["job_id"],
            "status": row["status"],
            "total_files": int(row["total_files"] or 0),
            "completed_files": int(row["completed_files"] or 0),
            "failed_files": int(row["failed_files"] or 0),
            "mode": row["mode"],
            "industry_id": row["industry_id"],
            "results": json.loads(row["results_json"]) if row["results_json"] else [],
            "error_message": row["error_message"] or "",
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    finally:
        conn.close()


def _extract_pillar_score_3(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, dict):
        s3 = val.get("score_0_3", val.get("score_3"))
        if s3 is not None:
            return _opt_float(s3, 2)
        s100 = val.get("score_100", val.get("score_0_100"))
        if s100 is not None:
            return round(float(s100) * 3.0 / 100.0, 2)
        return None
    f_val = _opt_float(val)
    if f_val is None:
        return None
    return round(f_val * 3.0 / 100.0, 2) if f_val > 3.0 else round(f_val, 2)


def get_company_timeline(
    ticker: str,
    db_path: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Aggregates longitudinal (2022–2025+) DTI_AR and 6-pillar progression for a company
    by ticker, computing year-over-year (YoY) deltas and sudden jump/drop anomalies.
    """
    init_db(db_path)
    clean_ticker = str(ticker or "").strip().upper()
    if not clean_ticker:
        return None

    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT report_id, ticker, company_name, industry_id, fiscal_year,
                   analysis_status, dti_ar_score, reliability_rate, faithfulness_rate,
                   report_json, updated_at
            FROM reports
            WHERE UPPER(ticker) = ?
            ORDER BY fiscal_year ASC, updated_at ASC
            """,
            (clean_ticker,),
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return None

    timeline_points: List[Dict[str, Any]] = []
    anomalies: List[Dict[str, Any]] = []
    prev_point: Optional[Dict[str, Any]] = None

    for row in rows:
        r_json = json.loads(row["report_json"]) if row["report_json"] else {}
        overall = r_json.get("overall_evaluation", {})
        pillar_scores = dict(overall.get("pillar_scores") or (r_json.get("dti_ar_result") or {}).get("pillar_scores") or {})
        dti_score = _opt_float(
            overall.get("dti_ar_score_100", row["dti_ar_score"]), 2
        )
        fy = int(row["fiscal_year"] or 2024)
        a_status = str(row["analysis_status"] or "COMPLETED").upper()

        delta_dti: Optional[float] = None
        yoy_pillars: Dict[str, Optional[float]] = {}
        if prev_point is not None:
            if dti_score is not None and prev_point.get("dti_ar_score") is not None:
                delta_dti = round(dti_score - float(prev_point["dti_ar_score"]), 2)
                if abs(delta_dti) >= 25.0:
                    anomalies.append(
                        {
                            "from_year": prev_point["fiscal_year"],
                            "to_year": fy,
                            "scope": "DTI_AR",
                            "delta": delta_dti,
                            "severity": "HIGH" if abs(delta_dti) >= 35.0 else "MEDIUM",
                            "message": f"Biến động DTI_AR đột biến ({delta_dti:+.2f} điểm) giữa {prev_point['fiscal_year']} và {fy}.",
                        }
                    )
            prev_pillars = prev_point.get("pillar_scores") or {}
            for p_code, cur_raw in pillar_scores.items():
                cur_p_val = _extract_pillar_score_3(cur_raw)
                prev_p_val = _extract_pillar_score_3(prev_pillars.get(p_code))
                if cur_p_val is not None and prev_p_val is not None:
                    diff_p = round(cur_p_val - prev_p_val, 2)
                    yoy_pillars[p_code] = diff_p
                    if diff_p <= -0.80 or diff_p >= 1.20:
                        anomalies.append(
                            {
                                "from_year": prev_point["fiscal_year"],
                                "to_year": fy,
                                "scope": f"Pillar:{p_code}",
                                "delta": diff_p,
                                "severity": "MEDIUM",
                                "message": f"Trụ cột {p_code} thay đổi {diff_p:+.2f}/3.0 điểm từ {prev_point['fiscal_year']} sang {fy}.",
                            }
                        )
                else:
                    yoy_pillars[p_code] = None

        pt = {
            "report_id": row["report_id"],
            "fiscal_year": fy,
            "analysis_status": a_status,
            "dti_ar_score": dti_score,
            "delta_dti_yoy": delta_dti,
            "maturity_level": overall.get("maturity_level", ""),
            "reliability_rate": _opt_float(row["reliability_rate"], 2),
            "faithfulness_rate": _opt_float(row["faithfulness_rate"], 2),
            "pillar_scores": pillar_scores,
            "yoy_pillar_deltas": yoy_pillars,
            "updated_at": row["updated_at"],
        }
        timeline_points.append(pt)
        prev_point = pt

    scored_pts = [p for p in timeline_points if p["dti_ar_score"] is not None]
    net_change = (
        round(float(scored_pts[-1]["dti_ar_score"]) - float(scored_pts[0]["dti_ar_score"]), 2)
        if len(scored_pts) >= 2
        else None
    )

    return {
        "ticker": clean_ticker,
        "company_name": rows[-1]["company_name"],
        "industry_id": rows[-1]["industry_id"],
        "years_count": len(timeline_points),
        "years_covered": [p["fiscal_year"] for p in timeline_points],
        "net_dti_change": net_change,
        "timeline": timeline_points,
        "anomalies": anomalies,
    }
