"""Verbatim Quote Matching, 4-Component Field Reliability (R_k), and Report Reliability (R_report %)."""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional

from backend.dti_schema import FIELD_CODES_18
from backend.metrics.weights import compute_combined_weights_18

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
