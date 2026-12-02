"""
Layer 1 Facade: Re-exports modular document processing components from `backend.document`
for full backwards compatibility across existing imports and tests.
"""

from backend.document import *  # noqa: F401, F403
from backend.document import (  # explicit private re-exports for `from backend.pdf_processor import _...`
    _clean_page_text,
    _compute_vietnamese_text_quality,
    _decode_plain_text_bytes,
    _detect_section_title,
    _evaluate_text_layer_page,
    _extract_pymupdf_page_text,
    _extract_text_from_synthetic_pdf_bytes,
    _finalize_pages_readability_metadata,
    _fix_utf8_mojibake,
    _font_encoding_hint,
    _is_likely_tcvn3,
    _is_likely_vni,
    _is_signature_boilerplate_only,
    _repair_spaced_vietnamese_letters,
    _repair_vietnamese_text,
    _split_plain_text_into_pages,
    _tcvn3_to_unicode,
    _try_ocr_pdf_page,
    _vni_to_unicode,
)
