"""Table 3.5 Psychometric & Statistical Validation (Cronbach Alpha, QWK Kappa, Spearman, MAE, F1, ECE Calibration & IAA)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple, Union

from backend.dti_schema import FIELD_CODES_18, PILLARS
from backend.metrics.weights import (
    compute_combined_weights_18,
    compute_default_ahp_weights_18,
    compute_dti_ar_score,
)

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
