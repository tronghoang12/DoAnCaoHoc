"""Report CRUD, Dynamic Corpus Entropy Weight Recalculation & Default Sample Seeding."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.db.connection import (
    FIELD_ORDER_18,
    HUMAN_REVIEWED_STATUSES,
    VALID_EXPERT_REVIEWED_STATUSES,
    _extract_faithfulness_pair,
    _opt_float,
    _opt_int,
    _resolve_storage_dir,
    get_connection,
    init_db,
)
from backend.db.source_files import _get_source_file_meta_map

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
