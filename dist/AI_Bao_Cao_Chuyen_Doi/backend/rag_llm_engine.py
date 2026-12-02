"""
Layer 3: Hybrid RAG Retriever (Semantic Keyword Overlap + BM25 + Entity Boost)
and Multi-mode LLM / Extractive Scoring Engine for "AI Báo Cáo Chuyển Đổi".
"""

from __future__ import annotations

import datetime
import json
import math
import os
import re
import unicodedata
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from backend.dti_schema import (
    FIELD_CODES_18,
    INDUSTRIES,
    INDICATORS_18,
    MATURITY_LABELS,
    PILLARS,
    get_indicator_by_code,
    get_pillar_by_code,
)
from backend.nlp_phobert_ner import (
    PhoBERTFilter,
    classify_chunk_context,
    extract_dti_entities,
    segment_vietnamese_words,
)
from backend.pdf_processor import chunk_report_pages
from backend.weighting_reliability import (
    compute_combined_weights_18,
    compute_default_ahp_weights_18,
    compute_dti_ar_score,
    compute_field_reliability,
    compute_quote_match_score,
    compute_report_reliability,
)


def _normalize_vi(text: str) -> str:
    """Lowercases and normalizes Unicode NFC for Vietnamese keyword matching."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFC", str(text)).lower()
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def _tokenize_vi(text: str) -> List[str]:
    """Tokenizes normalized Vietnamese text into alphanumeric/Vietnamese word tokens."""
    norm = _normalize_vi(text)
    return re.findall(r"[\wÀ-ỹ]+", norm)


class HybridRAGRetriever:
    """
    Indexes PhoBERT-filtered chunks and retrieves Top-k (k=5) evidence chunks
    for each of the 18 DTI indicators (CX1..DA3) using Hybrid Scoring:
      score = 0.6 * semantic_overlap_score + 0.4 * bm25_keyword_score + entity_boost
    """

    def __init__(self, chunks: List[Dict[str, Any]], industry_id: str = "NH"):
        self.all_chunks = chunks or []
        self.industry_id = industry_id if industry_id in INDUSTRIES else "NH"

        # Prefer PhoBERT-relevant chunks; keep fallback if report has very few chunks
        relevant = [c for c in self.all_chunks if int(c.get("is_dti_relevant", 1)) == 1]
        self.indexed_chunks = relevant if len(relevant) >= 3 else list(self.all_chunks)

        # Precompute BM25 corpus statistics
        self.doc_tokens: List[List[str]] = []
        self.doc_freqs: Dict[str, int] = {}
        total_len = 0

        for ch in self.indexed_chunks:
            tokens = _tokenize_vi(ch.get("text", ""))
            self.doc_tokens.append(tokens)
            total_len += len(tokens)
            for tok in set(tokens):
                self.doc_freqs[tok] = self.doc_freqs.get(tok, 0) + 1

        self.num_docs = max(1, len(self.indexed_chunks))
        self.avg_dl = (total_len / self.num_docs) if self.num_docs > 0 else 100.0

    def _compute_bm25(self, query_tokens: List[str], doc_idx: int, k1: float = 1.5, b: float = 0.75) -> float:
        tokens = self.doc_tokens[doc_idx]
        if not tokens or not query_tokens:
            return 0.0
        dl = len(tokens)
        tf_map: Dict[str, int] = {}
        for t in tokens:
            tf_map[t] = tf_map.get(t, 0) + 1

        # Use an effective corpus size >= 18 (the 18-indicator DTI domain space)
        # so short 1-chunk or 2-chunk documents do not suffer degenerate IDF (~0.28).
        effective_n = max(18, self.num_docs)
        score = 0.0
        for qt in set(query_tokens):
            tf = tf_map.get(qt, 0)
            if tf == 0:
                continue
            df = min(effective_n, self.doc_freqs.get(qt, 0))
            idf = math.log(1.0 + (effective_n - df + 0.5) / (df + 0.5))
            denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, self.avg_dl)))
            score += idf * ((tf * (k1 + 1.0)) / max(1e-6, denom))

        # Normalize BM25 score into [0.0, 1.0] using soft saturation
        return score / (score + 3.2)

    @staticmethod
    def _contains_kw(norm_haystack: str, norm_kw: str) -> bool:
        if not norm_haystack or not norm_kw:
            return False
        pattern = rf"(?<![\wÀ-ỹ]){re.escape(norm_kw)}(?![\wÀ-ỹ])"
        return bool(re.search(pattern, norm_haystack))

    def _compute_semantic_overlap(self, indicator: Dict[str, Any], chunk: Dict[str, Any]) -> float:
        field_code = indicator["field_code"]
        chunk_text = chunk.get("text", "")
        section_title = chunk.get("section_title", "")
        norm_text = _normalize_vi(chunk_text)
        norm_title = _normalize_vi(section_title)

        # Check explicit indicator tag in heading/text (e.g. "(CX1)")
        explicit_tag = 0.0
        if re.search(rf"\b{re.escape(field_code.lower())}\b", norm_title) or re.search(
            rf"\b{re.escape(field_code.lower())}\b", norm_text
        ):
            explicit_tag = 0.52
        elif re.search(r"\b(?:cx|st|in|op|cu|da)[123]\b", norm_title) or re.search(
            r"\b(?:cx|st|in|op|cu|da)[123]\b", norm_text
        ):
            # Explicitly tagged for a DIFFERENT indicator -> zero overlap to prevent cross-indicator bleed
            return 0.0

        common_kws: List[str] = list(indicator.get("keywords_common", []))
        if field_code == "CX1" and "giao dịch số" not in common_kws:
            common_kws.append("giao dịch số")

        ind_kws_map: Dict[str, List[str]] = indicator.get("keywords_by_industry", {})
        ind_kws: List[str] = list(ind_kws_map.get(self.industry_id, []))
        all_other_ind_kws: List[str] = []
        for k_list in ind_kws_map.values():
            all_other_ind_kws.extend(k_list)

        # If chunk does NOT have an explicit tag for IN2, avoid letting standalone "CRM" bleed into IN2
        # when the chunk is about customer channels / sales / marketing (CX1/CX2/CX3) and has no ERP/Core keywords.
        if field_code == "IN2" and explicit_tag == 0.0:
            has_core_erp_kw = any(
                self._contains_kw(norm_text, _normalize_vi(k))
                for k in (
                    "erp",
                    "sap",
                    "s/4hana",
                    "oracle",
                    "core banking",
                    "hệ thống quản trị lõi",
                    "phần mềm quản trị",
                    "hệ thống thông tin quản lý",
                    "tích hợp hệ thống",
                    "temenos",
                    "silverlake",
                    "mes",
                    "dms",
                )
            )
            if not has_core_erp_kw and any(
                self._contains_kw(norm_text, _normalize_vi(cx_k))
                for cx_k in (
                    "giao dịch số",
                    "kênh số",
                    "bán hàng",
                    "cá nhân hóa",
                    "chăm sóc khách hàng",
                    "đa kênh",
                    "omnichannel",
                    "omni-channel",
                )
            ):
                common_kws = [k for k in common_kws if _normalize_vi(k) != "crm"]

        phrase_hits = 0.0
        for kw in common_kws:
            n_kw = _normalize_vi(kw)
            if n_kw and self._contains_kw(norm_text, n_kw):
                phrase_hits += 1.0
                if self._contains_kw(norm_title, n_kw):
                    phrase_hits += 0.5

        norm_ind_kws = {_normalize_vi(x) for x in ind_kws if x}
        for kw in ind_kws:
            n_kw = _normalize_vi(kw)
            if n_kw and self._contains_kw(norm_text, n_kw):
                phrase_hits += 1.25
                if self._contains_kw(norm_title, n_kw):
                    phrase_hits += 0.5

        for kw in all_other_ind_kws:
            n_kw = _normalize_vi(kw)
            if n_kw and n_kw not in norm_ind_kws and self._contains_kw(norm_text, n_kw):
                phrase_hits += 0.75

        # Require at least one indicator-specific keyword match or explicit indicator code tag.
        # Generic field_name words ("hệ", "thống", "số", "quản", "trị") alone must NOT trigger false matches.
        if explicit_tag == 0.0 and phrase_hits <= 0.0:
            return 0.0

        # Also check field_name token overlap only when indicator keywords/tag already matched
        field_name_tokens = [
            t
            for t in _tokenize_vi(indicator.get("field_name", ""))
            if len(t) > 2
            and t not in {"cho", "của", "và", "các", "trên", "trong", "hoặc", "với", "hệ", "thống", "số"}
        ]
        chunk_token_set = set(_tokenize_vi(chunk_text))
        fn_overlap = (
            sum(1 for t in field_name_tokens if t in chunk_token_set) / max(1, len(field_name_tokens))
            if field_name_tokens
            else 0.0
        )

        # Since keywords_common are synonyms/alternatives for the indicator, matching >= 1 domain keyword
        # already establishes strong semantic relevance to this indicator.
        phrase_score = min(1.0, 0.55 + 0.22 * phrase_hits) if phrase_hits > 0 else 0.0
        sem_score = min(1.0, explicit_tag + 0.72 * phrase_score + 0.28 * fn_overlap)
        return round(sem_score, 4)

    def retrieve_for_indicator(self, field_code: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """Retrieves Top-k ranked chunks for a specific indicator `field_code`."""
        indicator = get_indicator_by_code(field_code)
        if not indicator or not self.indexed_chunks:
            return []

        common_kws = indicator.get("keywords_common", [])
        ind_kws = indicator.get("keywords_by_industry", {}).get(self.industry_id, [])
        query_str = " ".join([indicator.get("field_name", "")] + common_kws + ind_kws)
        query_tokens = _tokenize_vi(query_str)
        expected_ents = set(indicator.get("expected_entities", []))

        scored_chunks: List[Dict[str, Any]] = []
        for idx, ch in enumerate(self.indexed_chunks):
            sem_score = self._compute_semantic_overlap(indicator, ch)
            bm25_score = self._compute_bm25(query_tokens, idx)

            # Strict indicator relevance: if semantic overlap is 0 (no indicator keywords/tag matched),
            # do NOT let generic BM25 words or entity boosts create cross-indicator false positives.
            if sem_score <= 0.0:
                hybrid_score = 0.0
            else:
                ents = ch.get("detected_entities") or extract_dti_entities(ch.get("text", ""))
                ent_boost = 0.0
                for e_type in expected_ents:
                    if ents.get(e_type):
                        ent_boost += 0.05
                ent_boost = min(0.14, ent_boost)

                hybrid_score = 0.65 * sem_score + 0.35 * bm25_score + ent_boost
                phobert_prob = float(ch.get("phobert_prob", 0.5))
                if phobert_prob < 0.45:
                    hybrid_score *= 0.35

            hybrid_score = round(max(0.0, min(0.99, hybrid_score)), 4)

            item = dict(ch)
            item["retrieval_score"] = hybrid_score
            item["semantic_overlap_score"] = round(sem_score, 4)
            item["bm25_keyword_score"] = round(bm25_score, 4)
            scored_chunks.append(item)

        scored_chunks.sort(key=lambda x: (x["retrieval_score"], x.get("phobert_prob", 0.0)), reverse=True)
        return scored_chunks[:top_k]

    def retrieve_all_18(self, top_k: int = 5) -> Dict[str, List[Dict[str, Any]]]:
        """Retrieves Top-k chunks for all 18 DTI indicators (CX1..DA3)."""
        return {code: self.retrieve_for_indicator(code, top_k=top_k) for code in FIELD_CODES_18}


def build_pillar_prompt(
    pillar_code: str,
    indicators: List[Dict[str, Any]],
    retrieved_chunks_by_field: Dict[str, List[Dict[str, Any]]],
    company_info: Dict[str, Any],
) -> str:
    """
    Builds the structured Vietnamese RAG prompt for a pillar (3 indicators)
    enforcing Rubric 0-3 scoring rules and verbatim evidence quoting.
    """
    pillar_obj = get_pillar_by_code(pillar_code) or {"pillar_code": pillar_code, "pillar_name": pillar_code}
    comp_name = company_info.get("company_name", "Doanh nghiệp")
    ticker = company_info.get("ticker", "N/A")
    industry_id = company_info.get("industry_id", "NH")
    industry_name = INDUSTRIES.get(industry_id, industry_id)
    fiscal_year = company_info.get("fiscal_year", 2024)

    ind_lines: List[str] = []
    evidence_lines: List[str] = []

    for ind in indicators:
        fc = ind["field_code"]
        rubric = ind.get("rubric", {})
        ind_lines.append(
            f"- [{fc}] {ind['field_name']}:\n"
            f"  + Câu hỏi kiểm chứng: {ind.get('verification_question', '')}\n"
            f"  + Mức 0: {rubric.get(0, 'Chưa đề cập')}\n"
            f"  + Mức 1: {rubric.get(1, 'Định hướng / Kế hoạch')}\n"
            f"  + Mức 2: {rubric.get(2, 'Đang triển khai / Vận hành từng phần')}\n"
            f"  + Mức 3: {rubric.get(3, 'Vận hành hiệu quả / Có minh chứng định lượng')}"
        )

        chunks = retrieved_chunks_by_field.get(fc, [])[:3]
        if not chunks:
            evidence_lines.append(f"=== BẰNG CHỨNG CHO {fc}: Không tìm thấy đoạn văn liên quan ===")
        else:
            evidence_lines.append(f"=== BẰNG CHỨNG TRUY XUẤT CHO {fc} ===")
            for ch in chunks:
                evidence_lines.append(
                    f"[Chunk: {ch.get('chunk_id')} | Trang {ch.get('page_no')} | Độ khớp RAG: {ch.get('retrieval_score', 0):.2f}]\n"
                    f"{ch.get('text', '')}"
                )

    prompt = (
        f"Bạn là Chuyên gia Kiểm toán và Đánh giá Chuyển đổi số Quốc gia (theo Quyết định 2158/QĐ-BTTTT).\n"
        f"Nhiệm vụ: Phân tích Báo cáo thường niên năm {fiscal_year} của {comp_name} (Mã CK: {ticker}, Ngành: {industry_name}) "
        f"cho Trụ cột {pillar_obj['pillar_code']} - {pillar_obj['pillar_name']}.\n\n"
        f"QUY TẮC CHẤM ĐIỂM RUBRIC 0-3 BẮT BUỘC:\n"
        f"1. Tuyệt đối KHÔNG suy diễn ngoài văn bản truy xuất. Mọi điểm > 0 phải trích dẫn NGUYÊN VĂN (verbatim substring) câu bằng chứng trong `evidence_quote` kèm `page_no`.\n"
        f"2. Mức 3 bắt buộc phải có số liệu định lượng cụ thể (METRIC_NUM: %, tỷ đồng, triệu người dùng...) đi kèm hệ thống/vận hành thực tế.\n"
        f"3. Mức 2 khi đã triển khai hệ thống/bộ máy (TECH_SYS / ORG_ROLE) nhưng chưa công bố số liệu định lượng kết quả.\n"
        f"4. Mức 1 khi mới dừng ở định hướng, lộ trình, dự kiến, kế hoạch trong tương lai (PLAN_KW).\n"
        f"5. Mức 0 khi không có thông tin liên quan trong báo cáo.\n\n"
        f"DANH SÁCH 03 CHỈ BÁO CẦN ĐÁNH GIÁ:\n"
        + "\n".join(ind_lines)
        + "\n\nCÁC ĐOẠN VĂN BẢN TRUY XUẤT TỪ BÁO CÁO PDF (HYBRID RAG):\n"
        + "\n\n".join(evidence_lines)
        + "\n\nHãy trả về kết quả định dạng JSON chuẩn với khóa `evaluations` là danh sách gồm 3 phần tử ứng với 3 chỉ báo trên, "
        "mỗi phần tử gồm: `field_code`, `score_suggested` (0..3), `evidence_quote` (trích nguyên văn từ chunk), `page_no` (số nguyên), `chunk_id`, `rationale` (giải thích tiếng Việt ngắn gọn)."
    )
    return prompt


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


def _score_indicator_local_builtin(
    indicator: Dict[str, Any],
    retrieved_chunks: List[Dict[str, Any]],
    industry_id: str,
) -> Dict[str, Any]:
    """
    Deterministic, rubric-verified local scoring engine (Layer 3 fallback / local_builtin).
    Inspects the top retrieved chunk, extracts a verbatim evidence_quote, classifies
    sentence modality/temporality (`classify_evidence_modality`), and assigns score 0, 1, 2, or 3
    according to Decision 2158 rubric without artificial floor boosting.
    """
    field_code = indicator["field_code"]
    field_name = indicator["field_name"]

    if not retrieved_chunks:
        empty_rationale = f"Không tìm thấy đoạn văn bản nào trong báo cáo đề cập đến chỉ báo {field_code} ({field_name})."
        return {
            "field_code": field_code,
            "score_suggested": 0,
            "evidence_quote": "",
            "page_no": None,
            "chunk_id": "",
            "section_title": "",
            "source_chunk_text": "",
            "detected_entities": {"TECH_SYS": [], "ORG_ROLE": [], "PLAN_KW": [], "METRIC_NUM": [], "TARGET_NUM": []},
            "retrieval_score": 0.0,
            "phobert_prob": 0.0,
            "pdf_page_quality": 1.0,
            "evidence_modality": "NO_EVIDENCE",
            "evidence_state": "NO_EVIDENCE",
            "status_flag": "NO_EVIDENCE",
            "rationale": empty_rationale,
        }

    first_chunk = retrieved_chunks[0]
    top_ret = float(first_chunk.get("retrieval_score", 0.0))
    top_prob = float(first_chunk.get("phobert_prob", 0.0))
    raw_top_qual = first_chunk.get("text_quality")
    if raw_top_qual is None:
        raw_top_qual = first_chunk.get("ocr_confidence")
    top_page_qual = float(raw_top_qual) if raw_top_qual is not None else 1.0

    # Evaluate Top-3 retrieved chunks so multi-page evidence is aggregated rather than
    # relying blindly on retrieved_chunks[0] (fixes QM_ZERO_CHUNK_SUPPRESSION & multi-page miss).
    candidates: List[Dict[str, Any]] = []
    suppressed_reason = ""
    for rank_idx, cand in enumerate(retrieved_chunks[:3]):
        c_ret = float(cand.get("retrieval_score", 0.0))
        c_sem = float(cand.get("semantic_overlap_score", 0.0))
        c_prob = float(cand.get("phobert_prob", 0.0))
        c_text = str(cand.get("text", ""))
        if c_ret < 0.20 or c_sem < 0.12:
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = f"độ khớp ngữ nghĩa RAG = {c_ret:.2f} < ngưỡng 0.20"
            continue
        if c_prob < 0.30 and c_sem < 0.25:
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = f"xác suất lọc PhoBERT = {c_prob:.2f} và độ khớp từ khóa = {c_sem:.2f} thấp"
            continue
        if rank_idx > 0 and c_ret < max(0.22, top_ret * 0.70):
            continue

        c_ctx_label = str(cand.get("context_label") or "")
        if not c_ctx_label:
            c_ctx_label = str(classify_chunk_context(c_text, cand.get("detected_entities"))["context_label"])
        if c_ctx_label in ("MACRO_INDUSTRY_BOILERPLATE", "ACCOUNTING_AUDIT_NOISE"):
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = f"đoạn văn mang ngữ cảnh nhiễu vĩ mô/kế toán ({c_ctx_label})"
            continue
        if c_ctx_label == "VENDOR_B2B_CONTRACT" and field_code != "ST3":
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = "đoạn văn mô tả hợp đồng bán giải pháp B2B cho bên thứ ba, không phải CĐS nội bộ"
            continue

        c_quote = _select_verbatim_evidence_quote(c_text, indicator, industry_id)
        q_ctx_label = str(classify_chunk_context(c_quote)["context_label"])
        if q_ctx_label in ("MACRO_INDUSTRY_BOILERPLATE", "ACCOUNTING_AUDIT_NOISE") or (
            q_ctx_label == "VENDOR_B2B_CONTRACT" and field_code != "ST3"
        ):
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = f"trích dẫn mang ngữ cảnh {q_ctx_label}, không phản ánh CĐS nội bộ"
            continue

        c_mod = classify_evidence_modality(c_quote)
        c_modality = c_mod["modality"]
        c_max_score = int(c_mod["max_score"])

        c_ents = extract_dti_entities(c_quote)
        chunk_ents = cand.get("detected_entities") or extract_dti_entities(c_text)
        for k in ("TECH_SYS", "ORG_ROLE", "PLAN_KW", "TARGET_NUM"):
            merged = list(c_ents.get(k, []))
            for item in chunk_ents.get(k, []):
                if item.lower() not in {x.lower() for x in merged}:
                    merged.append(item)
            c_ents[k] = merged
        c_ents["METRIC_NUM"] = list(c_mod.get("achieved_metrics", []))
        for t_item in c_mod.get("target_metrics", []):
            if t_item.lower() not in {x.lower() for x in c_ents.get("TARGET_NUM", [])}:
                c_ents.setdefault("TARGET_NUM", []).append(t_item)

        if c_modality == "NEGATED":
            c_score = 0
        elif c_modality == "PLAN_ONLY":
            c_score = 1
        elif c_modality == "ACHIEVED_QUANTITATIVE" and len(c_ents["METRIC_NUM"]) > 0:
            c_score = min(3, c_max_score)
        elif c_modality == "DEPLOYED_PARTIAL" or len(c_ents["TECH_SYS"]) > 0 or len(c_ents["ORG_ROLE"]) > 0:
            c_score = min(2, c_max_score) if c_max_score > 0 else 0
        else:
            c_score = min(1, c_max_score)

        raw_pq = cand.get("text_quality")
        if raw_pq is None:
            raw_pq = cand.get("ocr_confidence")
        candidates.append(
            {
                "chunk": cand,
                "quote": c_quote,
                "modality_info": c_mod,
                "modality": c_modality,
                "max_score": c_max_score,
                "entities": c_ents,
                "score": c_score,
                "ret_score": c_ret,
                "phobert_prob": c_prob,
                "pdf_page_quality": float(raw_pq) if raw_pq is not None else 1.0,
            }
        )

    # Rule 0: No qualifying evidence passed retrieval, quality, and subject/context filters
    if not candidates:
        reason_detail = suppressed_reason or f"độ khớp ngữ nghĩa RAG = {top_ret:.2f} < ngưỡng 0.20"
        no_ev_rationale = (
            f"Chưa ghi nhận minh chứng trực tiếp cho {field_code} ({field_name}) trong báo cáo thường niên "
            f"({reason_detail})."
        )
        return {
            "field_code": field_code,
            "score_suggested": 0,
            "evidence_quote": "",
            "page_no": None,
            "chunk_id": "",
            "section_title": "",
            "source_chunk_text": "",
            "detected_entities": {"TECH_SYS": [], "ORG_ROLE": [], "PLAN_KW": [], "METRIC_NUM": [], "TARGET_NUM": []},
            "retrieval_score": round(top_ret, 4),
            "phobert_prob": round(top_prob, 4),
            "pdf_page_quality": round(top_page_qual, 4),
            "evidence_modality": "NO_EVIDENCE",
            "evidence_state": "NO_EVIDENCE",
            "status_flag": "NO_EVIDENCE",
            "rationale": no_ev_rationale,
        }

    # Pick strongest qualifying candidate across Top-3 (highest score, then retrieval score)
    chosen = max(candidates, key=lambda item: (item["score"], item["ret_score"]))
    best = chosen["chunk"]
    ret_score = chosen["ret_score"]
    phobert_prob = chosen["phobert_prob"]
    chunk_text = str(best.get("text", ""))
    pdf_page_quality = chosen["pdf_page_quality"]
    quote = chosen["quote"]
    modality_info = chosen["modality_info"]
    modality = chosen["modality"]
    max_allowed_score = chosen["max_score"]
    entities = chosen["entities"]

    supporting_pages = sorted(
        {
            int(c["chunk"].get("page_no", 1))
            for c in candidates
            if c["score"] > 0 and int(c["chunk"].get("page_no", 1)) != int(best.get("page_no", 1))
        }
    )
    support_note = (
        f" (đối chiếu thêm Trang {', '.join(str(p) for p in supporting_pages[:2])})"
        if supporting_pages
        else ""
    )

    has_metric = len(entities["METRIC_NUM"]) > 0
    has_tech = len(entities["TECH_SYS"]) > 0
    has_org = len(entities["ORG_ROLE"]) > 0

    if modality == "NEGATED":
        score = 0
        evidence_state = "VERIFIED_ZERO"
        status_flag = "VERIFIED_ZERO"
        rationale = (
            f"Mức 0 (Xác nhận chưa triển khai - VERIFIED_ZERO): Báo cáo xác nhận tường minh doanh nghiệp "
            f"chưa triển khai {field_name} tại Trang {best.get('page_no')}."
        )
    elif modality == "PLAN_ONLY":
        score = 1
        evidence_state = "EVIDENCE_FOUND"
        status_flag = "VERIFIED"
        plan_preview = ", ".join((entities.get("PLAN_KW", []) + entities.get("TARGET_NUM", []))[:3]) or "định hướng/kế hoạch"
        rationale = (
            f"Mức 1 (Định hướng / Kế hoạch): Mới ở mức kế hoạch / mục tiêu dự kiến (chưa có minh chứng kết quả đã thực hiện) "
            f"cho {field_name} tại Trang {best.get('page_no')}{support_note} ({plan_preview})."
        )
    elif modality == "ACHIEVED_QUANTITATIVE" and has_metric:
        score = min(3, max_allowed_score)
        evidence_state = "EVIDENCE_FOUND"
        status_flag = "VERIFIED"
        metric_preview = ", ".join(entities["METRIC_NUM"][:3])
        sys_preview = ", ".join((entities["TECH_SYS"] + entities["ORG_ROLE"])[:3]) or "hệ thống số"
        rationale = (
            f"Mức 3 (Vận hành hiệu quả / Có minh chứng định lượng): Đã triển khai vận hành {sys_preview} "
            f"kèm minh chứng định lượng cụ thể ({metric_preview}) tại Trang {best.get('page_no')}{support_note}."
        )
    elif modality == "DEPLOYED_PARTIAL" or has_tech or has_org:
        score = min(2, max_allowed_score) if max_allowed_score > 0 else 0
        evidence_state = "EVIDENCE_FOUND" if score > 0 else "NO_EVIDENCE"
        status_flag = "VERIFIED" if score > 0 else "NO_EVIDENCE"
        sys_preview = ", ".join((entities["TECH_SYS"] + entities["ORG_ROLE"])[:3]) or field_name
        rationale = (
            f"Mức 2 (Đang triển khai / Vận hành từng phần): Đã ghi nhận triển khai/vận hành ({sys_preview}) "
            f"tại Trang {best.get('page_no')}{support_note}, nhưng chưa công bố chỉ số đo lường kết quả định lượng đã đạt (METRIC_NUM)."
        )
    else:
        score = min(1, max_allowed_score)
        evidence_state = "EVIDENCE_FOUND" if score > 0 else "NO_EVIDENCE"
        status_flag = "VERIFIED" if score > 0 else "NO_EVIDENCE"
        rationale = (
            f"Mức 1 (Định hướng / Kế hoạch): Mới ở mức kế hoạch / mục tiêu dự kiến (chưa có minh chứng kết quả đã thực hiện) "
            f"liên quan đến {field_name} tại Trang {best.get('page_no')}{support_note}."
        )

    # Pass true, uninflated retrieval_score and phobert_prob without artificial floor boosting
    return {
        "field_code": field_code,
        "score_suggested": score,
        "evidence_quote": quote,
        "page_no": int(best.get("page_no", 1)),
        "chunk_id": str(best.get("chunk_id", "")),
        "section_title": str(best.get("section_title", "")),
        "source_chunk_text": chunk_text,
        "detected_entities": entities,
        "retrieval_score": round(ret_score, 4),
        "phobert_prob": round(phobert_prob, 4),
        "pdf_page_quality": round(pdf_page_quality, 4),
        "evidence_modality": modality,
        "evidence_state": evidence_state,
        "status_flag": status_flag,
        "rationale": rationale,
    }


def _call_external_llm_pillar(
    prompt: str,
    mode: str,
    llm_config: Optional[Dict[str, Any]] = None,
) -> Optional[List[Dict[str, Any]]]:
    """
    Optional REST connector for `online` (Gemini / OpenAI compatible) or `local_ollama`
    (http://localhost:11434/api/generate). Gracefully returns None on any error/timeout
    so the caller seamlessly falls back to `local_builtin`.
    """
    cfg = dict(llm_config or {})
    if mode == "local_ollama" and not cfg.get("base_url"):
        env_ollama = os.environ.get("OLLAMA_BASE_URL", "").strip()
        if env_ollama:
            cfg["base_url"] = env_ollama.rstrip("/") + "/api/generate" if not env_ollama.endswith("/api/generate") else env_ollama
    if mode == "online" and not cfg.get("api_key"):
        model_hint = str(cfg.get("model_name") or "").lower()
        if "gpt" in model_hint:
            cfg["api_key"] = os.environ.get("OPENAI_API_KEY", "").strip()
        else:
            cfg["api_key"] = os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("OPENAI_API_KEY", "").strip()

    try:
        if mode == "local_ollama":
            model_name = cfg.get("model_name") or os.environ.get("OLLAMA_MODEL_NAME", "qwen2.5:7b")
            url = cfg.get("base_url") or "http://localhost:11434/api/generate"
            payload = json.dumps(
                {
                    "model": model_name,
                    "prompt": prompt,
                    "format": "json",
                    "stream": False,
                    "options": {"temperature": 0.0},
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
            )
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                parsed = json.loads(body.get("response", "{}"))
                if isinstance(parsed, dict) and isinstance(parsed.get("evaluations"), list):
                    return parsed["evaluations"]

        elif mode == "online" and cfg.get("api_key"):
            api_key = str(cfg["api_key"]).strip()
            model_name = cfg.get("model_name") or os.environ.get("LLM_ONLINE_MODEL", "gemini-2.5-flash")
            if "gpt" in model_name.lower():
                url = "https://api.openai.com/v1/chat/completions"
                payload = json.dumps(
                    {
                        "model": model_name,
                        "temperature": 0.0,
                        "response_format": {"type": "json_object"},
                        "messages": [{"role": "user", "content": prompt}],
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {api_key}",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    content = body["choices"][0]["message"]["content"]
                    parsed = json.loads(content)
                    if isinstance(parsed.get("evaluations"), list):
                        return parsed["evaluations"]
            else:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
                payload = json.dumps(
                    {
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": 0.0,
                            "responseMimeType": "application/json",
                        },
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    text_out = body["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(text_out)
                    if isinstance(parsed.get("evaluations"), list):
                        return parsed["evaluations"]
    except Exception:
        return None
    return None


def analyze_report_pipeline(
    pages: List[Dict[str, Any]],
    metadata: Dict[str, Any],
    mode: str = "local_builtin",
    llm_config: Optional[Dict[str, Any]] = None,
    existing_reports_scores: Optional[List[Dict[str, float]]] = None,
) -> Dict[str, Any]:
    """
    Runs the full 4-Stage "AI Báo Cáo Chuyển Đổi" Pipeline:
      1. Sentence-aware PDF page chunking (`chunk_report_pages`)
      2. PhoBERT binary relevance filtering + 4-category NER (`PhoBERTFilter`, `extract_dti_entities`)
      3. Hybrid RAG retrieval for all 18 DTI indicators (`HybridRAGRetriever`)
      4. Multi-mode Rubric 0-3 scoring, verbatim quote extraction, AHP-Entropy weighting,
         and 4-factor Field & Report Reliability calculation (`R_k` and `R_report`).
    If the document has 0 readable pages (`is_readable == False`), halts maturity scoring
    and marks the report and all 18 indicators as `INSUFFICIENT_DATA`.
    """
    meta = metadata or {}
    ticker = str(meta.get("ticker") or "DN").strip().upper()
    fiscal_year = int(meta.get("fiscal_year") or 2024)
    report_id = str(meta.get("report_id") or f"{ticker}_{fiscal_year}").strip()
    company_name = str(meta.get("company_name") or f"Doanh nghiệp {ticker}").strip()
    industry_id = str(meta.get("industry_id") or "NH").strip().upper()
    if industry_id not in INDUSTRIES:
        industry_id = "NH"
    industry_name = INDUSTRIES[industry_id]

    now_iso = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pages_list = list(pages or [])

    readable_pages: List[Dict[str, Any]] = []
    unreadable_pages: List[Dict[str, Any]] = []
    unreadable_page_numbers: List[int] = []
    for idx, p in enumerate(pages_list):
        p_no = int(p.get("page_no") or p.get("page_number") or (idx + 1))
        p_readable = p.get("readable", p.get("is_readable", True))
        p_text = str(p.get("clean_text") if p.get("clean_text") is not None else p.get("raw_text", "")).strip()
        if p_readable is False or not p_text:
            unreadable_pages.append(p)
            unreadable_page_numbers.append(p_no)
        else:
            readable_pages.append(p)

    # Also honor explicit metadata overrides if provided
    if "unreadable_page_numbers" in meta and isinstance(meta["unreadable_page_numbers"], list):
        for p_no in meta["unreadable_page_numbers"]:
            if int(p_no) not in unreadable_page_numbers:
                unreadable_page_numbers.append(int(p_no))
    readable_pages_count = len(readable_pages)
    unreadable_pages_count = max(len(unreadable_pages), int(meta.get("unreadable_pages_count", 0) or 0))

    meta_readable_flag = meta.get("is_readable", meta.get("document_is_readable", None))
    pages_doc_readable_flag = (
        False
        if (pages_list and all(p.get("document_is_readable") is False for p in pages_list))
        else None
    )
    doc_readability_reason = str(
        meta.get("document_readability_reason")
        or (pages_list[0].get("document_readability_reason") if pages_list else "")
        or "OK"
    )
    is_document_readable = (
        (meta_readable_flag is not False)
        and (pages_doc_readable_flag is not False)
        and (len(pages_list) > 0)
        and (readable_pages_count > 0)
    )

    corrupted_pages_count = sum(1 for p in pages_list if p.get("font_corrupted"))
    legacy_repaired_spans = sum(int(p.get("legacy_font_repaired", 0) or 0) for p in pages_list)
    avg_text_quality = (
        round(sum(float(p.get("text_quality", 0.0 if p in unreadable_pages else 1.0)) for p in pages_list) / len(pages_list), 3)
        if pages_list
        else 0.0
    )

    # Handle Unreadable / Blank / Scan-without-OCR / Low-coverage multi-page documents immediately (`INSUFFICIENT_DATA`)
    if not is_document_readable:
        combined_weights = compute_combined_weights_18(existing_reports_scores, alpha=0.5)
        ahp_summary = compute_default_ahp_weights_18()
        none_scores_map: Dict[str, Optional[float]] = {fc: None for fc in FIELD_CODES_18}
        dti_ar_result = compute_dti_ar_score(none_scores_map, combined_weights=combined_weights)
        if doc_readability_reason == "LOW_READABLE_PAGE_COVERAGE_OCR_REQUIRED":
            insufficient_msg = (
                f"Không đủ dữ liệu toàn tài liệu: Chỉ trích xuất được {readable_pages_count}/{len(pages_list)} trang "
                f"văn bản sạch ({unreadable_pages_count} trang ảnh scan/lỗi font), chưa đủ độ phủ để kết luận DTI (cần OCR)."
            )
        else:
            insufficient_msg = (
                "Không đủ dữ liệu: Tài liệu trống hoặc là bản scan ảnh/lỗi font/chỉ có chữ ký số chưa trích xuất được văn bản "
                "(cần OCR hoặc rà soát thủ công)."
            )

        labeled_18_indicators: List[Dict[str, Any]] = []
        for ind in INDICATORS_18:
            fc = ind["field_code"]
            w_info = combined_weights[fc]
            rel_breakdown = compute_field_reliability(
                field_code=fc,
                score_suggested=None,
                quote_text="",
                source_chunk_text="",
                detected_entities={"TECH_SYS": [], "ORG_ROLE": [], "PLAN_KW": [], "METRIC_NUM": [], "TARGET_NUM": []},
                nlp_prob=0.0,
                retrieval_sim=0.0,
                pdf_page_quality=0.0,
                evidence_state="INSUFFICIENT_DATA",
                status_flag="INSUFFICIENT_DATA",
            )
            labeled_18_indicators.append(
                {
                    "field_code": fc,
                    "pillar_code": ind["pillar_code"],
                    "pillar_name": ind["pillar_name"],
                    "field_name": ind["field_name"],
                    "verification_question": ind.get("verification_question", ""),
                    "ai_score": None,
                    "expert_score": None,
                    "score_suggested": None,
                    "score_final": None,
                    "maturity_label": "Chưa đủ dữ liệu (INSUFFICIENT_DATA)",
                    "weight_ahp": w_info["weight_ahp"],
                    "weight_entropy": w_info["weight_entropy"],
                    "weight_combined": w_info["weight_combined"],
                    "evidence_quote": "",
                    "page_no": None,
                    "chunk_id": "",
                    "section_title": "",
                    "rationale": insufficient_msg,
                    "reasoning": insufficient_msg,
                    "explanation": insufficient_msg,
                    "detected_entities": {"TECH_SYS": [], "ORG_ROLE": [], "PLAN_KW": [], "METRIC_NUM": [], "TARGET_NUM": []},
                    "retrieval_score": 0.0,
                    "phobert_prob": 0.0,
                    "quote_match_score": 0.0,
                    "reliability_breakdown": rel_breakdown,
                    "field_reliability_score": 0.0,
                    "field_reliability_percent": 0.0,
                    "evidence_modality": "INSUFFICIENT_DATA",
                    "evidence_state": "INSUFFICIENT_DATA",
                    "status_flag": "INSUFFICIENT_DATA",
                    "expert_review_status": "PENDING",
                }
            )

        report_rel = compute_report_reliability(labeled_18_indicators)
        return {
            "report_metadata": {
                "report_id": report_id,
                "ticker": ticker,
                "company_name": company_name,
                "industry_id": industry_id,
                "industry_name": industry_name,
                "fiscal_year": fiscal_year,
                "analysis_status": "INSUFFICIENT_DATA",
                "is_readable": False,
                "document_is_readable": False,
                "readable_pages_count": 0,
                "unreadable_pages_count": len(pages_list),
                "unreadable_page_numbers": unreadable_page_numbers,
                "mode_used": "local_builtin",
                "total_pages": len(pages_list),
                "total_chunks": 0,
                "relevant_chunks_count": 0,
                "noise_chunks_count": 0,
                "noise_reduction_percent": 0.0,
                "corrupted_pages_count": corrupted_pages_count,
                "legacy_repaired_spans": legacy_repaired_spans,
                "avg_text_quality": avg_text_quality,
                "analyzed_at": now_iso,
            },
            "dti_ar_result": dti_ar_result,
            "reliability_summary": report_rel,
            "overall_evaluation": {
                "analysis_status": "INSUFFICIENT_DATA",
                "dti_ar_score": None,
                "dti_ar_score_100": None,
                "dti_ar_score_3": None,
                "maturity_level": dti_ar_result["maturity_level"],
                "pillar_scores": dti_ar_result["pillar_scores"],
                "report_reliability": 0.0,
                "report_reliability_rate_percent": 0.0,
                "reliability_grade": report_rel["reliability_grade"],
                "faithfulness_quote_rate_percent": 0.0,
                "faithfulness_score": 0.0,
                "verified_count": 0,
                "verified_fields_count": 0,
                "fields_requiring_review": report_rel["fields_requiring_review"],
                "ahp_consistency_cr": ahp_summary["max_cr"],
            },
            "labeled_18_indicators": labeled_18_indicators,
            "filtered_chunks_preview": [],
            "pillar_prompts_preview": {},
        }

    # Stage 1: Chunk readable pages
    raw_chunks = chunk_report_pages(pages_list, report_id=report_id)

    # Stage 2: PhoBERT binary filter & NER extraction on every chunk
    phobert = PhoBERTFilter()
    annotated_chunks = phobert.filter_chunks(raw_chunks)
    relevant_chunks = [c for c in annotated_chunks if int(c.get("is_dti_relevant", 0)) == 1]
    noise_chunks_count = len(annotated_chunks) - len(relevant_chunks)
    noise_reduction_pct = (
        round((noise_chunks_count / len(annotated_chunks)) * 100.0, 2)
        if annotated_chunks
        else 0.0
    )

    # Stage 3: Hybrid RAG retrieval for all 18 indicators (CX1..DA3)
    retriever = HybridRAGRetriever(annotated_chunks, industry_id=industry_id)
    retrieved_by_field = retriever.retrieve_all_18(top_k=5)

    # Stage 4: Score all 18 indicators (by pillar for LLM prompt structure + fallback to local_builtin)
    company_info = {
        "report_id": report_id,
        "ticker": ticker,
        "company_name": company_name,
        "industry_id": industry_id,
        "fiscal_year": fiscal_year,
    }

    pillar_prompts: Dict[str, str] = {}
    raw_field_evals: Dict[str, Dict[str, Any]] = {}
    actual_mode_used = "local_builtin"

    for pillar in PILLARS:
        p_code = pillar["pillar_code"]
        p_indicators = [ind for ind in INDICATORS_18 if ind["pillar_code"] == p_code]
        prompt_str = build_pillar_prompt(p_code, p_indicators, retrieved_by_field, company_info)
        pillar_prompts[p_code] = prompt_str

        llm_evals: Optional[List[Dict[str, Any]]] = None
        if mode in ("online", "local_ollama"):
            llm_evals = _call_external_llm_pillar(prompt_str, mode=mode, llm_config=llm_config)
            if llm_evals:
                actual_mode_used = mode

        llm_map: Dict[str, Dict[str, Any]] = {}
        if llm_evals:
            for ev in llm_evals:
                if isinstance(ev, dict) and ev.get("field_code"):
                    llm_map[str(ev["field_code"]).upper()] = ev

        for ind in p_indicators:
            fc = ind["field_code"]
            top_chunks = retrieved_by_field.get(fc, [])
            builtin_res = _score_indicator_local_builtin(ind, top_chunks, industry_id)

            if fc in llm_map:
                ev = llm_map[fc]
                cand_quote = str(ev.get("evidence_quote") or "").strip()
                cand_score = int(ev.get("score_suggested", builtin_res["score_suggested"]))
                cand_score = max(0, min(3, cand_score))
                source_text = builtin_res.get("source_chunk_text", "")
                if cand_score > 0 and compute_quote_match_score(cand_quote, source_text) >= 0.85:
                    mod_info = classify_evidence_modality(cand_quote)
                    capped_score = min(cand_score, int(mod_info["max_score"]))
                    builtin_res["score_suggested"] = capped_score
                    builtin_res["evidence_quote"] = cand_quote
                    builtin_res["detected_entities"] = extract_dti_entities(cand_quote)
                    builtin_res["evidence_modality"] = mod_info["modality"]
                    builtin_res["evidence_state"] = mod_info["evidence_state"]
                    builtin_res["status_flag"] = mod_info["status_flag"]
                    if ev.get("rationale") and capped_score == cand_score:
                        builtin_res["rationale"] = str(ev["rationale"])

            raw_field_evals[fc] = builtin_res

    # Stage 5: Compute AHP-Entropy Combined Weights, DTI_AR Score, and Reliability Breakdown
    current_scores_map: Dict[str, float] = {
        fc: float(raw_field_evals[fc]["score_suggested"]) for fc in FIELD_CODES_18
    }
    score_matrix_for_entropy: List[Dict[str, float]] = []
    if existing_reports_scores:
        score_matrix_for_entropy.extend(existing_reports_scores)
    score_matrix_for_entropy.append(current_scores_map)

    combined_weights = compute_combined_weights_18(score_matrix_for_entropy, alpha=0.5)
    ahp_summary = compute_default_ahp_weights_18()
    dti_ar_result = compute_dti_ar_score(current_scores_map, combined_weights=combined_weights)

    labeled_18_indicators = []
    for ind in INDICATORS_18:
        fc = ind["field_code"]
        ev = raw_field_evals[fc]
        score_sugg = int(ev["score_suggested"])
        w_info = combined_weights[fc]
        ev_state = str(ev.get("evidence_state") or ("NO_EVIDENCE" if score_sugg == 0 else "EVIDENCE_FOUND"))
        ev_flag = str(ev.get("status_flag") or ev_state)
        rationale_str = str(ev.get("rationale") or "")

        # If the PDF had some unreadable image pages requiring OCR, any indicator without evidence
        # must be flagged as NEEDS_REVIEW with a warning about the unreadable pages.
        if ev_state == "NO_EVIDENCE" and unreadable_pages_count > 0:
            ev_flag = "NEEDS_REVIEW"
            pages_str = ", ".join(str(p) for p in unreadable_page_numbers[:8])
            rationale_str = (
                f"{rationale_str} Cảnh báo: Báo cáo có {unreadable_pages_count} trang ảnh scan/lỗi font "
                f"(Trang {pages_str}) chưa trích xuất được văn bản (cần OCR hoặc rà soát thủ công)."
            ).strip()

        rel_breakdown = compute_field_reliability(
            field_code=fc,
            score_suggested=score_sugg,
            quote_text=ev["evidence_quote"],
            source_chunk_text=ev["source_chunk_text"],
            detected_entities=ev["detected_entities"],
            nlp_prob=ev["phobert_prob"],
            retrieval_sim=ev["retrieval_score"],
            pdf_page_quality=ev["pdf_page_quality"],
            evidence_state=ev_state,
            status_flag=ev_flag,
        )

        final_flag = rel_breakdown["status_flag"]
        if ev_state == "NO_EVIDENCE" and unreadable_pages_count > 0:
            final_flag = "NEEDS_REVIEW"
        elif ev_state == "EVIDENCE_FOUND":
            if rel_breakdown["field_reliability_score"] >= 0.70 and not ev.get("font_corrupted"):
                final_flag = "VERIFIED"
            elif final_flag == "VERIFIED" and rel_breakdown["field_reliability_score"] < 0.70:
                final_flag = "NEEDS_REVIEW"

        labeled_18_indicators.append(
            {
                "field_code": fc,
                "pillar_code": ind["pillar_code"],
                "pillar_name": ind["pillar_name"],
                "field_name": ind["field_name"],
                "verification_question": ind.get("verification_question", ""),
                "ai_score": score_sugg,
                "expert_score": None,
                "score_suggested": score_sugg,
                "score_final": score_sugg,
                "maturity_label": MATURITY_LABELS.get(score_sugg, "Mức 0 - Chưa đề cập"),
                "weight_ahp": w_info["weight_ahp"],
                "weight_entropy": w_info["weight_entropy"],
                "weight_combined": w_info["weight_combined"],
                "evidence_quote": ev["evidence_quote"],
                "page_no": ev["page_no"],
                "chunk_id": ev["chunk_id"],
                "section_title": ev["section_title"],
                "rationale": rationale_str,
                "reasoning": rationale_str,
                "explanation": rationale_str,
                "detected_entities": ev["detected_entities"],
                "retrieval_score": ev["retrieval_score"],
                "phobert_prob": ev["phobert_prob"],
                "quote_match_score": rel_breakdown["quote_match_score"],
                "reliability_breakdown": rel_breakdown,
                "field_reliability_score": rel_breakdown["field_reliability_score"],
                "field_reliability_percent": rel_breakdown["field_reliability_percent"],
                "evidence_modality": ev.get("evidence_modality", ev_state),
                "evidence_state": rel_breakdown.get("evidence_state", ev_state),
                "status_flag": final_flag,
                "expert_review_status": "PENDING",
            }
        )

    report_rel = compute_report_reliability(labeled_18_indicators)

    # Prioritize clean DTI-relevant chunks first + sample noise chunks so Tab 3 shows crisp evidence
    clean_relevant = sorted(
        [
            ch
            for ch in annotated_chunks
            if ch.get("is_dti_relevant") == 1 and not ch.get("font_corrupted")
        ],
        key=lambda c: (-float(c.get("text_quality", 1.0)), -float(c.get("phobert_prob", 0.0)), int(c.get("page_no", 1))),
    )
    clean_noise = sorted(
        [
            ch
            for ch in annotated_chunks
            if ch.get("is_dti_relevant") != 1 and not ch.get("font_corrupted")
        ],
        key=lambda c: (-float(c.get("text_quality", 1.0)), int(c.get("page_no", 1))),
    )
    fallback_other = [ch for ch in annotated_chunks if ch.get("font_corrupted")]
    preview_pool = clean_relevant[:60] + clean_noise[:15]
    if not preview_pool:
        preview_pool = fallback_other[:60]

    filtered_chunks_preview: List[Dict[str, Any]] = []
    for ch in preview_pool[:75]:
        filtered_chunks_preview.append(
            {
                "chunk_id": ch["chunk_id"],
                "page_no": ch["page_no"],
                "section_title": ch["section_title"],
                "text": ch["text"],
                "word_count": ch["word_count"],
                "is_dti_relevant": ch["is_dti_relevant"],
                "phobert_prob": ch["phobert_prob"],
                "detected_entities": ch["detected_entities"],
                "text_quality": float(ch.get("text_quality", 1.0)),
                "font_corrupted": bool(ch.get("font_corrupted", False)),
                "context_label": str(ch.get("context_label", "GENERAL_OPERATIONS")),
                "is_macro_or_b2b_noise": bool(ch.get("is_macro_or_b2b_noise", False)),
            }
        )

    analysis_status = "PARTIAL_OCR_REQUIRED" if unreadable_pages_count > 0 else "COMPLETED"

    return {
        "report_metadata": {
            "report_id": report_id,
            "ticker": ticker,
            "company_name": company_name,
            "industry_id": industry_id,
            "industry_name": industry_name,
            "fiscal_year": fiscal_year,
            "analysis_status": analysis_status,
            "is_readable": True,
            "document_is_readable": True,
            "document_readability_reason": doc_readability_reason,
            "readable_pages_count": readable_pages_count,
            "unreadable_pages_count": unreadable_pages_count,
            "unreadable_page_numbers": unreadable_page_numbers,
            "mode_used": actual_mode_used,
            "nlp_engine_info": phobert.get_engine_info(),
            "total_pages": len(pages_list),
            "total_chunks": len(annotated_chunks),
            "relevant_chunks_count": len(relevant_chunks),
            "noise_chunks_count": noise_chunks_count,
            "noise_reduction_percent": noise_reduction_pct,
            "corrupted_pages_count": corrupted_pages_count,
            "legacy_repaired_spans": legacy_repaired_spans,
            "avg_text_quality": avg_text_quality,
            "analyzed_at": now_iso,
        },
        "dti_ar_result": dti_ar_result,
        "reliability_summary": report_rel,
        "overall_evaluation": {
            "analysis_status": analysis_status,
            "dti_ar_score": dti_ar_result["dti_ar_score_100"],
            "dti_ar_score_100": dti_ar_result["dti_ar_score_100"],
            "dti_ar_score_3": dti_ar_result["dti_ar_score_3"],
            "maturity_level": dti_ar_result["maturity_level"],
            "pillar_scores": dti_ar_result["pillar_scores"],
            "report_reliability": report_rel["report_reliability_rate_percent"],
            "report_reliability_rate_percent": report_rel["report_reliability_rate_percent"],
            "reliability_grade": report_rel["reliability_grade"],
            "faithfulness_quote_rate_percent": report_rel["faithfulness_quote_rate_percent"],
            "faithfulness_score": report_rel.get("faithfulness_score"),
            "verified_count": report_rel["verified_fields_count"],
            "verified_fields_count": report_rel["verified_fields_count"],
            "fields_requiring_review": report_rel["fields_requiring_review"],
            "ahp_consistency_cr": ahp_summary["max_cr"],
        },
        "labeled_18_indicators": labeled_18_indicators,
        "filtered_chunks_preview": filtered_chunks_preview,
        "pillar_prompts_preview": pillar_prompts,
    }
