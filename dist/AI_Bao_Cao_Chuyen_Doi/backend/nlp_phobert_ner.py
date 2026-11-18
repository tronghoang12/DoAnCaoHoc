"""
Layer 2: Vietnamese Word Segmentation, PhoBERT Binary Relevance Filter,
and 4-Category Gazetteer/Regex NER for "AI Báo Cáo Chuyển Đổi".
"""

from __future__ import annotations

import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple


# ==============================================================================
# 1. VIETNAMESE COMPOUND WORD SEGMENTER (Longest-match + optional PyVi/Underthesea)
# ==============================================================================

VIETNAMESE_COMPOUND_DICT: List[str] = sorted(
    [
        "chuyển đổi số",
        "ngân hàng số",
        "điện toán đám mây",
        "trí tuệ nhân tạo",
        "kho dữ liệu",
        "dữ liệu lớn",
        "an toàn thông tin",
        "bảo mật mạng",
        "an ninh mạng",
        "văn phòng điện tử",
        "chữ ký số",
        "hợp đồng điện tử",
        "tự động hóa",
        "trải nghiệm khách hàng",
        "chăm sóc khách hàng",
        "đa kênh hợp nhất",
        "cá nhân hóa",
        "mô hình kinh doanh",
        "chuỗi cung ứng",
        "quản trị rủi ro",
        "quản trị dữ liệu",
        "làm sạch dữ liệu",
        "dữ liệu chủ",
        "trung tâm dữ liệu",
        "hạ tầng mạng",
        "phần mềm quản trị",
        "thương mại điện tử",
        "thanh toán trực tuyến",
        "trợ lý ảo",
        "học tập trực tuyến",
        "kỹ năng số",
        "văn hóa doanh nghiệp",
        "đổi mới sáng tạo",
        "môi trường làm việc số",
        "hội đồng quản trị",
        "ban tổng giám đốc",
        "ban chỉ đạo",
        "ủy ban chuyển đổi số",
        "giám đốc công nghệ",
        "giám đốc chuyển đổi số",
        "công nghệ thông tin",
        "nhà máy thông minh",
        "báo cáo thường niên",
        "báo cáo tài chính",
        "tài sản cố định",
        "khấu hao tài sản",
        "kiểm toán độc lập",
        "đại hội đồng cổ đông",
        "phân phối lợi nhuận",
        "chia cổ tức",
        "bảng cân đối kế toán",
    ],
    key=lambda s: len(s.split()),
    reverse=True,
)


def segment_vietnamese_words(text: str) -> str:
    """
    Compound-word tokenizer connecting Vietnamese compound terms with '_'
    (e.g. 'chuyển_đổi_số', 'điện_toán_đám_mây', 'trí_tuệ_nhân_tạo', 'kho_dữ_liệu').
    Uses pyvi/underthesea if available and applies domain compound dictionary.
    """
    if not text:
        return ""

    segmented = text
    # Optional external tokenizer
    try:
        from pyvi import ViTokenizer  # type: ignore

        segmented = ViTokenizer.tokenize(segmented)
    except Exception:
        try:
            from underthesea import word_tokenize  # type: ignore

            segmented = word_tokenize(segmented, format="text")
        except Exception:
            pass

    # Apply longest-match domain compound dictionary (case-insensitive, preserving case)
    for phrase in VIETNAMESE_COMPOUND_DICT:
        # Match either space-separated or partially underscored variants
        words = phrase.split()
        pattern_str = r"\b" + r"[\s_]+".join(re.escape(w) for w in words) + r"\b"
        pattern = re.compile(pattern_str, flags=re.IGNORECASE)

        def _replacer(match: re.Match) -> str:
            matched_str = match.group(0)
            parts = re.split(r"[\s_]+", matched_str)
            return "_".join(parts)

        segmented = pattern.sub(_replacer, segmented)

    return segmented


# ==============================================================================
# 2. 4-CATEGORY GAZETTEER & REGEX NER (TECH_SYS, ORG_ROLE, PLAN_KW, METRIC_NUM)
# ==============================================================================

