"""Verbatim Evidence Quote Selector and Clause-Level Modality/Negation/Future-Plan Classifier."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from backend.nlp.ner import extract_dti_entities
from backend.scoring.retriever import _normalize_vi

def _select_verbatim_evidence_quote(chunk_text: str, indicator: Dict[str, Any], industry_id: str) -> str:
    """
    Extracts an exact verbatim substring from `chunk_text` (excluding the short title line
    when a body paragraph exists) so `evidence_quote in chunk_text` is 100% True and
    captures all entities and metrics in the paragraph.
    """
    if not chunk_text:
        return ""

    lines = [ln.strip() for ln in chunk_text.split("\n") if ln.strip()]
    if len(lines) >= 2 and len(lines[0]) <= 115 and not lines[0].endswith("."):
        body_text = "\n".join(lines[1:]).strip()
    else:
        body_text = chunk_text.strip()

    # If the body paragraph is concise (<= 115 words), return the exact body_text verbatim
    # so both sentence 1 (system/org) and sentence 2 (quantitative metric) are preserved!
    if len(body_text.split()) <= 115 and body_text in chunk_text:
        return body_text

    # Otherwise select the top 1-2 contiguous sentences with highest keyword + entity density
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body_text) if s.strip()]
    if not sentences:
        return body_text if body_text in chunk_text else chunk_text.strip()

    kws = [_normalize_vi(k) for k in indicator.get("keywords_common", [])] + [
        _normalize_vi(k) for k in indicator.get("keywords_by_industry", {}).get(industry_id, [])
    ]

    best_idx = 0
    best_score = -1.0
    for idx, sent in enumerate(sentences):
        norm_s = _normalize_vi(sent)
        ents = extract_dti_entities(sent)
        kw_hits = sum(1 for k in kws if k and k in norm_s)
        ent_hits = (
            len(ents["METRIC_NUM"]) * 1.5
            + len(ents["TECH_SYS"]) * 1.2
            + len(ents["ORG_ROLE"]) * 1.0
            + len(ents["PLAN_KW"]) * 0.8
        )
        sc = kw_hits + ent_hits
        if sc > best_score:
            best_score = sc
            best_idx = idx

    # Include adjacent sentence if it fits within ~95 words and is a contiguous substring of body_text
    selected = sentences[best_idx]
    if best_idx + 1 < len(sentences):
        pair_candidate = f"{sentences[best_idx]} {sentences[best_idx + 1]}"
        if len(pair_candidate.split()) <= 105 and pair_candidate in chunk_text:
            selected = pair_candidate
    elif best_idx - 1 >= 0:
        pair_candidate = f"{sentences[best_idx - 1]} {sentences[best_idx]}"
        if len(pair_candidate.split()) <= 105 and pair_candidate in chunk_text:
            selected = pair_candidate

    if selected in chunk_text:
        return selected
    return body_text if body_text in chunk_text else chunk_text.strip()


NEGATION_PHRASES = (
    "chưa triển khai",
    "chưa áp dụng",
    "chưa thực hiện",
    "chưa có",
    "không triển khai",
    "chưa đầu tư",
    "chưa xây dựng",
    "chưa hoàn thành",
    "chưa vận hành",
    "chưa đưa vào",
)

# Positive compliance/security absence phrases must NEVER trigger VERIFIED_ZERO negation
POSITIVE_ABSENCE_SECURITY_RE = re.compile(
    r"(?:chưa\s+(?:ghi nhận|có|xảy ra|phát sinh)|không\s+(?:ghi nhận|có|xảy ra|phát sinh|để xảy ra))\s+"
    r"(?:bất kỳ\s+)?(?:sự cố|vi phạm|khiếu nại|rủi ro|tấn công|thất thoát|rò rỉ|gián đoạn|lỗi bảo mật|mất an toàn)",
    flags=re.IGNORECASE,
)


def _clause_has_true_negation(norm_clause: str) -> bool:
    """Checks for feature negation after stripping positive security/zero-incident phrases."""
    if not norm_clause:
        return False
    cleaned = POSITIVE_ABSENCE_SECURITY_RE.sub(" ", norm_clause)
    return any(neg in cleaned for neg in NEGATION_PHRASES)


PLAN_TARGET_PHRASES = (
    "dự kiến",
    "kế hoạch",
    "mục tiêu",
    "định hướng",
    "chiến lược đến",
    "lộ trình",
    "sẽ triển khai",
    "vào năm tới",
    "trong năm tới",
    "giai đoạn tới",
    "phấn đấu",
    "kỳ vọng",
    "hướng tới",
    "nghiên cứu triển khai",
    "nghiên cứu phát triển",
    "trong tương lai",
    "sắp tới",
    "đang xây dựng lộ trình",
    "đã xây dựng kế hoạch",
    "will implement",
    "planned",
    "roadmap",
)

FUTURE_YEAR_CONTEXT_RE = re.compile(
    r"\b(?:năm|đến|đến năm|giai đoạn|trong năm|by|through)\s+(20(?:2[6-9]|3[0-5]))\b",
    flags=re.IGNORECASE,
)

ACTIVE_DEPLOYMENT_PHRASES = (
    "đã triển khai",
    "đang triển khai",
    "được triển khai",
    "đã vận hành",
    "đang vận hành",
    "đưa vào vận hành",
    "vận hành chính thức",
    "vận hành đồng bộ",
    "vận hành hiệu quả",
    "chính thức hoạt động",
    "đã hoàn thành",
    "hoàn thành triển khai",
    "hoàn thành xây dựng",
    "hoàn thành chuyển đổi",
    "hoàn thành vận hành",
    "đã áp dụng",
    "đang áp dụng",
    "được ứng dụng",
    "đã thành lập",
    "trực tiếp chỉ đạo",
    "đã xây dựng và vận hành",
    "đã xây dựng",
    "đã thiết lập",
    "đã trang bị",
    "đã chuyển dịch",
    "đã tích hợp",
    "đã kết nối",
    "kết nối thành công",
    "đạt chứng nhận",
    "được cấp chứng nhận",
    "duy trì vận hành",
    "ra mắt",
    "đưa ra thị trường",
    "đã phê duyệt và triển khai",
    "đã phê duyệt và đang triển khai",
    "đã phê duyệt và giải ngân",
    "đã giải ngân",
    "đã phê duyệt kế hoạch phân bổ ngân sách",
    "đã ban hành và triển khai",
    "đang thử nghiệm",
    "đã thử nghiệm",
    "triển khai thử nghiệm",
    "triển khai pilot",
    "implemented",
    "deployed",
    "launched",
    "certified",
    "in production",
)

DEPLOYMENT_VERBS = list(ACTIVE_DEPLOYMENT_PHRASES)
FUTURE_ONLY_PHRASES = list(PLAN_TARGET_PHRASES)


def _clause_has_active_deployment(norm_clause: str) -> bool:
    """
    Checks whether a normalized clause expresses non-negated current/completed
    operational deployment or pilot execution rather than a future plan/intention.
    """
    if not norm_clause:
        return False
    if _clause_has_true_negation(norm_clause):
        return False
    # Exclude pure plan-building phrases
    if any(
        p in norm_clause
        for p in (
            "đã xây dựng kế hoạch",
            "đang xây dựng lộ trình",
            "dự kiến triển khai",
            "sẽ triển khai",
            "nghiên cứu triển khai",
            "kế hoạch triển khai",
            "kế hoạch nghiên cứu triển khai",
        )
    ):
        # Unless there is also an explicit completed deployment verb in the same clause
        if not any(
            v in norm_clause
            for v in (
                "đã triển khai",
                "đang triển khai",
                "đã vận hành",
                "đang vận hành",
                "đưa vào vận hành",
                "đã hoàn thành",
                "đã áp dụng",
            )
        ):
            return False

    if any(v in norm_clause for v in ACTIVE_DEPLOYMENT_PHRASES):
        return True

    # Check standalone deployment/execution verbs when NOT governed by plan/future markers
    has_future_marker = any(
        p in norm_clause
        for p in (
            "dự kiến",
            "kế hoạch",
            "mục tiêu",
            "định hướng",
            "lộ trình",
            "sẽ ",
            "nghiên cứu",
            "vào năm tới",
            "trong năm tới",
            "giai đoạn tới",
            "phấn đấu",
            "kỳ vọng",
            "hướng tới",
            "trong tương lai",
            "sắp tới",
            "will ",
            "planned",
            "roadmap",
        )
    ) or bool(FUTURE_YEAR_CONTEXT_RE.search(norm_clause))

    if not has_future_marker and re.search(
        r"(?<![\wÀ-ỹ])(?:áp dụng|thử nghiệm|pilot|vận hành|số hóa|tự động hóa|kết nối|xử lý|phục vụ|tích hợp|nâng cấp|operational)(?![\wÀ-ỹ])",
        norm_clause,
    ):
        return True

    return False


def _clause_has_future_plan(norm_clause: str) -> bool:
    """Checks whether a normalized clause contains future plan/target markers or future years 2026..2035."""
    if not norm_clause:
        return False
    # Ignore "theo định hướng tiêu chuẩn ISO 27001" or "kế hoạch phân bổ ngân sách" when actively deployed
    cleaned = norm_clause
    if _clause_has_active_deployment(norm_clause):
        cleaned = cleaned.replace("theo định hướng tiêu chuẩn", "")
        cleaned = cleaned.replace("đã phê duyệt kế hoạch phân bổ ngân sách", "")
        cleaned = cleaned.replace("hoàn thành 100% chỉ tiêu kế hoạch", "")
        cleaned = re.sub(
            r"đã hoàn thành\s+\d+(?:[.,]\d+)?\s*%\s+(?:các\s+)?(?:sáng kiến|mục tiêu|dự án|chỉ tiêu)[^.;]*",
            "",
            cleaned,
        )

    if any(p in cleaned for p in PLAN_TARGET_PHRASES):
        return True
    if FUTURE_YEAR_CONTEXT_RE.search(cleaned):
        return True
    return False


def classify_evidence_modality(text: str) -> Dict[str, Any]:
    """
    Analyzes clause/sentence modality and temporality of an evidence passage to distinguish:
      1. NEGATED ("chưa triển khai", "không triển khai", ... without future plan)
         -> max_score = 0, status_flag = "VERIFIED_ZERO", evidence_state = "VERIFIED_ZERO"
      2. PLAN_ONLY (future plan / target only, or negated + future plan)
         -> max_score = 1, target numbers classified as TARGET_METRIC (never METRIC_NUM)
      3. DEPLOYED_PARTIAL (deployed / in-progress / pilot without achieved operational metric)
         -> max_score = 2
      4. ACHIEVED_QUANTITATIVE (non-negated, non-plan deployment + genuine achieved operational metric)
         -> max_score = 3
    """
    if not text or not str(text).strip():
        return {
            "modality": "NO_EVIDENCE",
            "max_score": 0,
            "status_flag": "NO_EVIDENCE",
            "evidence_state": "NO_EVIDENCE",
            "is_negated": False,
            "is_plan_only": False,
            "has_future_plan": False,
            "has_active_deployment": False,
            "has_achieved_metric": False,
            "achieved_metrics": [],
            "target_metrics": [],
            "explanation": "Không có dữ liệu bằng chứng trong đoạn văn bản.",
        }

    raw_str = str(text).strip()
    lines = [ln.strip() for ln in raw_str.split("\n") if ln.strip()]
    if len(lines) >= 2 and len(lines[0]) <= 125 and not lines[0].endswith("."):
        body_text = "\n".join(lines[1:]).strip()
    else:
        body_text = raw_str

    # Split into sentences and sub-clauses (splitting on coordinating conjunctions before negation/plan)
    raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", body_text) if s.strip()]
    clauses: List[str] = []
    for sent in raw_sentences:
        sub_parts = re.split(
            r"(?:[,;]\s*|\s+(?:và|nhưng|tuy nhiên|đồng thời)\s+)"
            r"(?=(?:chưa|không|dự kiến|kế hoạch|mục tiêu|định hướng|lộ trình|sẽ|vào năm tới|trong năm tới|giai đoạn tới|phấn đấu|kỳ vọng|hướng tới)\b)",
            sent,
            flags=re.IGNORECASE,
        )
        for sp in sub_parts:
            if sp and sp.strip():
                clauses.append(sp.strip())

    if not clauses:
        clauses = [body_text]

    has_negation = False
    has_future_plan = False
    has_active_deployment = False
    achieved_metrics: List[str] = []
    target_metrics: List[str] = []

    for cl in clauses:
        norm_cl = _normalize_vi(cl)
        cl_neg = _clause_has_true_negation(norm_cl)
        cl_active = _clause_has_active_deployment(norm_cl)
        cl_plan = _clause_has_future_plan(norm_cl)

        if cl_neg:
            has_negation = True
        if cl_plan:
            has_future_plan = True
        if cl_active:
            has_active_deployment = True

        cl_ents = extract_dti_entities(cl)
        for tm in cl_ents.get("TARGET_NUM", []):
            if tm.lower() not in {x.lower() for x in target_metrics}:
                target_metrics.append(tm)

        for fy_match in FUTURE_YEAR_CONTEXT_RE.finditer(cl):
            fy_val = fy_match.group(0).strip()
            if fy_val.lower() not in {x.lower() for x in target_metrics}:
                target_metrics.append(fy_val)

        if cl_neg or (cl_plan and not cl_active):
            # Any numeric metric inside a negated or plan-only clause is a TARGET_METRIC, never an achieved metric
            for m_val in cl_ents.get("METRIC_NUM", []):
                if m_val.lower() not in {x.lower() for x in target_metrics}:
                    target_metrics.append(m_val)
        else:
            for m_val in cl_ents.get("METRIC_NUM", []):
                if m_val.lower() not in {x.lower() for x in achieved_metrics}:
                    achieved_metrics.append(m_val)

    # Secondary check: if the passage has NO active deployment clause at all, then any numbers
    # extracted anywhere in the passage cannot be achieved operational metrics.
    if not has_active_deployment:
        for m_val in achieved_metrics:
            if m_val.lower() not in {x.lower() for x in target_metrics}:
                target_metrics.append(m_val)
        achieved_metrics = []

    full_ents = extract_dti_entities(body_text)
    has_tech_or_org = bool(full_ents.get("TECH_SYS") or full_ents.get("ORG_ROLE"))

    if has_negation and not has_active_deployment:
        if has_future_plan:
            return {
                "modality": "PLAN_ONLY",
                "max_score": 1,
                "status_flag": "VERIFIED",
                "evidence_state": "EVIDENCE_FOUND",
                "is_negated": True,
                "is_plan_only": True,
                "has_future_plan": True,
                "has_active_deployment": False,
                "has_achieved_metric": False,
                "achieved_metrics": [],
                "target_metrics": target_metrics,
                "explanation": (
                    "Mới ở mức kế hoạch / mục tiêu dự kiến (chưa có minh chứng kết quả đã thực hiện): "
                    "Văn bản nêu rõ doanh nghiệp hiện chưa triển khai và mới dự kiến/lên kế hoạch trong tương lai."
                ),
            }
        return {
            "modality": "NEGATED",
            "max_score": 0,
            "status_flag": "VERIFIED_ZERO",
            "evidence_state": "VERIFIED_ZERO",
            "is_negated": True,
            "is_plan_only": False,
            "has_future_plan": False,
            "has_active_deployment": False,
            "has_achieved_metric": False,
            "achieved_metrics": [],
            "target_metrics": target_metrics,
            "explanation": (
                "Xác nhận chưa triển khai (VERIFIED_ZERO): Văn bản xác nhận tường minh doanh nghiệp "
                "chưa triển khai hoặc chưa áp dụng nội dung này."
            ),
        }

    if has_active_deployment:
        if achieved_metrics:
            return {
                "modality": "ACHIEVED_QUANTITATIVE",
                "max_score": 3,
                "status_flag": "VERIFIED",
                "evidence_state": "EVIDENCE_FOUND",
                "is_negated": has_negation,
                "is_plan_only": False,
                "has_future_plan": has_future_plan,
                "has_active_deployment": True,
                "has_achieved_metric": True,
                "achieved_metrics": achieved_metrics,
                "target_metrics": target_metrics,
                "explanation": (
                    f"Đã triển khai vận hành thực tế kèm minh chứng định lượng đạt được "
                    f"({', '.join(achieved_metrics[:3])})."
                ),
            }
        return {
            "modality": "DEPLOYED_PARTIAL",
            "max_score": 2,
            "status_flag": "VERIFIED",
            "evidence_state": "EVIDENCE_FOUND",
            "is_negated": has_negation,
            "is_plan_only": False,
            "has_future_plan": has_future_plan,
            "has_active_deployment": True,
            "has_achieved_metric": False,
            "achieved_metrics": [],
            "target_metrics": target_metrics,
            "explanation": (
                "Đã hoặc đang triển khai/vận hành thực tế (hoặc thử nghiệm/pilot), nhưng chưa có "
                "minh chứng số liệu định lượng kết quả vận hành thực tế (METRIC_NUM)."
            ),
        }

    if has_future_plan:
        return {
            "modality": "PLAN_ONLY",
            "max_score": 1,
            "status_flag": "VERIFIED",
            "evidence_state": "EVIDENCE_FOUND",
            "is_negated": has_negation,
            "is_plan_only": True,
            "has_future_plan": True,
            "has_active_deployment": False,
            "has_achieved_metric": False,
            "achieved_metrics": [],
            "target_metrics": target_metrics,
            "explanation": (
                "Mới ở mức kế hoạch / mục tiêu dự kiến (chưa có minh chứng kết quả đã thực hiện): "
                "Văn bản mới dừng ở định hướng, lộ trình hoặc chỉ tiêu mục tiêu trong tương lai."
            ),
        }

    if has_tech_or_org:
        return {
            "modality": "DEPLOYED_PARTIAL",
            "max_score": 2,
            "status_flag": "VERIFIED",
            "evidence_state": "EVIDENCE_FOUND",
            "is_negated": False,
            "is_plan_only": False,
            "has_future_plan": False,
            "has_active_deployment": True,
            "has_achieved_metric": False,
            "achieved_metrics": [],
            "target_metrics": target_metrics,
            "explanation": (
                "Đã ghi nhận hệ thống/bộ máy chuyên trách nhưng chưa công bố số liệu định lượng kết quả."
            ),
        }

    return {
        "modality": "NO_EVIDENCE",
        "max_score": 0,
        "status_flag": "NO_EVIDENCE",
        "evidence_state": "NO_EVIDENCE",
        "is_negated": False,
        "is_plan_only": False,
        "has_future_plan": False,
        "has_active_deployment": False,
        "has_achieved_metric": False,
        "achieved_metrics": [],
        "target_metrics": [],
        "explanation": "Không tìm thấy minh chứng triển khai hay kế hoạch cụ thể.",
    }
