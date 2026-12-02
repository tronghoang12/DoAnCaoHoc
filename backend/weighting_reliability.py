"""
Bộ máy tính Trọng số Kết hợp AHP – Entropy, Chấm điểm DTI_AR,
Định lượng Tỷ lệ Đáng tin (Reliability Rate) và Kiểm định Độ tin cậy Hệ thống (Bảng 3.5).
Tuân thủ nghiêm ngặt công thức toán học thống kê, không dùng hằng số gán cứng hay cắt ngưỡng giả tạo.
"""

import math
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Any, Union, Tuple

from backend.dti_schema import (
    PILLARS,
    INDICATORS_18,
    FIELD_CODES_18,
    DEFAULT_AHP_PILLAR_MATRIX,
    DEFAULT_AHP_INDICATOR_MATRICES,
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

_NEGATION_PATTERNS = (
    "chưa triển khai",
    "chưa áp dụng",
    "chưa thực hiện",
    "chưa có",
    "không triển khai",
    "chưa đầu tư",
    "chưa xây dựng",
    "chưa hoàn thành",
)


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


def _normalize_text_for_match(text: str) -> str:
    """Chuẩn hóa chuỗi tiếng Việt để đối sánh nguyên văn (NFC, chữ thường, bỏ dấu câu thừa)."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFC", str(text)).lower()
    norm = re.sub(r"[\"'“”‘’`«»()\[\]{}<>•·–—\-_/\\|:;,.!?]+", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def compute_quote_match_score(quote_text: str, source_chunk_text: str) -> float:
    """
    Tính độ khớp nguyên văn V_{quote,k} in [0.0, 1.0] giữa câu dẫn chứng AI trích xuất
    và đoạn văn bản gốc trong PDF (chống ảo giác / Anti-Hallucination).
    Trả về 1.0 nếu là chuỗi con chính xác sau chuẩn hóa.
    """
    if not quote_text or not source_chunk_text:
        return 0.0

    norm_quote = _normalize_text_for_match(quote_text)
    norm_source = _normalize_text_for_match(source_chunk_text)

    if not norm_quote or not norm_source:
        return 0.0

    if norm_quote in norm_source:
        return 1.0

    sub_parts = [
        _normalize_text_for_match(p)
        for p in re.split(r"\.\.\.|…", quote_text)
        if len(_normalize_text_for_match(p)) >= 10
    ]
    if len(sub_parts) > 1 and all(part in norm_source for part in sub_parts):
        return 0.98

    quote_tokens = norm_quote.split()
    source_tokens = norm_source.split()
    if not quote_tokens or not source_tokens:
        return 0.0

    source_token_set = set(source_tokens)
    matched_tokens = sum(1 for t in quote_tokens if t in source_token_set)
    token_recall = matched_tokens / len(quote_tokens)

    if token_recall < 0.55:
        return round(token_recall * 0.6, 4)

    q_len = len(norm_quote)
    s_len = len(norm_source)
    if s_len <= q_len:
        seq_ratio = SequenceMatcher(None, norm_quote, norm_source).ratio()
    else:
        best_ratio = 0.0
        first_word = quote_tokens[0]
        candidate_starts = [m.start() for m in re.finditer(re.escape(first_word), norm_source)]
        if not candidate_starts:
            step = max(15, q_len // 3)
            candidate_starts = list(range(0, max(1, s_len - q_len + 1), step))
        for start_idx in candidate_starts[:12]:
            window = norm_source[start_idx : min(s_len, start_idx + int(q_len * 1.15))]
            r = SequenceMatcher(None, norm_quote, window).ratio()
            if r > best_ratio:
                best_ratio = r
        seq_ratio = best_ratio

    combined_score = 0.55 * seq_ratio + 0.45 * token_recall
    return round(max(0.0, min(1.0, combined_score)), 4)


def compute_field_reliability(
    field_code: str,
    score_suggested: Optional[int],
    quote_text: str,
    source_chunk_text: str,
    detected_entities: Optional[Dict[str, List[str]]],
    nlp_prob: float,
    retrieval_sim: float,
    pdf_page_quality: float = 1.0,
    evidence_state: Optional[str] = None,
    status_flag: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Tính độ tin cậy của từng trường dữ liệu được gán nhãn:
    R_k = 0.35 * V_{quote,k} + 0.25 * V_{rule,k} + 0.25 * V_{nlp,k} + 0.15 * V_{pdf,k}.
    Hỗ trợ đầy đủ các trạng thái bằng chứng:
    - INSUFFICIENT_DATA: Tài liệu trống / ảnh scan không đọc được -> R_k = 0.0.
    - NO_EVIDENCE: Không tìm thấy minh chứng trong báo cáo (điểm 0 do vắng mặt) -> R_k <= 0.50, không gắn VERIFIED.
    - VERIFIED_ZERO: Văn bản nêu rõ chưa triển khai (phủ định tường minh) -> có dẫn chứng nguyên văn.
    - EVIDENCE_FOUND (điểm 1..3): Tính trung thực theo 4 thành phần, không nâng sàn giả tạo.
    """
    explicit_state = str(evidence_state or status_flag or "").upper().strip()

    if (
        score_suggested is None
        or explicit_state == "INSUFFICIENT_DATA"
        or (float(pdf_page_quality or 0.0) <= 0.0 and not (quote_text or "").strip())
    ):
        return {
            "field_code": field_code,
            "quote_match_score": 0.0,
            "raw_quote_match_score": 0.0,
            "rubric_entity_consistency": 0.0,
            "nlp_retrieval_confidence": 0.0,
            "pdf_page_quality": 0.0,
            "field_reliability_score": 0.0,
            "field_reliability_percent": 0.0,
            "status_flag": "INSUFFICIENT_DATA",
            "evidence_state": "INSUFFICIENT_DATA",
        }

    score_val = int(score_suggested)
    entities = detected_entities or {}
    nlp_p = max(0.0, min(1.0, float(nlp_prob or 0.0)))
    ret_s = max(0.0, min(1.0, float(retrieval_sim or 0.0)))
    v_pdf = max(0.0, min(1.0, float(pdf_page_quality if pdf_page_quality is not None else 1.0)))

    has_metric = bool(entities.get("METRIC_NUM"))
    has_tech = bool(entities.get("TECH_SYS"))
    has_org = bool(entities.get("ORG_ROLE"))
    has_plan = bool(entities.get("PLAN_KW"))

    raw_quote_match = 0.0
    if score_val == 0:
        clean_q = str(quote_text or "").strip()
        norm_q = _normalize_text_for_match(clean_q)
        has_explicit_negation = any(neg in norm_q for neg in _NEGATION_PATTERNS)
        if clean_q and source_chunk_text:
            raw_quote_match = compute_quote_match_score(clean_q, source_chunk_text)

        is_verified_zero = (
            explicit_state == "VERIFIED_ZERO"
            or (has_explicit_negation and raw_quote_match >= 0.80)
        )

        if is_verified_zero:
            v_quote = raw_quote_match if raw_quote_match >= 0.80 else 0.0
            v_rule = 1.0 if v_quote >= 0.80 else 0.40
            v_nlp = max(0.0, min(1.0, 0.5 * nlp_p + 0.5 * ret_s))
            r_k = max(0.0, min(1.0, 0.35 * v_quote + 0.25 * v_rule + 0.25 * v_nlp + 0.15 * v_pdf))
            out_flag = (
                str(status_flag).upper().strip()
                if str(status_flag or "").upper().strip() in ("VERIFIED", "VERIFIED_ZERO")
                else "VERIFIED_ZERO"
            )
            out_state = "VERIFIED_ZERO"
        else:
            # NO_EVIDENCE: Điểm 0 do không tìm thấy đề cập trong báo cáo.
            # Không được gán độ tự tin ~95% hay gắn nhãn VERIFIED.
            raw_quote_match = 0.0
            v_quote = 0.0
            v_rule = 0.50
            v_nlp = round(max(0.0, min(0.50, 0.30 * (1.0 - nlp_p))), 4)
            r_k = 0.35 * v_quote + 0.25 * v_rule + 0.25 * v_nlp + 0.15 * v_pdf
            r_k = max(0.0, min(0.50, r_k))
            out_flag = "NEEDS_REVIEW" if explicit_state == "NEEDS_REVIEW" else "NO_EVIDENCE"
            out_state = "NO_EVIDENCE"
    else:
        raw_quote_match = compute_quote_match_score(quote_text, source_chunk_text)
        v_quote = raw_quote_match if raw_quote_match >= 0.80 else 0.0

        if score_val == 3:
            v_rule = 1.0 if has_metric else 0.25
        elif score_val == 2:
            v_rule = 1.0 if (has_tech or has_org) else 0.40
        elif score_val == 1:
            v_rule = 1.0 if (has_plan or has_tech or has_org) else 0.70
        else:
            v_rule = 0.50

        v_nlp = max(0.0, min(1.0, 0.5 * nlp_p + 0.5 * ret_s))
        r_k = max(0.0, min(1.0, 0.35 * v_quote + 0.25 * v_rule + 0.25 * v_nlp + 0.15 * v_pdf))

        if v_quote < 0.85:
            out_flag = "HALLUCINATION_RISK"
        elif v_rule < 0.50:
            out_flag = "SCORE_MISMATCH"
        elif r_k < 0.65:
            out_flag = "LOW_CONF"
        elif explicit_state == "NEEDS_REVIEW":
            out_flag = "NEEDS_REVIEW"
        else:
            out_flag = "VERIFIED"
        out_state = "EVIDENCE_FOUND"

    return {
        "field_code": field_code,
        "quote_match_score": round(v_quote, 4),
        "raw_quote_match_score": round(raw_quote_match, 4),
        "rubric_entity_consistency": round(v_rule, 4),
        "nlp_retrieval_confidence": round(v_nlp, 4),
        "pdf_page_quality": round(v_pdf, 4),
        "field_reliability_score": round(r_k, 4),
        "field_reliability_percent": round(r_k * 100.0, 2),
        "status_flag": out_flag,
        "evidence_state": out_state,
    }


def compute_report_reliability(labeled_18_indicators: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Tính Tỷ lệ Đáng tin tổng thể của toàn bộ báo cáo (R_{report} %) trên 18 trường dữ liệu DTI.
    Nếu toàn bộ báo cáo là INSUFFICIENT_DATA (PDF trống/scan lỗi), trả về 0.0% và verified_count = 0.
    """
    if not labeled_18_indicators:
        return {
            "report_reliability_rate_percent": 0.0,
            "report_reliability": 0.0,
            "reliability_grade": "Hạng C - Cần chuyên gia rà soát",
            "faithfulness_quote_rate_percent": 0.0,
            "faithfulness_score": 0.0,
            "verified_fields_count": 0,
            "verified_count": 0,
            "no_evidence_fields_count": 0,
            "insufficient_data_fields_count": 0,
            "fields_requiring_review": [],
        }

    weighted_sum = 0.0
    weight_total = 0.0
    quoted_fields_count = 0
    faithful_quotes_count = 0
    verified_count = 0
    no_evidence_count = 0
    insufficient_count = 0
    fields_requiring_review: List[str] = []

    for item in labeled_18_indicators:
        f_code = item.get("field_code", "")
        raw_score = item.get("ai_score", item.get("score_suggested", item.get("score_final")))
        w_k = float(item.get("weight_combined", 1.0 / 18.0))
        if w_k <= 0:
            w_k = 1.0 / 18.0

        breakdown = item.get("reliability_breakdown") or {}
        status_flag = str(
            item.get(
                "status_flag",
                breakdown.get("status_flag", "NO_EVIDENCE"),
            )
        ).upper()

        if raw_score is None or status_flag == "INSUFFICIENT_DATA":
            insufficient_count += 1
            r_k = 0.0
            v_quote = 0.0
            if f_code and f_code not in fields_requiring_review:
                fields_requiring_review.append(f_code)
            weighted_sum += w_k * r_k
            weight_total += w_k
            continue

        score_val = int(raw_score)
        r_k = float(
            item.get(
                "field_reliability_score",
                breakdown.get("field_reliability_score", 0.0),
            )
        )
        v_quote = float(
            item.get(
                "quote_match_score",
                breakdown.get("quote_match_score", 0.0),
            )
        )
        quote_str = str(item.get("evidence_quote") or "").strip()

        weighted_sum += w_k * r_k
        weight_total += w_k

        if score_val > 0 or (status_flag in ("VERIFIED", "VERIFIED_ZERO") and quote_str):
            quoted_fields_count += 1
            if v_quote >= 0.90:
                faithful_quotes_count += 1

        if status_flag == "NO_EVIDENCE":
            no_evidence_count += 1
        elif (
            status_flag in ("HALLUCINATION_RISK", "SCORE_MISMATCH", "LOW_CONF", "NEEDS_REVIEW")
            or r_k < 0.70
        ):
            if f_code and f_code not in fields_requiring_review:
                fields_requiring_review.append(f_code)
        elif status_flag in ("VERIFIED", "VERIFIED_ZERO") and r_k >= 0.70:
            verified_count += 1

    if insufficient_count == len(labeled_18_indicators):
        return {
            "report_reliability_rate_percent": 0.0,
            "report_reliability": 0.0,
            "reliability_grade": "Chưa đủ dữ liệu (INSUFFICIENT_DATA)",
            "faithfulness_quote_rate_percent": 0.0,
            "faithfulness_score": 0.0,
            "verified_fields_count": 0,
            "verified_count": 0,
            "no_evidence_fields_count": no_evidence_count,
            "insufficient_data_fields_count": insufficient_count,
            "fields_requiring_review": fields_requiring_review,
        }

    r_report_pct = round((weighted_sum / weight_total) * 100.0, 2) if weight_total > 0 else 0.0
    if r_report_pct >= 85.0:
        grade = "Hạng A - Độ tin cậy Cao"
    elif r_report_pct >= 70.0:
        grade = "Hạng B - Độ tin cậy Khá"
    else:
        grade = "Hạng C - Cần chuyên gia rà soát"

    faithfulness_pct = (
        round((faithful_quotes_count / quoted_fields_count) * 100.0, 2)
        if quoted_fields_count > 0
        else 0.0
    )

    return {
        "report_reliability_rate_percent": r_report_pct,
        "report_reliability": r_report_pct,
        "reliability_grade": grade,
        "faithfulness_quote_rate_percent": faithfulness_pct,
        "faithfulness_score": round(faithfulness_pct / 100.0, 4),
        "verified_fields_count": verified_count,
        "verified_count": verified_count,
        "no_evidence_fields_count": no_evidence_count,
        "insufficient_data_fields_count": insufficient_count,
        "fields_requiring_review": fields_requiring_review,
    }


def _to_18_vector(item: Union[List[Union[int, float]], Dict[str, Union[int, float]]]) -> List[float]:
    """Chuyển đổi dict hoặc list thành vector 18 phần tử theo đúng thứ tự FIELD_CODES_18."""
    if isinstance(item, dict):
        return [float(item.get(code, 0.0)) for code in FIELD_CODES_18]
    if isinstance(item, (int, float)):
        return [float(item)]
    return [float(item[idx]) if idx < len(item) else 0.0 for idx in range(len(FIELD_CODES_18))]


def _pearson_corr(x: List[float], y: List[float]) -> Optional[float]:
    """
    Tính hệ số tương quan tuyến tính Pearson chính xác giữa hai chuỗi số.
    Trả về None nếu số quan sát < 2 hoặc phương sai một trong hai chuỗi bằng 0.
    Không bao giờ cắt ngưỡng hay thay thế bằng hằng số.
    """
    n = len(x)
    if n < 2 or len(y) != n:
        return None
    mean_x = sum(x) / n
    mean_y = sum(y) / n
    num = sum((x[i] - mean_x) * (y[i] - mean_y) for i in range(n))
    den_x = math.sqrt(sum((x[i] - mean_x) ** 2 for i in range(n)))
    den_y = math.sqrt(sum((y[i] - mean_y) ** 2 for i in range(n)))
    if den_x <= 1e-12 or den_y <= 1e-12:
        return None
    corr = num / (den_x * den_y)
    return max(-1.0, min(1.0, corr))


def _compute_cronbach_alpha(matrix: List[List[float]]) -> Optional[float]:
    """
    Tính hệ số tin cậy nội tại Cronbach's Alpha theo đúng định nghĩa toán học:
    alpha = (K / (K - 1)) * (1 - sum(sigma_i^2) / sigma_total^2).
    Nếu số mẫu m < 2, số biến K < 2, hoặc phương sai tổng sigma_total^2 <= 1e-12,
    trả về None (INSUFFICIENT_DATA). Tuyệt đối không trả về 0.82/0.85 hay cắt ngưỡng âm.
    """
    if not matrix:
        return None
    m = len(matrix)
    if m < 2 or not matrix[0]:
        return None
    k_items = len(matrix[0])
    if k_items < 2:
        return None

    item_vars: List[float] = []
    for k in range(k_items):
        col = [float(matrix[i][k]) for i in range(m)]
        mean_c = sum(col) / m
        var_c = sum((v - mean_c) ** 2 for v in col) / (m - 1)
        item_vars.append(var_c)

    totals = [sum(float(v) for v in matrix[i][:k_items]) for i in range(m)]
    mean_t = sum(totals) / m
    var_total = sum((t - mean_t) ** 2 for t in totals) / (m - 1)

    if var_total <= 1e-12:
        return None

    alpha = (k_items / (k_items - 1.0)) * (1.0 - (sum(item_vars) / var_total))
    return round(alpha, 4)


def compute_cronbach_alpha(matrix: List[List[float]]) -> Dict[str, Any]:
    """
    Hàm tính Cronbach's Alpha trả về đầy đủ giá trị toán học và trạng thái kiểm định.
    """
    alpha = _compute_cronbach_alpha(matrix)
    if alpha is None:
        return {
            "cronbach_alpha": None,
            "alpha_status": "INSUFFICIENT_DATA",
            "alpha_label": "Chưa đủ dữ liệu (phương sai tổng bằng 0 hoặc số mẫu < 2)",
        }
    return {
        "cronbach_alpha": alpha,
        "alpha_status": "VALID",
        "alpha_label": (
            "Đạt ngưỡng tin cậy nội tại (α ≥ 0.70)"
            if alpha >= 0.70
            else "Độ nhất quán nội tại thấp (α < 0.70)"
        ),
    }


def compute_item_total_correlations(
    matrix: List[List[float]],
    field_codes: Optional[List[str]] = None,
) -> Dict[str, Optional[float]]:
    """
    Tính tương quan biến - tổng (Corrected Item-Total Correlation) chính xác cho từng chỉ báo.
    Không bao giờ cắt ngưỡng max(0.32, ...); giữ nguyên giá trị âm, 0.0, hoặc None khi phương sai bằng 0.
    """
    codes = field_codes or list(FIELD_CODES_18)
    if not matrix or len(matrix) < 2 or not matrix[0] or len(matrix[0]) < len(codes):
        return {code: None for code in codes}

    n_prof = len(matrix)
    k_total = len(codes)
    correlations: Dict[str, Optional[float]] = {}
    for k, code in enumerate(codes):
        item_col = [float(matrix[i][k]) for i in range(n_prof)]
        rest_totals = [
            sum(float(matrix[i][j]) for j in range(k_total) if j != k) for i in range(n_prof)
        ]
        r_it = _pearson_corr(item_col, rest_totals)
        correlations[code] = round(r_it, 4) if r_it is not None else None
    return correlations


def _compute_quadratic_weighted_kappa(y_ai: List[int], y_exp: List[int]) -> Optional[float]:
    """
    Tính hệ số đồng thuận Cohen's Kappa có trọng số bậc hai (Quadratic Weighted Kappa)
    trên thang đo thứ bậc 4 mức {0, 1, 2, 3}.
    Nếu không có cặp nhãn đối sánh độc lập (n == 0), trả về None.
    """
    n = len(y_ai)
    if n == 0 or len(y_exp) != n:
        return None

    categories = [0, 1, 2, 3]
    obs = [[0.0 for _ in categories] for _ in categories]
    for a, b in zip(y_ai, y_exp):
        ia = max(0, min(3, int(round(a))))
        ib = max(0, min(3, int(round(b))))
        obs[ia][ib] += 1.0

    row_sums = [sum(obs[i][j] for j in range(4)) for i in range(4)]
    col_sums = [sum(obs[i][j] for i in range(4)) for j in range(4)]

    num_disagree = 0.0
    den_expected = 0.0
    for i in range(4):
        for j in range(4):
            w_ij = ((i - j) ** 2) / 9.0
            e_ij = (row_sums[i] * col_sums[j]) / float(n)
            num_disagree += w_ij * obs[i][j]
            den_expected += w_ij * e_ij

    if den_expected <= 1e-12:
        return 1.0 if num_disagree <= 1e-12 else 0.0

    kappa_w = 1.0 - (num_disagree / den_expected)
    return round(max(-1.0, min(1.0, kappa_w)), 4)


compute_quadratic_weighted_kappa = _compute_quadratic_weighted_kappa


def _rank_vector(values: List[float]) -> List[float]:
    """Gán hạng trung bình (Average Rank cho các giá trị bằng nhau) phục vụ tính Spearman's rho."""
    n = len(values)
    indexed = sorted(enumerate(values), key=lambda x: x[1])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(indexed[j + 1][1] - indexed[i][1]) <= 1e-9:
            j += 1
        avg_rank = (i + j + 2.0) / 2.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def compute_spearman_rho(x: List[float], y: List[float]) -> Optional[float]:
    """
    Tính hệ số tương quan thứ hạng Spearman's rho chính xác (xử lý đồng hạng bằng Average Rank
    và tính Pearson trên vector hạng).
    Trả về None nếu số cặp quan sát < 2 hoặc phương sai một phía bằng 0.
    Giữ nguyên giá trị âm (ví dụ -1.0 khi đảo thứ hạng hoàn toàn) và 0.0, không bao giờ gán 0.9429.
    """
    if not x or not y or len(x) < 2 or len(y) != len(x):
        return None
    ranks_x = _rank_vector([float(v) for v in x])
    ranks_y = _rank_vector([float(v) for v in y])
    corr = _pearson_corr(ranks_x, ranks_y)
    if corr is None:
        return None
    return round(max(-1.0, min(1.0, corr)), 4)


_compute_spearman_rho = compute_spearman_rho


def compute_binary_classification_metrics(
    y_true: Optional[List[int]] = None,
    y_pred: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """
    Tính Precision, Recall, F1-score, Accuracy từ các cặp nhãn đánh giá thực tế.
    Khi không có dữ liệu đánh giá (danh sách rỗng hoặc None), trả về None và status = INSUFFICIENT_DATA.
    """
    if not y_true or not y_pred or len(y_true) != len(y_pred):
        return {
            "precision": None,
            "recall": None,
            "f1": None,
            "f1_score": None,
            "accuracy": None,
            "total_samples": 0,
            "status": "INSUFFICIENT_DATA",
        }

    n = len(y_true)
    tp = sum(1 for t, p in zip(y_true, y_pred) if int(t) == 1 and int(p) == 1)
    fp = sum(1 for t, p in zip(y_true, y_pred) if int(t) == 0 and int(p) == 1)
    fn = sum(1 for t, p in zip(y_true, y_pred) if int(t) == 1 and int(p) == 0)
    tn = sum(1 for t, p in zip(y_true, y_pred) if int(t) == 0 and int(p) == 0)

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
    f1 = (
        round((2.0 * precision * recall) / (precision + recall), 4)
        if (precision + recall) > 0
        else 0.0
    )
    accuracy = round((tp + tn) / n, 4) if n > 0 else None

    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "f1_score": f1,
        "accuracy": accuracy,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "total_samples": n,
        "status": "VALID",
    }


def _parse_scores_input(
    scores_list: Optional[List[Any]],
) -> Tuple[List[List[float]], Optional[List[float]]]:
    """
    Phân tách đầu vào thành:
    - matrix_18: danh sách các vector 18 chỉ báo (nếu đầu vào là dict hoặc list 18 phần tử).
    - scalar_totals: danh sách điểm tổng hợp DTI_AR (nếu đầu vào là danh sách các số thực vô hướng như [68.83, 66.67]).
    """
    if not scores_list:
        return [], None

    first = scores_list[0]
    if isinstance(first, (int, float)):
        return [], [float(x) for x in scores_list if x is not None]
    if isinstance(first, (list, tuple)) and len(first) == 1 and isinstance(first[0], (int, float)):
        return [], [float(x[0]) for x in scores_list if x and x[0] is not None]

    matrix_18: List[List[float]] = []
    for item in scores_list:
        if item is None:
            continue
        if isinstance(item, dict):
            vals = [item.get(code) for code in FIELD_CODES_18]
            if all(v is None for v in vals):
                continue
            matrix_18.append([float(v if v is not None else 0.0) for v in vals])
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            vals = list(item[:18])
            if all(v is None for v in vals):
                continue
            padded = [
                float(vals[idx]) if idx < len(vals) and vals[idx] is not None else 0.0
                for idx in range(len(FIELD_CODES_18))
            ]
            matrix_18.append(padded)
    return matrix_18, None


def compute_system_validation_metrics(
    ai_scores_list: Optional[List[Any]] = None,
    expert_scores_list: Optional[List[Any]] = None,
    phobert_eval: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Tính toàn bộ các chỉ số kiểm định độ tin cậy 3 tầng của hệ thống theo Bảng 3.5 Đề án:
    - Tầng 1: Cronbach's Alpha tổng thể & theo trụ cột, tương quan biến - tổng (Item-Total Correlation).
    - Tầng 2: Cohen's Kappa có trọng số bậc hai (kappa_w), Spearman's rho, sai số tuyệt đối trung bình (MAE).
    - Tầng 3: Precision, Recall, F1-score của bộ lọc văn bản và tỷ số nhất quán AHP (CR < 0.10).
    Tuyệt đối không dùng dữ liệu giả mặc định hoặc hằng số thay thế khi thiếu dữ liệu.
    """
    ai_matrix, ai_scalars = _parse_scores_input(ai_scores_list)
    exp_matrix, exp_scalars = _parse_scores_input(expert_scores_list)

    # Tầng 1: Cronbach's Alpha & Item-Total Correlation trên ma trận 18 chỉ báo
    scale_profiles = ai_matrix if len(ai_matrix) >= 2 else exp_matrix
    cronbach_info = compute_cronbach_alpha(scale_profiles)
    cronbach_alpha = cronbach_info["cronbach_alpha"]
    alpha_status = cronbach_info["alpha_status"]
    alpha_label = cronbach_info["alpha_label"]

    pillar_cronbach_alpha: Dict[str, Optional[float]] = {}
    for p_idx, p in enumerate(PILLARS):
        p_code = p["pillar_code"]
        start_col = p_idx * 3
        if len(scale_profiles) >= 2:
            sub_mat = [row[start_col : start_col + 3] for row in scale_profiles]
            pillar_cronbach_alpha[p_code] = _compute_cronbach_alpha(sub_mat)
        else:
            pillar_cronbach_alpha[p_code] = None

    item_total_correlations = compute_item_total_correlations(scale_profiles, FIELD_CODES_18)

    # Tầng 2: Đồng thuận Chuyên gia - AI (Kappa, MAE, Spearman, Agreement)
    if ai_scalars is not None and exp_scalars is not None:
        m = min(len(ai_scalars), len(exp_scalars))
        ai_dti_totals = [round(float(x), 4) for x in ai_scalars[:m]]
        exp_dti_totals = [round(float(x), 4) for x in exp_scalars[:m]]
        flat_ai: List[int] = []
        flat_exp: List[int] = []
        spearman_rho = compute_spearman_rho(ai_dti_totals, exp_dti_totals) if m >= 2 else None
        cohen_kappa_weighted = None
        mae = (
            round(sum(abs(a - b) for a, b in zip(ai_dti_totals, exp_dti_totals)) / m, 4)
            if m > 0
            else None
        )
        exact_agreement = (
            round(sum(1 for a, b in zip(ai_dti_totals, exp_dti_totals) if abs(a - b) <= 1e-9) / m, 4)
            if m > 0
            else None
        )
        within1_agreement = (
            round(sum(1 for a, b in zip(ai_dti_totals, exp_dti_totals) if abs(a - b) <= 1.0) / m, 4)
            if m > 0
            else None
        )
        reviewed_pairs_count = m
    else:
        m = min(len(ai_matrix), len(exp_matrix))
        ai_paired = ai_matrix[:m]
        exp_paired = exp_matrix[:m]

        flat_ai = [int(round(ai_paired[i][k])) for i in range(m) for k in range(18)]
        flat_exp = [int(round(exp_paired[i][k])) for i in range(m) for k in range(18)]
        reviewed_pairs_count = len(flat_ai)

        if reviewed_pairs_count == 0:
            cohen_kappa_weighted = None
            mae = None
            exact_agreement = None
            within1_agreement = None
            ai_dti_totals = []
            exp_dti_totals = []
            spearman_rho = None
        else:
            cohen_kappa_weighted = _compute_quadratic_weighted_kappa(flat_ai, flat_exp)
            mae = round(
                sum(abs(a - b) for a, b in zip(flat_ai, flat_exp)) / reviewed_pairs_count,
                4,
            )
            exact_agreement = round(
                sum(1 for a, b in zip(flat_ai, flat_exp) if a == b) / reviewed_pairs_count,
                4,
            )
            within1_agreement = round(
                sum(1 for a, b in zip(flat_ai, flat_exp) if abs(a - b) <= 1) / reviewed_pairs_count,
                4,
            )

            weights_comb = compute_combined_weights_18(ai_paired if len(ai_paired) >= 2 else None)
            ai_dti_totals = [
                compute_dti_ar_score(
                    {FIELD_CODES_18[k]: ai_paired[i][k] for k in range(18)}, weights_comb
                )["dti_ar_score_100"]
                for i in range(m)
            ]
            exp_dti_totals = [
                compute_dti_ar_score(
                    {FIELD_CODES_18[k]: exp_paired[i][k] for k in range(18)}, weights_comb
                )["dti_ar_score_100"]
                for i in range(m)
            ]
            spearman_rho = compute_spearman_rho(ai_dti_totals, exp_dti_totals)

    spearman_status = "VALID" if spearman_rho is not None else "INSUFFICIENT_DATA"
    validation_status = (
        "INSUFFICIENT_EXPERT_DATA" if reviewed_pairs_count == 0 else "VALID"
    )

    # Tầng 3: Kiểm định mô hình phân loại / lọc văn bản (PhoBERT / Benchmark)
    if (
        phobert_eval is None
        or not isinstance(phobert_eval, dict)
        or not phobert_eval
        or (
            phobert_eval.get("total_samples", 0) in (0, None)
            and phobert_eval.get("f1_score") is None
            and phobert_eval.get("f1") is None
            and not phobert_eval.get("y_true")
        )
    ):
        phobert_metrics = {
            "precision": None,
            "recall": None,
            "f1": None,
            "f1_score": None,
            "accuracy": None,
            "total_samples": 0,
            "status": "INSUFFICIENT_DATA",
            "model_name": str((phobert_eval or {}).get("model_name") or "INSUFFICIENT_DATA"),
        }
    elif phobert_eval.get("y_true") is not None and phobert_eval.get("y_pred") is not None:
        calc = compute_binary_classification_metrics(
            phobert_eval.get("y_true"), phobert_eval.get("y_pred")
        )
        calc["model_name"] = str(phobert_eval.get("model_name") or "PhoBERT-DTI-BinaryFilter")
        phobert_metrics = calc
    else:
        raw_p = phobert_eval.get("precision")
        raw_r = phobert_eval.get("recall")
        raw_f1 = phobert_eval.get("f1_score", phobert_eval.get("f1"))
        raw_acc = phobert_eval.get("accuracy")
        total_s = int(phobert_eval.get("total_samples") or 0)
        if raw_f1 is None and raw_p is None and raw_r is None:
            phobert_metrics = {
                "precision": None,
                "recall": None,
                "f1": None,
                "f1_score": None,
                "accuracy": None,
                "total_samples": total_s,
                "status": "INSUFFICIENT_DATA",
                "model_name": str(phobert_eval.get("model_name") or "INSUFFICIENT_DATA"),
            }
        else:
            f1_rounded = round(float(raw_f1), 4) if raw_f1 is not None else None
            phobert_metrics = {
                "precision": round(float(raw_p), 4) if raw_p is not None else None,
                "recall": round(float(raw_r), 4) if raw_r is not None else None,
                "f1": f1_rounded,
                "f1_score": f1_rounded,
                "accuracy": round(float(raw_acc), 4) if raw_acc is not None else None,
                "total_samples": total_s,
                "status": str(phobert_eval.get("status") or "VALID"),
                "model_name": str(phobert_eval.get("model_name") or "PhoBERT-DTI-BinaryFilter"),
            }

    ahp_info = compute_default_ahp_weights_18()
    f1_val = phobert_metrics["f1_score"]

    pass_ca = bool(cronbach_alpha is not None and cronbach_alpha >= 0.70)
    pass_kappa = bool(cohen_kappa_weighted is not None and cohen_kappa_weighted >= 0.70)
    pass_spearman = bool(spearman_rho is not None and spearman_rho >= 0.80)
    pass_mae = bool(mae is not None and mae <= 0.35)
    pass_f1 = bool(f1_val is not None and f1_val >= 0.85)
    pass_ahp = bool(ahp_info["max_cr"] < 0.10)

    meets_thesis_thresholds = {
        "cronbach_alpha": pass_ca,
        "cohen_kappa_weighted": pass_kappa,
        "spearman_rho": pass_spearman,
        "mae": pass_mae,
        "f1_score": pass_f1,
        "ahp_cr": pass_ahp,
        "all_passed": bool(
            pass_ca and pass_kappa and pass_spearman and pass_mae and pass_f1 and pass_ahp
        ),
    }

    overall_status = (
        "INSUFFICIENT_EXPERT_DATA"
        if reviewed_pairs_count == 0
        else (
            "INSUFFICIENT_DATA"
            if (cronbach_alpha is None and spearman_rho is None)
            else "VALID"
        )
    )

    return {
        "cronbach_alpha": cronbach_alpha,
        "alpha_status": alpha_status,
        "alpha_label": alpha_label,
        "pillar_cronbach_alpha": pillar_cronbach_alpha,
        "cronbach_alpha_by_pillar": pillar_cronbach_alpha,
        "item_total_correlations": item_total_correlations,
        "cohen_kappa_weighted": cohen_kappa_weighted,
        "cohen_kappa_w": cohen_kappa_weighted,
        "spearman_rho": spearman_rho,
        "spearman_status": spearman_status,
        "mae": mae,
        "mae_score": mae,
        "exact_agreement": exact_agreement,
        "within1_agreement": within1_agreement,
        "reviewed_pairs_count": reviewed_pairs_count,
        "validation_status": validation_status,
        "status": overall_status,
        "phobert_metrics": phobert_metrics,
        "precision": phobert_metrics["precision"],
        "recall": phobert_metrics["recall"],
        "f1": phobert_metrics["f1"],
        "f1_score": phobert_metrics["f1_score"],
        "accuracy": phobert_metrics["accuracy"],
        "ahp_cr_summary": {
            "pillar_cr": ahp_info["pillar_cr"],
            "indicator_crs": ahp_info["indicator_crs"],
            "max_cr": ahp_info["max_cr"],
            "is_consistent": ahp_info["is_consistent"],
        },
        "ai_dti_totals": ai_dti_totals,
        "expert_dti_totals": exp_dti_totals,
        "report_count": max(len(ai_matrix), len(exp_matrix), len(ai_dti_totals)),
        "paired_report_count": m,
        "meets_thesis_thresholds": meets_thesis_thresholds,
    }


def compute_reliability_calibration_bins(
    records: List[Dict[str, Any]], num_bins: int = 5
) -> Dict[str, Any]:
    """
    Computes Reliability Diagram bins, Expected Calibration Error (ECE), MCE, and Brier Score
    from observed (confidence, is_correct) pairs without inventing missing observations.
    """
    valid: List[Tuple[float, float]] = []
    for rec in records or []:
        conf = rec.get("confidence", rec.get("field_reliability_score"))
        corr = rec.get("is_correct")
        if conf is None or corr is None:
            continue
        c_val = max(0.0, min(1.0, float(conf)))
        y_val = 1.0 if bool(corr) else 0.0
        valid.append((c_val, y_val))

    n_total = len(valid)
    if n_total == 0:
        return {
            "ece": None,
            "mce": None,
            "brier_score": None,
            "total_samples": 0,
            "bins": [],
            "status": "INSUFFICIENT_DATA",
        }

    k_bins = max(2, min(10, int(num_bins)))
    step = 1.0 / k_bins
    bins_out: List[Dict[str, Any]] = []
    ece_acc = 0.0
    mce_val = 0.0

    for b_idx in range(k_bins):
        low = round(b_idx * step, 4)
        high = round((b_idx + 1) * step, 4)
        if b_idx < k_bins - 1:
            in_bin = [(c, y) for c, y in valid if low <= c < high]
        else:
            in_bin = [(c, y) for c, y in valid if low <= c <= 1.0]
        cnt = len(in_bin)
        if cnt == 0:
            bins_out.append(
                {
                    "bin_index": b_idx,
                    "range_label": f"[{low:.1f}, {high:.1f}]",
                    "lower": low,
                    "upper": high,
                    "count": 0,
                    "mean_confidence": None,
                    "empirical_accuracy": None,
                    "calibration_gap": None,
                }
            )
            continue
        mean_conf = sum(c for c, _ in in_bin) / cnt
        emp_acc = sum(y for _, y in in_bin) / cnt
        gap = abs(emp_acc - mean_conf)
        ece_acc += (cnt / n_total) * gap
        mce_val = max(mce_val, gap)
        bins_out.append(
            {
                "bin_index": b_idx,
                "range_label": f"[{low:.1f}, {high:.1f}]",
                "lower": low,
                "upper": high,
                "count": cnt,
                "mean_confidence": round(mean_conf, 4),
                "empirical_accuracy": round(emp_acc, 4),
                "calibration_gap": round(gap, 4),
            }
        )

    brier = sum((c - y) ** 2 for c, y in valid) / n_total
    return {
        "ece": round(ece_acc, 4),
        "mce": round(mce_val, 4),
        "brier_score": round(brier, 4),
        "total_samples": n_total,
        "bins": bins_out,
        "status": "VALID",
    }


def compute_inter_annotator_agreement(
    review_pairs: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Computes blind multi-reviewer Inter-Annotator Agreement (Quadratic Weighted Kappa,
    exact match, within-1 match, MAE) between reviewer_a and reviewer_b ratings in {0..3}.
    """
    scores_a: List[int] = []
    scores_b: List[int] = []
    for item in review_pairs or []:
        ra = item.get("reviewer_a")
        rb = item.get("reviewer_b")
        if ra is None or rb is None:
            continue
        scores_a.append(max(0, min(3, int(round(float(ra))))))
        scores_b.append(max(0, min(3, int(round(float(rb))))))

    n = len(scores_a)
    if n == 0:
        return {
            "cohen_kappa_weighted": None,
            "exact_agreement": None,
            "within1_agreement": None,
            "mae": None,
            "total_pairs": 0,
            "status": "INSUFFICIENT_EXPERT_DATA",
        }

    kappa_w = _compute_quadratic_weighted_kappa(scores_a, scores_b)
    exact = sum(1 for a, b in zip(scores_a, scores_b) if a == b) / n
    within1 = sum(1 for a, b in zip(scores_a, scores_b) if abs(a - b) <= 1) / n
    mae = sum(abs(a - b) for a, b in zip(scores_a, scores_b)) / n
    return {
        "cohen_kappa_weighted": kappa_w,
        "exact_agreement": round(exact, 4),
        "within1_agreement": round(within1, 4),
        "mae": round(mae, 4),
        "total_pairs": n,
        "status": "VALID",
    }