TECH_SYS_GAZETTEER: List[str] = [
    "SAP S/4HANA",
    "S/4HANA",
    "SAP SuccessFactors",
    "SAP ERP",
    "SAP",
    "ERP",
    "Oracle",
    "Core Banking Signature",
    "Core Banking Profile",
    "Core Banking",
    "T24",
    "CRM Salesforce",
    "CRM",
    "OmiCX",
    "Omni-channel",
    "Contact Center",
    "Private Cloud",
    "Hybrid Cloud",
    "FPT Cloud",
    "Cloud Native",
    "Cloud",
    "AWS",
    "Azure",
    "Data Center",
    "Uptime Tier III",
    "Tier III",
    "Microservices",
    "SD-WAN",
    "Open Banking",
    "Open API",
    "BaaS",
    "SaaS",
    "RPA",
    "akaBot",
    "Hyperautomation",
    "OCR",
    "IoT",
    "MES",
    "SCADA",
    "Wamas WMS",
    "WMS",
    "SCM",
    "DMS One",
    "DMS",
    "e-Procurement",
    "E-Office",
    "VOffice",
    "B.One",
    "FPT.eContract",
    "FPT.eSign",
    "chữ ký số",
    "hợp đồng điện tử",
    "FPT.AI",
    "CodeVista",
    "GenAI",
    "Machine Learning",
    "AI Factory",
    "AI",
    "Trợ lý ảo",
    "Voicebot",
    "Chatbot",
    "VCB Digibot",
    "eKYC",
    "Big Data",
    "PowerBI",
    "BI",
    "Enterprise Data Warehouse",
    "Data Warehouse",
    "Data Lakehouse",
    "Data Lake",
    "Data Governance",
    "Master Data Management",
    "ISO/IEC 27001:2022",
    "ISO/IEC 27001",
    "ISO 27001",
    "PCI DSS",
    "Basel III",
    "SOC",
    "E-learning",
    "Digital Workplace",
    "myFPT",
    "Mobile App",
    "VCB Digibank",
    "Digibank",
    "BIDV SmartBanking",
    "SmartBanking",
    "BIDV iBank",
    "Hi FPT",
    "AIO",
    "robot LGV",
    "Cold Chain",
]

ORG_ROLE_GAZETTEER: List[str] = [
    "Ủy ban Chuyển đổi số",
    "Ban chỉ đạo Chuyển đổi số",
    "Ban Chuyển đổi số",
    "Khối Chuyển đổi số",
    "Trung tâm Ngân hàng số",
    "Trung tâm Dữ liệu và Phân tích",
    "Trung tâm Dữ liệu",
    "Trung tâm Điều hành Thông minh IOC",
    "Trung tâm Điều hành IOC",
    "Trung tâm Giám sát An ninh mạng SOC",
    "Trung tâm Điều hành An ninh mạng SOC",
    "Trung tâm An ninh mạng SOC",
    "Khối Công nghệ thông tin",
    "Ban Công nghệ thông tin",
    "Trung tâm Công nghệ thông tin",
    "Khối Công nghệ",
    "Khối Quản trị rủi ro",
    "Giám đốc Chuyển đổi số CDO",
    "Giám đốc Chuyển đổi số",
    "Giám đốc Công nghệ thông tin CIO",
    "Giám đốc Công nghệ CIO",
    "Giám đốc Công nghệ CTO",
    "Giám đốc Công nghệ",
    "CDO",
    "CIO",
    "CTO",
    "Hội đồng quản trị",
    "Ban Tổng Giám đốc",
    "kỹ sư công nghệ",
    "chuyên gia dữ liệu",
    "chuyên gia AI",
    "kiến trúc sư hệ thống",
]

PLAN_KW_GAZETTEER: List[str] = [
    "nghiên cứu triển khai",
    "nghiên cứu phát triển",
    "mục tiêu đến năm",
    "kế hoạch đến năm",
    "định hướng đến năm",
    "chiến lược đến",
    "sẽ triển khai",
    "dự kiến triển khai",
    "dự kiến xây dựng",
    "dự kiến thiết lập",
    "trong tương lai",
    "vào năm tới",
    "trong năm tới",
    "giai đoạn tới",
    "phấn đấu",
    "kỳ vọng",
    "hướng tới",
    "sắp tới",
    "dự kiến",
    "kế hoạch",
    "định hướng",
    "lộ trình",
    "tầm nhìn",
    "mục tiêu",
]

METRIC_REGEX_PATTERNS: List[re.Pattern] = [
    # Percentage metrics with optional preceding action verb (e.g. "tăng 38%", "92%", "99,99%")
    re.compile(
        r"(?:(?:đạt|tăng|giảm|chiếm|hơn|trên|tự động hóa|hoàn thành|rút ngắn)\s+)?"
        r"\d+(?:[.,]\d+)?\s*%",
        flags=re.IGNORECASE,
    ),
    # Large scaled numbers with Vietnamese units (tỷ, triệu, nghìn, ngàn) + optional noun
    re.compile(
        r"(?:(?:hơn|trên|đạt|tiết kiệm|tổng cộng)\s+)?"
        r"\d+(?:[.,]\d+)*\s*(?:tỷ|triệu|nghìn|ngàn)"
        r"(?:\s+(?:đồng|USD|khách hàng|người dùng|giao dịch|nhân sự|nhân viên|kỹ sư|giờ|khóa|nhà máy|chi nhánh|đơn hàng|bản ghi|chứng từ|cuộc gọi|lượt|tấn|lít))?",
        flags=re.IGNORECASE,
    ),
    # Concrete counts with domain nouns (e.g. "hơn 850 kỹ sư", "1.200 đối tác", "phục vụ 100 nhân viên")
    re.compile(
        r"(?:(?:hơn|trên|đạt|kết nối|quản lý|vận hành|phục vụ|tổng số|tiết kiệm|rút ngắn)\s+)?"
        r"\d+(?:[.,]\d+)*\s+"
        r"(?:khách hàng|người dùng|giao dịch|kỹ sư|chuyên gia|nhân sự|nhân viên|cán bộ|nhà máy|trang trại|chi nhánh|cửa hàng|đối tác|nhà cung cấp|nhà phân phối|điểm bán|robot|báo cáo BI|bảng điều khiển BI|trạm phát sóng|quốc gia|chứng chỉ|sáng kiến|hành trình|quy trình|dịch vụ|Trung tâm Dữ liệu|tấn thép|ngày)",
        flags=re.IGNORECASE,
    ),
]

