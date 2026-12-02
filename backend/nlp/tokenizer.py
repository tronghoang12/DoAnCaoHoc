"""Vietnamese Compound Word Segmenter (Longest-Match Domain Dictionary + optional PyVi/Underthesea)."""

from __future__ import annotations

import re
from typing import List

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
