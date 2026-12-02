"""AHP (Saaty CR), Shannon Information Entropy, Combined Weights (18 indicators) & DTI_AR Scoring."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Union

from backend.dti_schema import (
    DEFAULT_AHP_INDICATOR_MATRICES,
    DEFAULT_AHP_PILLAR_MATRIX,
    FIELD_CODES_18,
    INDICATORS_18,
    PILLARS,
)

# Bảng chỉ số ngẫu nhiên RI (Random Index) của Thomas L. Saaty
SAATY_RI_TABLE: Dict[int, float] = {
    1: 0.00,
    2: 0.00,
    3: 0.58,
    4: 0.90,
    5: 1.12,
    6: 1.24,
    7: 1.32,
    8: 1.41,
    9: 1.45,
    10: 1.49,
}


def compute_ahp_weights(matrix: List[List[float]]) -> Dict[str, Any]:
    """
    Tính trọng số AHP bằng phương pháp chuẩn hóa cột trung bình dòng (Eigenvector xấp xỉ)
    và kiểm định tỷ số nhất quán CR = CI / RI (Saaty).
    """
    n = len(matrix)
    if n == 0:
        return {
            "weights": [],
            "lambda_max": 0.0,
            "ci": 0.0,
            "cr": 0.0,
            "is_consistent": True,
        }

    col_sums = [0.0] * n
    for j in range(n):
        col_sums[j] = sum(float(matrix[i][j]) for i in range(n))
        if col_sums[j] <= 0:
            col_sums[j] = 1.0

    weights = [0.0] * n
    for i in range(n):
        weights[i] = sum(float(matrix[i][j]) / col_sums[j] for j in range(n)) / n

    total_w = sum(weights)
    if total_w > 0:
        weights = [w / total_w for w in weights]

    lambda_terms = []
    for i in range(n):
        aw_i = sum(float(matrix[i][j]) * weights[j] for j in range(n))
        if weights[i] > 1e-12:
            lambda_terms.append(aw_i / weights[i])

    lambda_max = sum(lambda_terms) / len(lambda_terms) if lambda_terms else float(n)
    ci = max(0.0, (lambda_max - n) / (n - 1)) if n > 1 else 0.0
    ri = SAATY_RI_TABLE.get(n, 1.49)
    cr = (ci / ri) if ri > 0 else 0.0

    return {
        "weights": [round(w, 6) for w in weights],
        "lambda_max": round(lambda_max, 6),
        "ci": round(ci, 6),
        "cr": round(cr, 6),
        "is_consistent": bool(cr < 0.10),
    }


def compute_default_ahp_weights_18() -> Dict[str, Any]:
    """
    Tính trọng số AHP toàn cục w_{jk}^{AHP} = W_j * w_{k|j}^{AHP} cho cả 18 chỉ báo (CX1..DA3),
    đảm bảo tổng bằng 1.0 và kiểm tra tỷ số nhất quán CR < 0.10 cho toàn bộ ma trận.
    """
    pillar_ahp = compute_ahp_weights(DEFAULT_AHP_PILLAR_MATRIX)
    pillar_codes = [p["pillar_code"] for p in PILLARS]
    pillar_weights: Dict[str, float] = {
        pillar_codes[idx]: pillar_ahp["weights"][idx] for idx in range(len(pillar_codes))
    }

    field_weights: Dict[str, float] = {}
    local_weights: Dict[str, float] = {}
    indicator_crs: Dict[str, float] = {}
    indicator_ahp_details: Dict[str, Dict[str, Any]] = {}

    for p in PILLARS:
        p_code = p["pillar_code"]
        mat_3x3 = DEFAULT_AHP_INDICATOR_MATRICES[p_code]
        ind_ahp = compute_ahp_weights(mat_3x3)
        indicator_crs[p_code] = ind_ahp["cr"]
        indicator_ahp_details[p_code] = ind_ahp

        p_indicators = [ind["field_code"] for ind in INDICATORS_18 if ind["pillar_code"] == p_code]
        for idx, f_code in enumerate(p_indicators):
            w_local = ind_ahp["weights"][idx]
            local_weights[f_code] = round(w_local, 6)
            field_weights[f_code] = pillar_weights[p_code] * w_local

    total_fw = sum(field_weights.values())
    if total_fw > 0:
        field_weights = {k: v / total_fw for k, v in field_weights.items()}

    max_cr = max([pillar_ahp["cr"]] + list(indicator_crs.values()))

    result: Dict[str, Any] = {
        "field_weights": {k: round(v, 6) for k, v in field_weights.items()},
        "local_weights": local_weights,
        "pillar_weights": {k: round(v, 6) for k, v in pillar_weights.items()},
        "pillar_cr": pillar_ahp["cr"],
        "indicator_crs": indicator_crs,
        "max_cr": round(max_cr, 6),
        "is_consistent": bool(max_cr < 0.10),
        "pillar_ahp_detail": pillar_ahp,
        "indicator_ahp_details": indicator_ahp_details,
    }
    for f_code, w_val in field_weights.items():
        result[f_code] = round(w_val, 6)

    return result


def compute_entropy_weights_18(
    reports_score_matrix: Optional[List[Union[Dict[str, Optional[float]], List[Optional[float]]]]] = None
) -> Dict[str, float]:
    """
    Tính trọng số khách quan theo phương pháp Entropy thông tin của Shannon từ dữ liệu
    điểm số (0..3) của m báo cáo trên 18 chỉ báo.
    Nếu m < 2 hoặc toàn bộ trường không có phương sai, tự động suy biến về phân phối đều 1/18.
    """
    n_fields = len(FIELD_CODES_18)
    uniform_w = 1.0 / n_fields

    if not reports_score_matrix or len(reports_score_matrix) < 2:
        return {code: round(uniform_w, 6) for code in FIELD_CODES_18}

    matrix_rows: List[List[float]] = []
    for row in reports_score_matrix:
        if isinstance(row, dict):
            vals = [row.get(code) for code in FIELD_CODES_18]
            if all(v is None for v in vals):
                continue
            matrix_rows.append([max(0.0, float(v if v is not None else 0.0)) for v in vals])
        elif isinstance(row, (list, tuple)) and len(row) >= n_fields:
            vals = list(row[:n_fields])
            if all(v is None for v in vals):
                continue
            matrix_rows.append([max(0.0, float(v if v is not None else 0.0)) for v in vals])

    m = len(matrix_rows)
    if m < 2:
        return {code: round(uniform_w, 6) for code in FIELD_CODES_18}

    has_any_variance = False
    for k in range(n_fields):
        col_vals = [matrix_rows[i][k] for i in range(m)]
        if max(col_vals) - min(col_vals) > 1e-6:
            has_any_variance = True
            break

    if not has_any_variance:
        return {code: round(uniform_w, 6) for code in FIELD_CODES_18}

    eps = 1e-4
    inv_ln_m = 1.0 / math.log(m)
    divergences: List[float] = []

    for k in range(n_fields):
        col_vals = [matrix_rows[i][k] + eps for i in range(m)]
        col_sum = sum(col_vals)
        entropy_k = 0.0
        for val in col_vals:
            p_ik = val / col_sum
            if p_ik > 0:
                entropy_k -= p_ik * math.log(p_ik)
        entropy_k = min(1.0, max(0.0, inv_ln_m * entropy_k))
        d_k = max(0.0, 1.0 - entropy_k) + 0.005
        divergences.append(d_k)

    total_d = sum(divergences)
    if total_d <= 1e-9:
        return {code: round(uniform_w, 6) for code in FIELD_CODES_18}

    raw_weights = [d / total_d for d in divergences]
    return {FIELD_CODES_18[k]: round(raw_weights[k], 6) for k in range(n_fields)}


def compute_combined_weights_18(
    reports_score_matrix: Optional[List[Union[Dict[str, Optional[float]], List[Optional[float]]]]] = None,
    alpha: float = 0.5,
) -> Dict[str, Dict[str, float]]:
    """
    Tính bộ trọng số kết hợp lai ghép giữa Chuyên gia (AHP) và Dữ liệu (Entropy):
    w_k = alpha * w_k^{AHP} + (1 - alpha) * w_k^{Entropy}.
    Đảm bảo tổng weight_combined trên 18 chỉ báo bằng 1.0.
    """
    alpha_clamped = max(0.0, min(1.0, float(alpha)))
    ahp_info = compute_default_ahp_weights_18()
    ahp_w = ahp_info["field_weights"]
    ent_w = compute_entropy_weights_18(reports_score_matrix)

    raw_combined: Dict[str, float] = {}
    for code in FIELD_CODES_18:
        raw_combined[code] = alpha_clamped * ahp_w[code] + (1.0 - alpha_clamped) * ent_w[code]

    total_comb = sum(raw_combined.values())
    if total_comb <= 0:
        total_comb = 1.0

    normalized_combined: Dict[str, float] = {
        code: raw_combined[code] / total_comb for code in FIELD_CODES_18
    }

    result: Dict[str, Dict[str, float]] = {}
    running_sum = 0.0
    for idx, code in enumerate(FIELD_CODES_18):
        if idx < len(FIELD_CODES_18) - 1:
            w_c = round(normalized_combined[code], 6)
            running_sum += w_c
        else:
            w_c = round(max(0.0, 1.0 - running_sum), 6)

        result[code] = {
            "weight_ahp": round(ahp_w[code], 6),
            "weight_entropy": round(ent_w[code], 6),
            "weight_combined": w_c,
        }

    return result


def get_dti_maturity_level_100(score_100: Optional[float]) -> str:
    """Xác định mức độ trưởng thành chuyển đổi số trên thang 100 điểm."""
    if score_100 is None:
        return "Chưa đủ dữ liệu (INSUFFICIENT_DATA)"
    s = float(score_100)
    if s < 15.0:
        return "Mức 0 - Chưa chuyển đổi số"
    elif s < 35.0:
        return "Mức 1 - Khởi động"
    elif s < 55.0:
        return "Mức 2 - Bắt đầu"
    elif s < 75.0:
        return "Mức 3 - Hình thành"
    elif s < 90.0:
        return "Mức 4 - Nâng cao"
    else:
        return "Mức 5 - Dẫn dắt"


def compute_dti_ar_score(
    field_scores: Optional[Dict[str, Optional[Union[int, float]]]],
    combined_weights: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Tính chỉ số chuyển đổi số tổng hợp DTI_AR trên thang 100 điểm và điểm từng trụ cột (CX..DA).
    Công thức: DTI_AR = sum_{k=1}^{18} w_k * (S_k / 3.0) * 100.
    Nếu toàn bộ 18 trường có giá trị None (tài liệu không đọc được / INSUFFICIENT_DATA),
    trả về dti_ar_score_100 = None và dti_ar_score = None.
    """
    if combined_weights is None:
        combined_weights = compute_combined_weights_18()

    weights_map: Dict[str, float] = {}
    for code in FIELD_CODES_18:
        w_entry = combined_weights.get(code, 1.0 / 18.0)
        if isinstance(w_entry, dict):
            weights_map[code] = float(w_entry.get("weight_combined", 1.0 / 18.0))
        else:
            weights_map[code] = float(w_entry)

    total_w = sum(weights_map.values())
    if total_w <= 0:
        weights_map = {code: 1.0 / 18.0 for code in FIELD_CODES_18}
    else:
        weights_map = {code: w / total_w for code, w in weights_map.items()}

    if not field_scores or all(field_scores.get(code) is None for code in FIELD_CODES_18):
        pillar_scores_empty: Dict[str, Dict[str, Any]] = {}
        for p in PILLARS:
            p_code = p["pillar_code"]
            p_fields = [ind["field_code"] for ind in INDICATORS_18 if ind["pillar_code"] == p_code]
            p_w_sum = sum(weights_map[fc] for fc in p_fields)
            pillar_scores_empty[p_code] = {
                "pillar_code": p_code,
                "pillar_id": p["pillar_id"],
                "pillar_name": p["pillar_name"],
                "score_0_3": None,
                "score_100": None,
                "score_0_100": None,
                "pillar_weight": round(p_w_sum, 4),
                "indicator_scores": {fc: None for fc in p_fields},
            }
        return {
            "dti_ar_score_100": None,
            "dti_ar_score": None,
            "dti_ar_score_3": None,
            "maturity_level": "Chưa đủ dữ liệu (INSUFFICIENT_DATA)",
            "pillar_scores": pillar_scores_empty,
        }

    dti_ar_raw = 0.0
    for code in FIELD_CODES_18:
        raw_val = field_scores.get(code)
        s_k = max(0.0, min(3.0, float(raw_val if raw_val is not None else 0.0)))
        dti_ar_raw += weights_map[code] * (s_k / 3.0) * 100.0

    dti_ar_score_100 = round(dti_ar_raw, 2)
    maturity_level = get_dti_maturity_level_100(dti_ar_score_100)

    pillar_scores: Dict[str, Dict[str, Any]] = {}
    for p in PILLARS:
        p_code = p["pillar_code"]
        p_fields = [ind["field_code"] for ind in INDICATORS_18 if ind["pillar_code"] == p_code]
        p_w_sum = sum(weights_map[fc] for fc in p_fields)

        if p_w_sum > 0:
            p_score_3 = sum(
                (weights_map[fc] / p_w_sum)
                * max(0.0, min(3.0, float(field_scores.get(fc) if field_scores.get(fc) is not None else 0.0)))
                for fc in p_fields
            )
        else:
            p_score_3 = sum(
                max(0.0, min(3.0, float(field_scores.get(fc) if field_scores.get(fc) is not None else 0.0)))
                for fc in p_fields
            ) / max(1, len(p_fields))

        p_score_100 = (p_score_3 / 3.0) * 100.0
        pillar_scores[p_code] = {
            "pillar_code": p_code,
            "pillar_id": p["pillar_id"],
            "pillar_name": p["pillar_name"],
            "score_0_3": round(p_score_3, 2),
            "score_100": round(p_score_100, 2),
            "score_0_100": round(p_score_100, 2),
            "pillar_weight": round(p_w_sum, 4),
            "indicator_scores": {
                fc: int(round(float(field_scores.get(fc) if field_scores.get(fc) is not None else 0.0)))
                for fc in p_fields
            },
        }

    return {
        "dti_ar_score_100": dti_ar_score_100,
        "dti_ar_score": dti_ar_score_100,
        "dti_ar_score_3": round((dti_ar_score_100 / 100.0) * 3.0, 2),
        "maturity_level": maturity_level,
        "pillar_scores": pillar_scores,
    }