_TARGET_PREFIX_RE = re.compile(
    r"\b(?:mục tiêu|dự kiến|kế hoạch|phấn đấu|kỳ vọng|hướng tới|ước tính|định hướng|"
    r"chiến lược đến|lộ trình|sẽ triển khai|sẽ đạt|sẽ tăng|sẽ giảm|vào năm tới|trong năm tới|giai đoạn tới|"
    r"(?:năm|đến|đến năm|trong năm|giai đoạn)\s+20(?:2[6-9]|3[0-5]))\b",
    flags=re.IGNORECASE,
)

_ACHIEVED_PREFIX_RE = re.compile(
    r"\b(?:đã hoàn thành|đã đạt|đã giải ngân|đã thực hiện|đã triển khai|đã vận hành|"
    r"đang vận hành|đưa vào vận hành|vận hành chính thức|vận hành đồng bộ|kết thúc năm|"
    r"tính đến cuối năm|đến cuối năm|đến hết năm)\b",
    flags=re.IGNORECASE,
)


def _match_gazetteer_terms(text: str, gazetteer: List[str]) -> List[str]:
    """Finds gazetteer phrases in text with word boundaries, avoiding sub-span duplicates."""
    found: List[Tuple[int, int, str]] = []
    # Sort longest phrases first so "SAP S/4HANA" matches before "SAP"
    sorted_terms = sorted(gazetteer, key=len, reverse=True)

    for term in sorted_terms:
        # Use lookaround boundaries suitable for Vietnamese & alphanumeric tokens
        escaped = re.escape(term)
        pattern = re.compile(rf"(?<![\wÀ-ỹ]){escaped}(?![\wÀ-ỹ])", flags=re.IGNORECASE)
        for m in pattern.finditer(text):
            start, end = m.span()
            # Check if already covered by a longer match
            if any(s <= start and end <= e for s, e, _ in found):
                continue
            found.append((start, end, m.group(0).strip()))

    # Sort by appearance order and deduplicate case-insensitively
    found.sort(key=lambda item: item[0])
    results: List[str] = []
    seen_lower = set()
    for _, _, val in found:
        key = val.lower()
        if key not in seen_lower:
            seen_lower.add(key)
            results.append(val)
    return results


def _is_target_metric_span(text: str, start: int, end: int) -> bool:
    """
    Determines whether a numeric span at [start:end] is a future target/plan number
    (TARGET_NUM) rather than an achieved operational metric (METRIC_NUM).
    """
    # Find start of the current sentence/clause (splitting on . ! ? ; \n or "; đồng thời")
    sent_start = 0
    for sep_match in re.finditer(r"[.!?\n;]|\bđồng thời\b|\btuy nhiên\b|\bnhưng\b", text[:start], flags=re.IGNORECASE):
        sent_start = sep_match.end()

    preceding_clause = text[sent_start:start].strip()
    immediate_prefix = text[max(sent_start, start - 65) : start].strip()

    # Check if immediately preceded by an achieved completion verb (e.g. "đã hoàn thành 95% mục tiêu")
    if re.search(
        r"\b(?:đã hoàn thành|đã đạt|đã giải ngân|đã tự động hóa|đã tiết kiệm|đã xử lý|đã phục vụ)\s*$",
        immediate_prefix,
        flags=re.IGNORECASE,
    ):
        return False

    # Check if immediate prefix (within 65 chars before number) has target/plan keywords
    if _TARGET_PREFIX_RE.search(immediate_prefix):
        return True

    # Also check if the containing sentence/clause has future plan markers and NO achieved deployment verbs
    if _TARGET_PREFIX_RE.search(preceding_clause) and not _ACHIEVED_PREFIX_RE.search(preceding_clause):
        return True

    return False


