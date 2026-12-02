"""4-Category DTI Gazetteer & Regex Named Entity Recognition (TECH_SYS, ORG_ROLE, PLAN_KW, METRIC_NUM/TARGET_NUM)."""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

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
    "Tableau",
    "BI",
    "Enterprise Data Warehouse",
    "Data Warehouse",
    "Data Lakehouse",
    "Data Lake",
    "Data Governance",
    "Master Data Management",
    "MISA AMIS",
    "Fast Accounting",
    "Bravo ERP",
    "Odoo",
    "Microsoft Dynamics",
    "VNPT-CA",
    "Viettel-CA",
    "ISO/IEC 27001:2022",
    "ISO/IEC 27001",
    "ISO 27001",
    "PCI DSS",
    "Zero Trust",
    "Basel III",
    "Basel II",
    "SOC",
    "E-learning",
    "LMS",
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
    "QR Code",
    "Customer 360",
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
    "Phòng Công nghệ thông tin",
    "Phòng CNTT",
    "Trung tâm Công nghệ thông tin",
    "Khối Công nghệ",
    "Ban Công nghệ",
    "Khối Quản trị rủi ro",
    "Giám đốc Chuyển đổi số CDO",
    "Giám đốc Chuyển đổi số",
    "Giám đốc Công nghệ thông tin CIO",
    "Giám đốc Công nghệ CIO",
    "Giám đốc Công nghệ CTO",
    "Giám đốc Công nghệ",
    "Chief Digital Officer",
    "Chief Information Officer",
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
    "roadmap",
    "planned",
    "will implement",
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
