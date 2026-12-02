"""Human-in-the-Loop (HITL) Expert Review Updates & Immutable Review Audit History."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.db.connection import (
    FIELD_ORDER_18,
    VALID_EXPERT_REVIEWED_STATUSES,
    _opt_int,
    get_connection,
    init_db,
)
from backend.db.reports_repo import (
    _extract_reviewed_expert_score_dict,
    _recalculate_all_reports_entropy_weights,
    get_report_detail,
)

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