def extract_dti_entities(text: str) -> Dict[str, List[str]]:
    """
    Extracts the entity categories required for Rubric 0-3 verification:
      - TECH_SYS: technology systems, platforms, standards, certs
      - ORG_ROLE: organizational units & leadership roles
      - PLAN_KW: planning / future intention expressions
      - METRIC_NUM: achieved quantitative evidence spans extracted via regex
      - TARGET_NUM: future target/plan numbers (when preceded by "mục tiêu", "dự kiến", "kế hoạch", "phấn đấu", etc.)
    Returns {"TECH_SYS": [...], "ORG_ROLE": [...], "PLAN_KW": [...], "METRIC_NUM": [...], "TARGET_NUM": [...]}.
    """
    if not text or not text.strip():
        return {"TECH_SYS": [], "ORG_ROLE": [], "PLAN_KW": [], "METRIC_NUM": [], "TARGET_NUM": []}

    tech_sys = _match_gazetteer_terms(text, TECH_SYS_GAZETTEER)
    org_role = _match_gazetteer_terms(text, ORG_ROLE_GAZETTEER)
    plan_kw = _match_gazetteer_terms(text, PLAN_KW_GAZETTEER)

    # Extract quantitative spans, avoiding standalone year numbers like "năm 2024" or "2021-2025"
    metric_spans: List[Tuple[int, int, str]] = []
    for pat in METRIC_REGEX_PATTERNS:
        for m in pat.finditer(text):
            start, end = m.span()
            val = m.group(0).strip()
            # Exclude standalone 4-digit years if accidentally matched
            if re.fullmatch(r"20[123]\d", val):
                continue
            if any(s <= start and end <= e for s, e, _ in metric_spans):
                continue
            # Remove shorter spans subsumed by this match
            metric_spans = [
                (s, e, v) for s, e, v in metric_spans if not (start <= s and e <= end)
            ]
            metric_spans.append((start, end, val))

    metric_spans.sort(key=lambda item: item[0])
    achieved_metrics: List[str] = []
    target_metrics: List[str] = []
    seen_achieved = set()
    seen_target = set()

    for start, end, val in metric_spans:
        k = val.lower()
        if _is_target_metric_span(text, start, end):
            if k not in seen_target:
                seen_target.add(k)
                target_metrics.append(val)
        else:
            if k not in seen_achieved:
                seen_achieved.add(k)
                achieved_metrics.append(val)

    return {
        "TECH_SYS": tech_sys,
        "ORG_ROLE": org_role,
        "PLAN_KW": plan_kw,
        "METRIC_NUM": achieved_metrics,
        "TARGET_NUM": target_metrics,
    }


# ==============================================================================
# 3. BINARY RELEVANCE FILTER + TRUTHFUL ENGINE INFO + BENCHMARK EVALUATOR
# ==============================================================================

_hf_pipeline: Any = None

RULE_BASED_MODEL_NAME = "Rule-based Keyword + BM25 + Gazetteer NER (Chưa nạp checkpoint PhoBERT)"
NEURAL_PHOBERT_MODEL_NAME = "vinai/phobert-base-v2"


def get_nlp_engine_info(filter_instance: Optional["PhoBERTFilter"] = None) -> Dict[str, Any]:
    """
    Returns truthful metadata about the active NLP relevance filter engine.
    Never claims `vinai/phobert-base-v2` neural checkpoint is loaded when `_hf_pipeline is None`.
    """
    active_pipe = filter_instance._hf_pipeline if filter_instance is not None else _hf_pipeline
    if active_pipe is not None:
        return {
            "model_name": NEURAL_PHOBERT_MODEL_NAME,
            "engine_mode": "neural_transformers",
            "is_neural_phobert_loaded": True,
            "description": "Mô hình ngôn ngữ PhoBERT đã nạp checkpoint",
        }
    return {
        "model_name": RULE_BASED_MODEL_NAME,
        "engine_mode": "rule_based_keyword_bm25",
        "is_neural_phobert_loaded": False,
        "description": "Bộ luật từ khóa chuyên ngành, truy hồi BM25 và từ điển thực thể (Gazetteer/Regex)",
    }


DTI_POSITIVE_TERMS: List[str] = [
    "chuyển_đổi_số",
    "ngân_hàng_số",
    "điện_toán_đám_mây",
    "trí_tuệ_nhân_tạo",
    "kho_dữ_liệu",
    "dữ_liệu_lớn",
    "an_toàn_thông_tin",
    "bảo_mật_mạng",
    "an_ninh_mạng",
    "văn_phòng_điện_tử",
    "chữ_ký_số",
    "hợp_đồng_điện_tử",
    "tự_động_hóa",
    "trải_nghiệm_khách_hàng",
    "chăm_sóc_khách_hàng",
    "đa_kênh",
    "cá_nhân_hóa",
    "mô_hình_kinh_doanh",
    "chuỗi_cung_ứng",
    "quản_trị_rủi_ro",
    "quản_trị_dữ_liệu",
    "làm_sạch_dữ_liệu",
    "dữ_liệu_chủ",
    "trung_tâm_dữ_liệu",
    "phần_mềm_quản_trị",
    "thương_mại_điện_tử",
    "trợ_lý_ảo",
    "học_tập_trực_tuyến",
    "kỹ_năng_số",
    "đổi_mới_sáng_tạo",
    "môi_trường_làm_việc_số",
    "ủy_ban_chuyển_đổi_số",
    "giám_đốc_công_nghệ",
    "giám_đốc_chuyển_đổi_số",
    "nhà_máy_thông_minh",
    "số_hóa",
    "nền_tảng_số",
    "kênh_số",
    "trực_tuyến",
    "ứng_dụng_di_động",
    "ngân_sách_đầu_tư",
    "hạ_tầng",
    "mạng_lõi",
]

