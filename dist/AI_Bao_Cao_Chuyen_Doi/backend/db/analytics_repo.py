"""Table 3.5 Validation Dashboard Queries, Reliability Calibration, Blind IAA, Batch Jobs & Company Timelines."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.db.connection import (
    FIELD_ORDER_18,
    VALID_EXPERT_REVIEWED_STATUSES,
    _extract_faithfulness_pair,
    _opt_float,
    _opt_int,
    get_connection,
    init_db,
)
from backend.db.reports_repo import seed_default_sample_reports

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
