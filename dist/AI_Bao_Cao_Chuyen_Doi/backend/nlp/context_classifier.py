"""Subject & Context Classifier separating INTERNAL_DX from Macro/Policy boilerplate, External B2B contracts, and Accounting noise."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from backend.nlp.ner import extract_dti_entities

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


_MACRO_BOILERPLATE_RE = re.compile(
    r"(?:kinh tế vĩ mô|tăng trưởng gdp|tổng sản phẩm quốc nội|lạm phát toàn cầu|"
    r"chính sách tiền tệ của fed|ngân hàng nhà nước điều hành|nghị quyết\s*(?:57|52|749)|"
    r"chỉ đạo của chính phủ|chuyển đổi số quốc gia|bối cảnh chung của nền kinh tế|"
    r"xu hướng thế giới|cuộc cách mạng công nghiệp 4\.0 nói chung|toàn ngành ngân hàng nói chung)",
    flags=re.IGNORECASE,
)

_VENDOR_B2B_CONTRACT_RE = re.compile(
    r"(?:ký hợp đồng\s+(?:cung cấp|triển khai|lắp đặt)|trúng thầu|gói thầu|"
    r"cung cấp giải pháp cho\s+(?:khách hàng|đối tác|sở|bộ|ubnd|viettel|vnpt|evn)|"
    r"triển khai\s+(?:dự án|hệ thống)\s+cho\s+(?:khách hàng|chủ đầu tư|địa phương|đối tác)|"
    r"nghiệm thu\s+(?:và\s+)?bàn giao\s+cho\s+(?:khách hàng|chủ đầu tư)|"
    r"doanh thu\s+(?:từ\s+)?hợp đồng\s+(?:cung cấp|dịch vụ|xây lắp|thiết bị))",
    flags=re.IGNORECASE,
)

_INTERNAL_DX_OWNERSHIP_RE = re.compile(
    r"(?:nội bộ|cho\s+(?:chính\s+)?(?:công ty|ngân hàng|tập đoàn)|của\s+(?:chúng tôi|ngân hàng|công ty|tập đoàn)|"
    r"toàn\s+(?:hệ thống|tập đoàn|ngân hàng|doanh nghiệp)\s+(?:đã|đang)\s+(?:vận hành|sử dụng|triển khai|áp dụng)|"
    r"cán bộ nhân viên|cbnv|nhân sự nội bộ|phục vụ\s+\d+\s+nhân viên|môi trường làm việc số|"
    r"chứng nhận quốc tế|hệ thống quản trị lõi của|khung quản trị dữ liệu của)",
    flags=re.IGNORECASE,
)


def classify_chunk_context(
    text: str,
    entities: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    """
    Classifies whether a chunk represents internal enterprise DX, macro/policy boilerplate,
    external B2B vendor contract revenue (e.g. IT contractor wins), or accounting/audit noise.
    """
    if not text or not text.strip():
        return {
            "context_label": "GENERAL_OPERATIONS",
            "is_macro_or_b2b_noise": False,
            "macro_score": 0,
            "vendor_b2b_score": 0,
            "internal_dx_score": 0,
            "reason": "empty",
        }

    ents = entities if entities is not None else extract_dti_entities(text)
    raw_lower = text.lower()
    macro_hits = len(_MACRO_BOILERPLATE_RE.findall(text))
    vendor_hits = len(_VENDOR_B2B_CONTRACT_RE.findall(text))
    internal_hits = len(_INTERNAL_DX_OWNERSHIP_RE.findall(text))
    acct_hits = sum(
        1 for term in ACCOUNTING_NOISE_TERMS if term.replace("_", " ") in raw_lower
    )
    tech_cnt = len(ents.get("TECH_SYS", []))

    if acct_hits >= 2 and tech_cnt == 0 and internal_hits == 0:
        return {
            "context_label": "ACCOUNTING_AUDIT_NOISE",
            "is_macro_or_b2b_noise": False,
            "macro_score": macro_hits,
            "vendor_b2b_score": vendor_hits,
            "internal_dx_score": internal_hits,
            "reason": f"accounting_hits={acct_hits}",
        }

    if vendor_hits >= 1 and internal_hits == 0:
        return {
            "context_label": "VENDOR_B2B_CONTRACT",
            "is_macro_or_b2b_noise": True,
            "macro_score": macro_hits,
            "vendor_b2b_score": vendor_hits,
            "internal_dx_score": internal_hits,
            "reason": f"vendor_contract_hits={vendor_hits}, no_internal_dx_ownership",
        }

    if macro_hits >= 1 and internal_hits == 0 and tech_cnt <= 1:
        return {
            "context_label": "MACRO_INDUSTRY_BOILERPLATE",
            "is_macro_or_b2b_noise": True,
            "macro_score": macro_hits,
            "vendor_b2b_score": vendor_hits,
            "internal_dx_score": internal_hits,
            "reason": f"macro_hits={macro_hits}, no_internal_dx_ownership",
        }

    if internal_hits >= 1 or tech_cnt >= 1:
        return {
            "context_label": "INTERNAL_DX",
            "is_macro_or_b2b_noise": False,
            "macro_score": macro_hits,
            "vendor_b2b_score": vendor_hits,
            "internal_dx_score": internal_hits,
            "reason": f"internal_dx_signals={internal_hits + tech_cnt}",
        }

    return {
        "context_label": "GENERAL_OPERATIONS",
        "is_macro_or_b2b_noise": False,
        "macro_score": macro_hits,
        "vendor_b2b_score": vendor_hits,
        "internal_dx_score": internal_hits,
        "reason": "neutral_general",
    }