ACCOUNTING_NOISE_TERMS: List[str] = [
    "tài_sản_cố_định",
    "khấu_hao",
    "hao_mòn_lũy_kế",
    "nguyên_giá",
    "phương_pháp_đường_thẳng",
    "báo_cáo_tài_chính_hợp_nhất",
    "chuẩn_mực_kế_toán",
    "kiểm_toán_độc_lập",
    "kiểm_toán_viên",
    "phân_phối_lợi_nhuận",
    "chia_cổ_tức",
    "cổ_tức_bằng_tiền",
    "cổ_phiếu_quỹ",
    "cổ_đông_lớn",
    "vốn_điều_lệ",
    "thù_lao_hội_đồng_quản_trị",
    "ban_kiểm_soát",
    "bảng_cân_đối_kế_toán",
    "lưu_chuyển_tiền_tệ",
    "dự_phòng_phải_thu_khó_đòi",
    "hàng_tồn_kho",
    "chi_phí_xây_dựng_cơ_bản_dở_dang",
    "thu_nhập_lãi_và_chi_phí_lãi",
    "vàng_bạc_đá_quý",
    "chứng_khoán_nợ",
    "chiết_khấu_thương_mại",
    "giảm_trừ_doanh_thu",
    "vay_và_nợ_thuê_tài_chính",
]


