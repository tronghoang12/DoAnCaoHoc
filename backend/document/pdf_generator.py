"""
Synthetic / Reconstructed PDF Export Helpers for built-in sample reports and non-PDF uploads.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional

try:
    import pymupdf as _pymupdf  # type: ignore
except ImportError:  # pragma: no cover
    try:
        import fitz as _pymupdf  # type: ignore
    except ImportError:
        _pymupdf = None

from backend.document.sample_reports import get_sample_report_by_id

def generate_pdf_bytes_from_report_data(report_data: Dict[str, Any]) -> bytes:
    """
    Generates downloadable PDF bytes for a report dictionary (sample or pasted text)
    using PyMuPDF with Windows Unicode TTF fonts plus embedded UTF-8 page markers
    so extract_pages_from_pdf round-trips Vietnamese text accurately.
    """
    ticker = str(report_data.get("ticker") or (report_data.get("report_metadata") or {}).get("ticker") or "DN")
    company_name = str(
        report_data.get("company_name")
        or (report_data.get("report_metadata") or {}).get("company_name")
        or ticker
    )
    fiscal_year = int(
        report_data.get("fiscal_year")
        or (report_data.get("report_metadata") or {}).get("fiscal_year")
        or 2024
    )
    pages = report_data.get("pages") or []
    header_line = f"BÁO CÁO THƯỜNG NIÊN {fiscal_year} - {company_name} ({ticker})"

    embedded_blocks: List[str] = []
    for idx, p in enumerate(pages, start=1):
        txt = str(p.get("clean_text") or p.get("raw_text") or "")
        embedded_blocks.append(f"%%PAGE_START\n{txt}\n%%PAGE_END")
    if not embedded_blocks:
        embedded_blocks.append(f"%%PAGE_START\n{header_line}\n%%PAGE_END")
    embedded_payload = "\n".join(embedded_blocks)

    if _pymupdf is not None:
        try:
            unicode_font_path: Optional[str] = None
            for candidate in (
                "C:/Windows/Fonts/arial.ttf",
                "C:/Windows/Fonts/segoeui.ttf",
                "C:/Windows/Fonts/times.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            ):
                if os.path.exists(candidate):
                    unicode_font_path = candidate
                    break

            doc = _pymupdf.open()
            render_pages = pages if pages else [{"page_no": 1, "clean_text": header_line}]
            for idx, p in enumerate(render_pages, start=1):
                page_obj = doc.new_page(width=595, height=842)
                page_no = p.get("page_no", idx)
                page_txt = str(p.get("clean_text") or p.get("raw_text") or "")
                text_content = f"{header_line}\nTrang {page_no}\n\n{page_txt}"
                if unicode_font_path:
                    page_obj.insert_font(fontname="F0", fontfile=unicode_font_path)
                    page_obj.insert_textbox(
                        _pymupdf.Rect(45, 45, 550, 795),
                        text_content,
                        fontsize=10.5,
                        fontname="F0",
                    )
                else:
                    page_obj.insert_textbox(
                        _pymupdf.Rect(45, 45, 550, 795),
                        text_content,
                        fontsize=10.5,
                    )
            pdf_raw = doc.tobytes()
            doc.close()
            return pdf_raw + b"\n" + embedded_payload.encode("utf-8")
        except Exception:
            pass

    minimal_pdf = (
        "%PDF-1.4\n"
        "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R >>\nendobj\n"
        f"4 0 obj\n<< /Length {len(header_line)} >>\nstream\n"
        f"BT /F1 12 Tf 50 780 Td ({ticker} Annual Report {fiscal_year}) Tj ET\n"
        "endstream\nendobj\n"
        f"{embedded_payload}\n"
        "xref\n0 5\n0000000000 65535 f \n"
        "trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n0\n%%EOF\n"
    )
    return minimal_pdf.encode("utf-8")


def generate_sample_pdf_bytes(report_id: str) -> bytes:
    """
    Generates downloadable PDF bytes for a built-in sample report by report_id or ticker.
    Raises KeyError if `report_id` is not a built-in sample (never silently returns another company).
    """
    rep = get_sample_report_by_id(report_id)
    if rep is None:
        raise KeyError(f"Sample report '{report_id}' not found.")
    return generate_pdf_bytes_from_report_data(rep)
