"""Layer 1 Package: Document Processing, Font Repair, OCR, Multi-format Extraction & Sample Reports."""

from backend.document.font_repair import (
    _clean_page_text,
    _compute_vietnamese_text_quality,
    _detect_section_title,
    _fix_utf8_mojibake,
    _font_encoding_hint,
    _is_likely_tcvn3,
    _is_likely_vni,
    _repair_spaced_vietnamese_letters,
    _repair_vietnamese_text,
    _tcvn3_to_unicode,
    _vni_to_unicode,
    normalize_vietnamese_unicode,
)
from backend.document.ocr_engine import _try_ocr_pdf_page
from backend.document.extractors import (
    _decode_plain_text_bytes,
    _evaluate_text_layer_page,
    _extract_pymupdf_page_text,
    _extract_text_from_synthetic_pdf_bytes,
    _finalize_pages_readability_metadata,
    _is_signature_boilerplate_only,
    _split_plain_text_into_pages,
    chunk_report_pages,
    extract_pages_from_document,
    extract_pages_from_pdf,
)
from backend.document.sample_reports import (
    SAMPLE_REPORTS,
    get_sample_report_by_id,
    get_sample_reports_list,
)
from backend.document.pdf_generator import (
    generate_pdf_bytes_from_report_data,
    generate_sample_pdf_bytes,
)
from backend.document.validation_exporter import generate_validation_report_pdf_bytes

__all__ = [
    "normalize_vietnamese_unicode",
    "_tcvn3_to_unicode",
    "_vni_to_unicode",
    "_fix_utf8_mojibake",
    "_font_encoding_hint",
    "_compute_vietnamese_text_quality",
    "_is_likely_tcvn3",
    "_is_likely_vni",
    "_repair_vietnamese_text",
    "_repair_spaced_vietnamese_letters",
    "_clean_page_text",
    "_detect_section_title",
    "_try_ocr_pdf_page",
    "_extract_text_from_synthetic_pdf_bytes",
    "_decode_plain_text_bytes",
    "_split_plain_text_into_pages",
    "_extract_pymupdf_page_text",
    "_is_signature_boilerplate_only",
    "_finalize_pages_readability_metadata",
    "_evaluate_text_layer_page",
    "extract_pages_from_pdf",
    "extract_pages_from_document",
    "chunk_report_pages",
    "SAMPLE_REPORTS",
    "get_sample_reports_list",
    "get_sample_report_by_id",
    "generate_pdf_bytes_from_report_data",
    "generate_sample_pdf_bytes",
    "generate_validation_report_pdf_bytes",
]