BENCHMARK_CORPUS: List[Dict[str, Any]] = [
    # Positive DTI samples (label = 1): Achieved, Partial, and Future Plan DTI paragraphs
    {"text": "Ngân hàng đã triển khai nền tảng ngân hàng số VCB Digibank đạt hơn 14 triệu khách hàng và 92% giao dịch thực hiện trên kênh số.", "label": 1},
    {"text": "Hệ thống gợi ý sản phẩm dựa trên AI và Big Data giúp cá nhân hóa dịch vụ tài chính số cho hơn 6 triệu người dùng.", "label": 1},
    {"text": "Vận hành hệ thống chăm sóc khách hàng đa kênh Omni-channel tích hợp CRM và Trợ lý ảo Chatbot xử lý tự động 84% yêu cầu.", "label": 1},
    {"text": "Hội đồng quản trị đã phê duyệt chiến lược chuyển đổi số toàn diện đến năm 2025 và hoàn thành 95% lộ trình số hóa.", "label": 1},
    {"text": "Giải ngân ngân sách đầu tư chuyển đổi số và hạ tầng công nghệ đạt hơn 2.450 tỷ đồng trong năm tài chính.", "label": 1},
    {"text": "Đổi mới mô hình kinh doanh ngân hàng mở Open Banking thông qua cổng Open API kết nối hơn 1.200 đối tác.", "label": 1},
    {"text": "Vận hành hạ tầng điện toán đám mây Private Cloud và 2 Trung tâm Dữ liệu Data Center chuẩn Tier III đạt 99,99% uptime.", "label": 1},
    {"text": "Triển khai đồng bộ hệ thống phần mềm quản trị lõi SAP S/4HANA, Core Banking và CRM trên toàn bộ chi nhánh.", "label": 1},
    {"text": "Áp dụng tiêu chuẩn an toàn thông tin ISO/IEC 27001, PCI DSS và Trung tâm Giám sát An ninh mạng SOC 24/7.", "label": 1},
    {"text": "Số hóa quy trình nội bộ trên văn phòng điện tử E-Office và chữ ký số với 94% văn bản xử lý không giấy tờ.", "label": 1},
    {"text": "Tự động hóa quy trình nghiệp vụ bằng 180 robot phần mềm RPA kết hợp OCR giúp tiết kiệm 320 nghìn giờ làm việc.", "label": 1},
    {"text": "Triển khai hệ thống quản trị chuỗi cung ứng số SCM, quản lý kho thông minh WMS và giám sát rủi ro theo thời gian thực.", "label": 1},
    {"text": "Thành lập Ủy ban Chuyển đổi số và Khối Chuyển đổi số chuyên trách dưới sự điều hành của Giám đốc Chuyển đổi số CDO.", "label": 1},
    {"text": "Đào tạo kỹ năng số qua nền tảng E-learning với 98% nhân sự hoàn thành hơn 650 nghìn giờ học trực tuyến.", "label": 1},
    {"text": "Đưa vào vận hành môi trường làm việc số Digital Workplace hỗ trợ cộng tác nhóm Agile từ xa cho toàn bộ nhân viên.", "label": 1},
    {"text": "Xây dựng kho dữ liệu tập trung Enterprise Data Warehouse và Data Lake đồng bộ 99% dữ liệu giao dịch.", "label": 1},
    {"text": "Chuẩn hóa quy trình quản trị dữ liệu Data Governance và làm sạch dữ liệu chủ Master Data Management đạt 97%.", "label": 1},
    {"text": "Ứng dụng phân tích dữ liệu lớn Big Data, báo cáo thông minh PowerBI và mô hình AI chấm điểm tín dụng tự động.", "label": 1},
    {"text": "Tại nhà máy thông minh, dây chuyền sản xuất được tự động hóa bằng hệ thống MES, SCADA, cảm biến IoT và robot LGV.", "label": 1},
    {"text": "Trong giai đoạn tới, công ty dự kiến triển khai khung quản trị dữ liệu Data Governance và lộ trình làm sạch dữ liệu.", "label": 1},
    {"text": "Kế hoạch chuyển đổi số: Doanh nghiệp dự kiến triển khai CRM vào năm tới, mục tiêu tăng 30% giao dịch số.", "label": 1},
    {"text": "Doanh nghiệp đã triển khai hệ thống ERP phục vụ 100 nhân viên.", "label": 1},
    # Negative Accounting / Audit / Governance / General Operations Noise samples (label = 0)
    {"text": "Tài sản cố định hữu hình được trình bày theo nguyên giá trừ đi giá trị hao mòn lũy kế và trích khấu hao theo phương pháp đường thẳng.", "label": 0},
    {"text": "Theo ý kiến của công ty kiểm toán độc lập, báo cáo tài chính hợp nhất đã phản ánh trung thực và hợp lý tình hình tài chính.", "label": 0},
    {"text": "Đại hội đồng cổ đông thông qua phương án phân phối lợi nhuận sau thuế, trích lập quỹ khen thưởng phúc lợi và chia cổ tức bằng tiền mặt.", "label": 0},
    {"text": "Danh sách cổ đông lớn nắm giữ trên năm phần trăm vốn điều lệ và báo cáo giao dịch cổ phiếu quỹ của người nội bộ.", "label": 0},
    {"text": "Khoản mục tiền mặt, vàng bạc đá quý tại quỹ và tiền gửi thanh toán tại Ngân hàng Nhà nước được kiểm kê định kỳ cuối năm.", "label": 0},
    {"text": "Thu nhập lãi và chi phí lãi được ghi nhận trong báo cáo kết quả hoạt động kinh doanh hợp nhất theo cơ sở dồn tích.", "label": 0},
    {"text": "Dự phòng nợ phải thu khó đòi được trích lập căn cứ vào tuổi nợ quá hạn của các khoản nợ phải thu thương mại.", "label": 0},
    {"text": "Hàng tồn kho được ghi nhận theo giá thấp hơn giữa giá gốc và giá trị thuần có thể thực hiện được tại thời điểm cuối kỳ kế toán.", "label": 0},
    {"text": "Chi phí xây dựng cơ bản dở dang phản ánh chi phí xây dựng nhà xưởng chưa hoàn thành nghiệm thu đưa vào sử dụng.", "label": 0},
    {"text": "Các khoản vay và nợ thuê tài chính ngắn hạn được đảm bảo bằng tài sản cố định và áp dụng lãi suất thả nổi theo khế ước nhận nợ.", "label": 0},
    {"text": "Thù lao của Hội đồng quản trị và kinh phí hoạt động của Ban Kiểm soát được chi trả theo nghị quyết Đại hội đồng cổ đông.", "label": 0},
    {"text": "Doanh thu hợp đồng xây dựng được ghi nhận khi khối lượng công việc hoàn thành được khách hàng nghiệm thu và xác nhận thanh toán.", "label": 0},
    {"text": "Chi phí bán hàng bao gồm chi phí vận chuyển bốc xếp hàng xuất khẩu và các khoản chiết khấu thương mại giảm trừ doanh thu.", "label": 0},
    {"text": "Ban Kiểm soát đã thực hiện thẩm định báo cáo tài chính năm và kiểm tra việc chấp hành chế độ kế toán thống kê.", "label": 0},
    {"text": "Các khoản đầu tư nắm giữ đến ngày đáo hạn bao gồm hợp đồng tiền gửi có kỳ hạn gốc từ trên ba tháng đến một năm.", "label": 0},
    {"text": "Giao dịch mua bán nguyên vật liệu giữa công ty mẹ và các công ty con đã được loại trừ hoàn toàn khi lập báo cáo hợp nhất.", "label": 0},
    # Tricky negative samples with numbers/dates/plans that are NOT digital transformation
    {"text": "Hội đồng quản trị đặt mục tiêu mở thêm 15 phòng giao dịch truyền thống và tuyển dụng 200 nhân viên kinh doanh trong năm tới.", "label": 0},
    {"text": "Kế hoạch chi trả cổ tức năm 2024 bằng tiền mặt với tỷ lệ 18% mệnh giá cổ phần phổ thông, dự kiến thực hiện trong quý 3.", "label": 0},
]


class PhoBERTFilter:
    """
    Binary Relevance Classifier for annual report chunks:
      - Uses fine-tuned `vinai/phobert-base-v2` neural checkpoint when loaded via `checkpoint_path`
      - Uses Rule-based Keyword + BM25 + Gazetteer NER classifier when `_hf_pipeline is None`
      - Truthfully reports active engine mode via `get_nlp_engine_info()`.
    """

    def __init__(self, checkpoint_path: Optional[str] = None, threshold: float = 0.50):
        global _hf_pipeline
        self.threshold = threshold
        self.checkpoint_path = checkpoint_path or os.environ.get("PHOBERT_CHECKPOINT_PATH", "")
        self._hf_pipeline = None

        if self.checkpoint_path and os.path.isdir(self.checkpoint_path):
            try:
                from transformers import pipeline  # type: ignore

                self._hf_pipeline = pipeline(
                    "text-classification",
                    model=self.checkpoint_path,
                    tokenizer=self.checkpoint_path,
                )
            except Exception:
                self._hf_pipeline = None

        _hf_pipeline = self._hf_pipeline

    @property
    def model_name(self) -> str:
        return get_nlp_engine_info(self)["model_name"]

    @property
    def engine_mode(self) -> str:
        return get_nlp_engine_info(self)["engine_mode"]

    @property
    def is_neural_phobert_loaded(self) -> bool:
        return bool(get_nlp_engine_info(self)["is_neural_phobert_loaded"])

    def get_engine_info(self) -> Dict[str, Any]:
        return get_nlp_engine_info(self)

    def predict_chunk(self, text: str) -> Dict[str, Any]:
        """
        Computes DTI relevance probability and binary label for a text chunk.
        Returns {"is_dti_relevant": int, "relevance_prob": float, "segmented_text": str,
                 "model_name": str, "engine_mode": str, "is_neural_phobert_loaded": bool}.
        """
        info = get_nlp_engine_info(self)
        if not text or not text.strip():
            return {
                "is_dti_relevant": 0,
                "relevance_prob": 0.02,
                "segmented_text": "",
                "model_name": info["model_name"],
                "engine_mode": info["engine_mode"],
                "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
            }

        segmented = segment_vietnamese_words(text)
        seg_lower = segmented.lower()
        raw_lower = text.lower()

        if self._hf_pipeline is not None:
            try:
                out = self._hf_pipeline(segmented[:512])[0]
                label_str = str(out.get("label", "")).upper()
                score_val = float(out.get("score", 0.5))
                prob = score_val if ("1" in label_str or "POS" in label_str or "DTI" in label_str) else (1.0 - score_val)
                prob = round(max(0.01, min(0.99, prob)), 4)
                return {
                    "is_dti_relevant": 1 if prob >= self.threshold else 0,
                    "relevance_prob": prob,
                    "segmented_text": segmented,
                    "model_name": info["model_name"],
                    "engine_mode": info["engine_mode"],
                    "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
                }
            except Exception:
                pass

        # Rule-based DTI domain-feature + Gazetteer NER + negative accounting-feature scoring
        entities = extract_dti_entities(text)
        tech_count = len(entities["TECH_SYS"])
        org_count = len(entities["ORG_ROLE"])
        plan_count = len(entities["PLAN_KW"])
        metric_count = len(entities["METRIC_NUM"]) + len(entities.get("TARGET_NUM", []))

        pos_hits = sum(
            1 for term in DTI_POSITIVE_TERMS
            if term in seg_lower or term.replace("_", " ") in raw_lower
        )
        neg_hits = sum(
            1 for term in ACCOUNTING_NOISE_TERMS
            if term in seg_lower or term.replace("_", " ") in raw_lower
        )

        # Generic governance roles ("Hội đồng quản trị", "Ban Tổng Giám đốc") without tech or DTI terms
        # should not trigger DTI relevance on traditional non-tech business paragraphs
        non_generic_orgs = [
            o for o in entities["ORG_ROLE"]
            if o.lower() not in {"hội đồng quản trị", "ban tổng giám đốc"}
        ]
        effective_org_count = len(non_generic_orgs) if (tech_count == 0 and pos_hits == 0) else org_count

        # Indicator code markers in section headings (e.g. (CX1)..(DA3)) give strong signal
        has_indicator_tag = 1 if re.search(r"\b(?:CX|ST|IN|OP|CU|DA)[123]\b", text) else 0

        logit = -1.15
        logit += 1.05 * min(pos_hits, 5)
        logit += 1.35 * min(tech_count, 4)
        logit += 0.75 * min(effective_org_count, 2)
        if tech_count > 0 or pos_hits > 0 or effective_org_count > 0:
            logit += 0.65 * min(plan_count, 2)
            logit += 0.55 * min(metric_count, 2)
        if has_indicator_tag:
            logit += 1.20

        # Strong penalty for accounting / audit / dividend / shareholder notes
        logit -= 1.55 * neg_hits
        if neg_hits >= 2 and tech_count == 0:
            logit -= 2.50

        prob = 1.0 / (1.0 + math.exp(-max(-8.0, min(8.0, logit))))
        prob = round(max(0.01, min(0.99, prob)), 4)
        is_rel = 1 if prob >= self.threshold else 0

        return {
            "is_dti_relevant": is_rel,
            "relevance_prob": prob,
            "segmented_text": segmented,
            "model_name": info["model_name"],
            "engine_mode": info["engine_mode"],
            "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
        }

    def predict_proba(self, text: str) -> float:
        """Returns float relevance probability in [0.0, 1.0]."""
        return float(self.predict_chunk(text)["relevance_prob"])

    def classify(self, text: str) -> Tuple[int, float]:
        """Returns (is_dti_relevant, relevance_prob)."""
        res = self.predict_chunk(text)
        return int(res["is_dti_relevant"]), float(res["relevance_prob"])

    def filter_chunks(self, chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Annotates every chunk in `chunks` with `phobert_prob`, `is_dti_relevant`,
        `segmented_text`, and `detected_entities`. Returns the annotated list.
        """
        annotated: List[Dict[str, Any]] = []
        for ch in chunks:
            text = ch.get("text", "")
            pred = self.predict_chunk(text)
            ents = extract_dti_entities(text)
            enriched = dict(ch)
            enriched["is_dti_relevant"] = pred["is_dti_relevant"]
            enriched["phobert_prob"] = pred["relevance_prob"]
            enriched["relevance_prob"] = pred["relevance_prob"]
            enriched["segmented_text"] = pred["segmented_text"]
            enriched["detected_entities"] = ents
            enriched["nlp_model_name"] = pred["model_name"]
            enriched["nlp_engine_mode"] = pred["engine_mode"]
            annotated.append(enriched)
        return annotated

    def evaluate_on_benchmark(self, corpus: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """
        Evaluates the filter dynamically on the benchmark dataset without any hardcoded
        fallback numbers. If an explicitly empty corpus `[]` is passed, returns None metrics.
        """
        info = get_nlp_engine_info(self)
        eval_samples = BENCHMARK_CORPUS if corpus is None else corpus
        if not eval_samples:
            return {
                "precision": None,
                "recall": None,
                "f1": None,
                "f1_score": None,
                "accuracy": None,
                "tp": 0,
                "fp": 0,
                "tn": 0,
                "fn": 0,
                "total_samples": 0,
                "status": "INSUFFICIENT_DATA",
                "model_name": info["model_name"],
                "engine_mode": info["engine_mode"],
                "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
            }

        tp = fp = tn = fn = 0
        for sample in eval_samples:
            pred = self.predict_chunk(str(sample.get("text", "")))
            y_pred = int(pred["is_dti_relevant"])
            y_true = int(sample.get("label", 0))
            if y_true == 1 and y_pred == 1:
                tp += 1
            elif y_true == 0 and y_pred == 1:
                fp += 1
            elif y_true == 0 and y_pred == 0:
                tn += 1
            else:
                fn += 1

        precision = (tp / (tp + fp)) if (tp + fp) > 0 else 0.0
        recall = (tp / (tp + fn)) if (tp + fn) > 0 else 0.0
        f1 = (
            (2.0 * precision * recall / (precision + recall))
            if (precision + recall) > 0
            else 0.0
        )
        total = len(eval_samples)
        accuracy = (tp + tn) / total if total > 0 else 0.0

        return {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "f1_score": round(f1, 4),
            "accuracy": round(accuracy, 4),
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "total_samples": total,
            "status": "OK",
            "model_name": info["model_name"],
            "engine_mode": info["engine_mode"],
            "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
        }


def evaluate_phobert_filter_benchmark(
    corpus: Optional[List[Dict[str, Any]]] = None,
    checkpoint_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Module-level helper that evaluates PhoBERTFilter on the benchmark corpus dynamically."""
    pf = PhoBERTFilter(checkpoint_path=checkpoint_path)
    return pf.evaluate_on_benchmark(corpus=corpus)
