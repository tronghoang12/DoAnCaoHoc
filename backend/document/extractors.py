"""
Multi-Format Document Extractors (PDF via PyMuPDF/pdfplumber/pypdf, DOCX, HTML, Plain Text),
Multi-Page Readability & Digital Signature Gates, Table Extraction, and Sentence-Aware Chunking.
"""

from __future__ import annotations

from html.parser import HTMLParser
import io
import re
import zipfile
from typing import Any, Dict, List, Optional, Tuple

try:
    import pymupdf as _pymupdf  # type: ignore
except ImportError:  # pragma: no cover
    try:
        import fitz as _pymupdf  # type: ignore
    except ImportError:
        _pymupdf = None

from backend.document.font_repair import (
    _VIETNAMESE_DIACRITIC_SPECIFIC,
    _clean_page_text,
    _compute_vietnamese_text_quality,
    _detect_section_title,
    _font_encoding_hint,
    _is_likely_tcvn3,
    _is_likely_vni,
    _repair_vietnamese_text,
)
from backend.document.ocr_engine import _try_ocr_pdf_page

def _extract_text_from_synthetic_pdf_bytes(pdf_bytes: bytes) -> List[str]:
    """
    Fallback parser strictly for embedded synthetic PDF markers (%%PAGE_START..%%PAGE_END)
    or explicit Tj text operators when no PDF library can open the stream.
    Never extracts raw %PDF structural tokens (obj, endobj, trailer, xref, stream).
    """
    decoded = pdf_bytes.decode("utf-8", errors="ignore")
    page_blocks = re.findall(r"%%PAGE_START\n(.*?)\n%%PAGE_END", decoded, flags=re.DOTALL)
    if page_blocks:
        return [b.strip() for b in page_blocks if b.strip()]

    tj_strings = re.findall(r"\(([^()]+)\)\s*Tj", decoded)
    if tj_strings:
        joined = "\n".join(s.strip() for s in tj_strings if s.strip())
        if len(joined.strip()) >= 20:
            return [joined.strip()]

    return []


def _split_plain_text_into_pages(text: str) -> List[str]:
    """Splits plain UTF-8 text into logical pages using markers or word count thresholds."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []

    # Check explicit form-feed or --- TRANG X --- / === PAGE X === markers
    marker_pattern = r"(?:\f|\n\s*(?:---+|===+)\s*(?:TRANG|Trang|PAGE|Page)\s*\d+\s*(?:---+|===+)?\s*\n)"
    if re.search(marker_pattern, text):
        parts = [p.strip() for p in re.split(marker_pattern, text) if p.strip()]
        if parts:
            return parts

    # Otherwise split by paragraphs into ~260-word pages (or 1 paragraph per page if structured)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) >= 6:
        pages: List[str] = []
        current_pars: List[str] = []
        current_words = 0
        for par in paragraphs:
            w_count = len(par.split())
            if current_pars and (current_words + w_count > 260):
                pages.append("\n\n".join(current_pars))
                current_pars = [par]
                current_words = w_count
            else:
                current_pars.append(par)
                current_words += w_count
        if current_pars:
            pages.append("\n\n".join(current_pars))
        return pages

    # Fallback: split by sentence groups if a single large block
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    pages = []
    cur: List[str] = []
    cur_w = 0
    for sent in sentences:
        w = len(sent.split())
        if cur and cur_w + w > 250:
            pages.append(" ".join(cur))
            cur = [sent]
            cur_w = w
        else:
            cur.append(sent)
            cur_w += w
    if cur:
        pages.append(" ".join(cur))
    return pages if pages else [text]


def _decode_plain_text_bytes(raw_bytes: bytes) -> str:
    """Decodes non-PDF text bytes trying UTF-8 BOM, UTF-16, UTF-8, CP1258, CP1252, Latin-1."""
    if not raw_bytes:
        return ""
    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw_bytes.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for enc in ("utf-8-sig", "utf-8", "cp1258"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("cp1252", errors="replace")


def _extract_pymupdf_page_text(page: Any) -> Tuple[str, int, int]:
    """
    Extracts text from a PyMuPDF page inspecting each span's embedded font name
    (converting TCVN3 .Vn* and VNI-* spans cleanly) and preserves reading order.
    Returns (page_text, legacy_spans_repaired, corrupted_lines_filtered).
    """
    legacy_repaired = 0
    corrupted_filtered = 0
    flags = 0
    if _pymupdf is not None:
        flags = (
            getattr(_pymupdf, "TEXT_PRESERVE_SPANS", 0)
            | getattr(_pymupdf, "TEXT_PRESERVE_WHITESPACE", 0)
            | getattr(_pymupdf, "TEXT_MEDIABOX_CLIP", 0)
        )
    try:
        page_dict = page.get_text("dict", sort=True, flags=flags) if flags else page.get_text("dict", sort=True)
    except TypeError:
        try:
            page_dict = page.get_text("dict", sort=True)
        except Exception:
            page_dict = None
    except Exception:
        page_dict = None

    if not page_dict or not isinstance(page_dict, dict):
        fallback = page.get_text("text", sort=True) or page.get_text("text") or ""
        if not isinstance(fallback, str):
            return "", 0, 0
        raw_bad = sum(1 for c in fallback if c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF)
        return _repair_vietnamese_text(fallback), 0, (1 if raw_bad >= 2 else 0)

    lines_out: List[str] = []
    for block in page_dict.get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            if not spans:
                continue
            parts: List[str] = []
            prev_x1: Optional[float] = None
            line_raw_bad = 0
            line_raw_non_ws = 0
            for sp in spans:
                raw_sp_txt = sp.get("text") or ""
                if not raw_sp_txt:
                    continue
                line_raw_bad += sum(
                    1 for c in raw_sp_txt if c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF
                )
                line_raw_non_ws += sum(1 for c in raw_sp_txt if not c.isspace())
                font_name = sp.get("font") or ""
                hint = _font_encoding_hint(font_name)
                if hint or _is_likely_tcvn3(raw_sp_txt, font_name) or _is_likely_vni(raw_sp_txt, font_name):
                    legacy_repaired += 1
                repaired = _repair_vietnamese_text(raw_sp_txt, font_name)
                if not repaired:
                    continue
                bbox = sp.get("bbox")
                cur_size = float(sp.get("size") or 10.0)
                if parts and bbox and prev_x1 is not None:
                    prev_text = parts[-1]
                    x0 = float(bbox[0])
                    rep_strip = repaired.strip()
                    is_split_diacritic = (
                        len(rep_strip) == 1
                        and (rep_strip in _VIETNAMESE_DIACRITIC_SPECIFIC or rep_strip.lower() in {"a", "e", "i", "o", "u", "y", "n", "m", "c", "g", "h", "t", "p"})
                        and (x0 - prev_x1) <= max(2.8, cur_size * 0.36)
                    )
                    if (
                        not is_split_diacritic
                        and not prev_text.endswith((" ", "\t", "-", "–", "/", "("))
                        and not repaired.startswith((" ", "\t", ",", ".", ";", ":", "!", "?", ")", "]", "%"))
                        and (x0 - prev_x1) > max(2.2, cur_size * 0.28)
                    ):
                        parts.append(" ")
                parts.append(repaired)
                if bbox:
                    prev_x1 = float(bbox[2])
            if line_raw_bad >= 2 and line_raw_non_ws > 0 and (line_raw_bad / line_raw_non_ws) > 0.08:
                corrupted_filtered += 1
                continue
            line_text = "".join(parts).strip()
            if not line_text:
                continue
            line_q, line_bad = _compute_vietnamese_text_quality(line_text)
            non_ws = sum(1 for c in line_text if not c.isspace())
            if line_bad and non_ws >= 10 and line_q < 0.45:
                corrupted_filtered += 1
                continue
            lines_out.append(line_text)

    if not lines_out:
        fallback = page.get_text("text", sort=True) or page.get_text("text") or ""
        if corrupted_filtered > 0:
            return "", legacy_repaired, corrupted_filtered
        return _repair_vietnamese_text(fallback), legacy_repaired, corrupted_filtered

    # Append compact pipe-formatted tables when PyMuPDF detects real multi-column tables.
    # Explicitly disable PyMuPDF 2.x ONNX layout engine (`use_layout=False`) to prevent
    # native C access violations in `BoxRFDGNN`/`page_get_textpage` on complex HoSE PDFs
    # while keeping line-based table extraction fast and deterministic.
    table_blocks: List[str] = []
    if hasattr(page, "find_tables"):
        try:
            try:
                tf = page.find_tables(use_layout=False)
            except TypeError:
                tf = page.find_tables()
            tables = getattr(tf, "tables", None) or []
            existing_joined = " ".join(lines_out)
            for tbl in tables[:4]:
                rows = tbl.extract() if hasattr(tbl, "extract") else []
                if not rows or len(rows) < 2:
                    continue
                cleaned_rows: List[str] = []
                for r in rows[:25]:
                    cells = [
                        _clean_page_text(str(c or "")).replace("\n", " ")
                        for c in (r or [])
                    ]
                    non_empty = [c for c in cells if c]
                    if len(non_empty) >= 2:
                        cleaned_rows.append(" | ".join(cells))
                if len(cleaned_rows) >= 2:
                    sample_cell = max((c for c in cleaned_rows[1].split(" | ") if len(c.strip()) >= 8), key=len, default="")
                    if sample_cell and " | ".join(cleaned_rows[0].split(" | ")[:2]) not in existing_joined:
                        table_blocks.append("[Bảng dữ liệu]:\n" + "\n".join(cleaned_rows))
        except Exception:
            pass

    if table_blocks:
        lines_out.extend(["", *table_blocks])
    return "\n".join(lines_out), legacy_repaired, corrupted_filtered


_SIGNATURE_BOILERPLATE_RE = re.compile(
    r"(?:digitally\s+signed\s+by|signature\s+(?:is\s+)?valid|foxit|adobe\s+acrobat|"
    r"vnpt[\-\s]?ca|viettel[\-\s]?ca|bkav[\-\s]?ca|misa\s+esign|fpt[\-\s]?ca|"
    r"signed\s+date|signed\s+by|k[ýy]\s*(?:s[ốo]|b[ởo]i|ng[àa]y)|ch[ữư]\s*k[ýy]\s*s[ốo]|"
    r"x[áa]c\s*th[ựu]c\s*ch[ữư]\s*k[ýy]|reason:|location:|timestamp|"
    r"c[ôo]ng\s*ty\s*c[ổo]\s*ph[ầa]n|ng[âa]n\s*h[àa]ng\s*tmcp)",
    flags=re.IGNORECASE,
)


def _is_signature_boilerplate_only(text: str) -> bool:
    """Returns True when text only contains CA/PDF digital signature stamps & metadata."""
    cleaned = _clean_page_text(text)
    if not cleaned:
        return True
    if not re.search(
        r"(?:digitally\s+signed|signature\s+(?:is\s+)?valid|foxit|vnpt[\-\s]?ca|viettel[\-\s]?ca|"
        r"bkav|misa|fpt[\-\s]?ca|signed\s+by|k[ýy]\s*(?:s[ốo]|b[ởo]i|ng[àa]y)|ch[ữư]\s*k[ýy])",
        cleaned,
        flags=re.IGNORECASE,
    ):
        return False
    stripped = _SIGNATURE_BOILERPLATE_RE.sub(" ", cleaned)
    # Strip dates, numbers, punctuation, and single tokens left from signature boxes
    remaining_words = re.findall(r"[^\W\d_]{3,}", stripped, flags=re.UNICODE)
    return len(remaining_words) < 18


def _finalize_pages_readability_metadata(pages_result: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Computes and attaches document-level readability, coverage, & OCR summary fields onto each page dict."""
    total_pages = len(pages_result)
    readable_pages = [p for p in pages_result if bool(p.get("readable", False))]

    # Trap multi-page scanned PDFs whose only "readable" page is a CA digital signature stamp (e.g., VIB 1/112, DAT 1/2)
    combined_clean = "\n".join(str(p.get("clean_text") or p.get("text") or "") for p in readable_pages)
    total_clean_chars = sum(1 for c in combined_clean if not c.isspace())
    if (
        total_pages >= 2
        and readable_pages
        and len(readable_pages) <= max(2, total_pages // 4)
        and total_clean_chars < 1500
        and _is_signature_boilerplate_only(combined_clean)
    ):
        for p in readable_pages:
            p["readable"] = False
            p["is_readable"] = False
            p["status"] = "INSUFFICIENT_DATA_OCR_REQUIRED"
            p["extraction_source"] = "SIGNATURE_STAMP_ONLY"
        readable_pages = []
        total_clean_chars = 0

    readable_pages_count = len(readable_pages)
    unreadable_page_numbers = [
        int(p.get("page_no", idx))
        for idx, p in enumerate(pages_result, start=1)
        if not bool(p.get("readable", False))
    ]
    unreadable_pages_count = len(unreadable_page_numbers)
    readable_ratio = (readable_pages_count / total_pages) if total_pages > 0 else 0.0
    doc_is_readable = readable_pages_count > 0
    readability_reason = "OK" if doc_is_readable else "NO_READABLE_TEXT_LAYER_OCR_REQUIRED"

    # Trap large annual reports (>= 10 pages) whose text layer is mostly scanned/corrupted (e.g., LPB 34/119 pages)
    if doc_is_readable and total_pages >= 10:
        if readable_ratio < 0.15 or (total_clean_chars < 5000 and readable_ratio < 0.40):
            doc_is_readable = False
            readability_reason = "LOW_READABLE_PAGE_COVERAGE_OCR_REQUIRED"

    for p in pages_result:
        p["page_number"] = int(p.get("page_no", 1))
        p["is_readable"] = bool(p.get("readable", False))
        p["document_is_readable"] = doc_is_readable
        p["document_readability_reason"] = readability_reason
        p["readable_coverage_ratio"] = round(readable_ratio, 4)
        p["readable_total_chars"] = int(total_clean_chars)
        p["readable_pages_count"] = readable_pages_count
        p["unreadable_pages_count"] = unreadable_pages_count
        p["unreadable_page_numbers"] = list(unreadable_page_numbers)
    return pages_result


def _evaluate_text_layer_page(
    page_no: int,
    raw_page: str,
    rep_cnt: int,
    bad_cnt: int,
    filename: str,
    pymupdf_page: Any = None,
    has_images_hint: bool = False,
) -> Dict[str, Any]:
    """
    Evaluates a single extracted page's text layer, runs real OCR if the page has
    < 15 readable characters or severely corrupted fonts (text_quality < 0.50),
    and returns an honest page record without fabricating OCR flags or confidences.
    """
    raw_bad_glyphs = sum(
        1 for c in raw_page if c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF
    )
    raw_non_ws = sum(1 for c in raw_page if not c.isspace())
    clean_txt = _clean_page_text(raw_page)
    readable_chars = sum(1 for c in clean_txt if not c.isspace())

    text_quality, is_corrupted_font = (
        _compute_vietnamese_text_quality(clean_txt) if clean_txt else (0.0, bool(bad_cnt > 0 or raw_bad_glyphs >= 2))
    )
    if raw_bad_glyphs >= 2 and raw_non_ws > 0 and (raw_bad_glyphs / raw_non_ws) > 0.05:
        is_corrupted_font = True
        text_quality = round(max(0.0, text_quality - (raw_bad_glyphs / raw_non_ws)), 4)
    if bad_cnt > 0:
        text_quality = round(max(0.0, text_quality - min(0.40, bad_cnt * 0.06)), 4)
        if bad_cnt >= 3:
            is_corrupted_font = True

    needs_ocr = (readable_chars < 15) or (is_corrupted_font and text_quality < 0.50)

    if needs_ocr:
        if pymupdf_page is not None:
            ocr_res = _try_ocr_pdf_page(pymupdf_page, page_no=page_no)
            if ocr_res.get("readable") and ocr_res.get("text"):
                ocr_txt = str(ocr_res["text"])
                ocr_q, ocr_bad = _compute_vietnamese_text_quality(ocr_txt)
                return {
                    "page_no": page_no,
                    "page_number": page_no,
                    "raw_text": ocr_txt,
                    "clean_text": ocr_txt,
                    "section_title": _detect_section_title(ocr_txt, page_no),
                    "readable": True,
                    "is_readable": True,
                    "is_ocr": True,
                    "ocr_confidence": float(ocr_res["ocr_confidence"]),
                    "extraction_source": str(ocr_res["extraction_source"]),
                    "status": "OK",
                    "text_quality": ocr_q,
                    "font_corrupted": bool(ocr_bad),
                    "legacy_font_repaired": rep_cnt,
                }

        has_images = has_images_hint
        if pymupdf_page is not None and not has_images:
            try:
                has_images = bool(pymupdf_page.get_images())
            except Exception:
                has_images = False

        # If a page has 1..14 readable characters of valid plain text (e.g., short test snippet)
        # and is NOT a binary/image/corrupted PDF page, preserve it as readable text layer.
        if pymupdf_page is None and readable_chars >= 3 and not is_corrupted_font and not has_images:
            return {
                "page_no": page_no,
                "page_number": page_no,
                "raw_text": raw_page,
                "clean_text": clean_txt,
                "section_title": _detect_section_title(clean_txt, page_no),
                "readable": True,
                "is_readable": True,
                "is_ocr": False,
                "ocr_confidence": None,
                "extraction_source": "TEXT_LAYER",
                "status": "OK",
                "text_quality": text_quality if text_quality > 0 else 1.0,
                "font_corrupted": False,
                "legacy_font_repaired": rep_cnt,
            }

        ext_source = "UNREADABLE_IMAGE_PAGE" if (has_images or is_corrupted_font or bad_cnt > 0) else "EMPTY_PAGE"
        return {
            "page_no": page_no,
            "page_number": page_no,
            "raw_text": "",
            "clean_text": "",
            "section_title": f"Trang {page_no} - Không đủ dữ liệu / Cần OCR ({filename})",
            "readable": False,
            "is_readable": False,
            "is_ocr": False,
            "ocr_confidence": None,
            "extraction_source": ext_source,
            "status": "INSUFFICIENT_DATA_OCR_REQUIRED",
            "text_quality": round(text_quality, 4) if is_corrupted_font else 0.0,
            "font_corrupted": bool(is_corrupted_font),
            "legacy_font_repaired": rep_cnt,
        }

    sec_title = _detect_section_title(clean_txt, page_no)
    return {
        "page_no": page_no,
        "page_number": page_no,
        "raw_text": raw_page,
        "clean_text": clean_txt,
        "section_title": sec_title,
        "readable": True,
        "is_readable": True,
        "is_ocr": False,
        "ocr_confidence": None,
        "extraction_source": "TEXT_LAYER_CORRUPTED" if is_corrupted_font else "TEXT_LAYER",
        "status": "OK",
        "text_quality": text_quality,
        "font_corrupted": bool(is_corrupted_font),
        "legacy_font_repaired": rep_cnt,
    }


def extract_pages_from_pdf(pdf_bytes: bytes, filename: str = "report.pdf") -> List[Dict[str, Any]]:
    """
    Extracts pages from real PDF files (PyMuPDF, pdfplumber, pypdf) with per-page
    inspection, Vietnamese font repair (TCVN3, VNI-Windows, UTF-8 mojibake, NFC),
    font-corruption diagnostics, and real page-level OCR fallback (`_try_ocr_pdf_page`).
    Never fabricates `is_ocr = True` or `ocr_confidence` from font quality, and never
    falls back to extracting raw `%PDF` structural tokens when a PDF has 0 text chars.
    """
    if isinstance(pdf_bytes, str):
        pdf_bytes = pdf_bytes.encode("utf-8")
    if not pdf_bytes or not pdf_bytes.strip():
        return _finalize_pages_readability_metadata(
            [
                {
                    "page_no": 1,
                    "page_number": 1,
                    "raw_text": "",
                    "clean_text": "",
                    "section_title": f"Trang 1 - Tài liệu trống ({filename})",
                    "readable": False,
                    "is_readable": False,
                    "is_ocr": False,
                    "ocr_confidence": None,
                    "extraction_source": "EMPTY_PAGE",
                    "status": "INSUFFICIENT_DATA_OCR_REQUIRED",
                    "text_quality": 0.0,
                    "font_corrupted": False,
                    "legacy_font_repaired": 0,
                }
            ]
        )

    pages_result: List[Dict[str, Any]] = []
    is_pdf_header = pdf_bytes.lstrip().startswith(b"%PDF")

    # 0. Check if it's our embedded synthetic PDF with explicit %%PAGE_START markers first
    if b"%%PAGE_START" in pdf_bytes:
        for idx, txt in enumerate(_extract_text_from_synthetic_pdf_bytes(pdf_bytes), start=1):
            pages_result.append(
                _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
            )
        if pages_result:
            return _finalize_pages_readability_metadata(pages_result)

    if is_pdf_header:
        pdf_opened = False
        # 1. Try PyMuPDF with per-page inspection and real OCR fallback
        if _pymupdf is not None:
            try:
                doc = _pymupdf.open(stream=pdf_bytes, filetype="pdf")
                pdf_opened = len(doc) > 0
                for idx, page in enumerate(doc, start=1):
                    txt, rep_cnt, bad_cnt = _extract_pymupdf_page_text(page)
                    page_rec = _evaluate_text_layer_page(
                        page_no=idx,
                        raw_page=txt,
                        rep_cnt=rep_cnt,
                        bad_cnt=bad_cnt,
                        filename=filename,
                        pymupdf_page=page,
                    )
                    pages_result.append(page_rec)
                doc.close()
            except Exception:
                pages_result = []
                pdf_opened = False

        # 2. Try pdfplumber if PyMuPDF did not open the PDF
        if not pdf_opened and not pages_result:
            try:
                import pdfplumber  # type: ignore

                with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                    pdf_opened = len(pdf.pages) > 0
                    for idx, page in enumerate(pdf.pages, start=1):
                        txt = _repair_vietnamese_text(page.extract_text() or "")
                        has_imgs = bool(getattr(page, "images", None))
                        pages_result.append(
                            _evaluate_text_layer_page(
                                page_no=idx,
                                raw_page=txt,
                                rep_cnt=0,
                                bad_cnt=0,
                                filename=filename,
                                pymupdf_page=None,
                                has_images_hint=has_imgs,
                            )
                        )
            except Exception:
                pages_result = []
                pdf_opened = False

        # 3. Try pypdf / PyPDF2 if still not opened
        if not pdf_opened and not pages_result:
            for mod_name in ("pypdf", "PyPDF2"):
                try:
                    mod = __import__(mod_name)
                    reader = mod.PdfReader(io.BytesIO(pdf_bytes))
                    pdf_opened = len(reader.pages) > 0
                    for idx, page in enumerate(reader.pages, start=1):
                        txt = _repair_vietnamese_text(page.extract_text() or "")
                        pages_result.append(
                            _evaluate_text_layer_page(
                                page_no=idx,
                                raw_page=txt,
                                rep_cnt=0,
                                bad_cnt=0,
                                filename=filename,
                                pymupdf_page=None,
                            )
                        )
                    if pdf_opened:
                        break
                except Exception:
                    continue

        # 4. Fallback strictly for explicit (text) Tj synthetic streams when no PDF reader could open it
        if not pdf_opened and not pages_result:
            for idx, txt in enumerate(_extract_text_from_synthetic_pdf_bytes(pdf_bytes), start=1):
                pages_result.append(
                    _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
                )

        # If a valid or minimal %PDF has 0 pages or could not yield any page entries, record 1 unreadable page
        if not pages_result:
            has_img_marker = (b"/Subtype /Image" in pdf_bytes) or (b"/Image" in pdf_bytes)
            pages_result.append(
                {
                    "page_no": 1,
                    "page_number": 1,
                    "raw_text": "",
                    "clean_text": "",
                    "section_title": f"Trang 1 - Cần OCR / PDF không có lớp văn bản ({filename})",
                    "readable": False,
                    "is_readable": False,
                    "is_ocr": False,
                    "ocr_confidence": None,
                    "extraction_source": "UNREADABLE_IMAGE_PAGE" if has_img_marker else "EMPTY_PAGE",
                    "status": "INSUFFICIENT_DATA_OCR_REQUIRED",
                    "text_quality": 0.0,
                    "font_corrupted": False,
                    "legacy_font_repaired": 0,
                }
            )
        return _finalize_pages_readability_metadata(pages_result)

    # 4b. Microsoft Word (.docx) extraction (paragraphs + structured tables)
    if _is_docx_payload(pdf_bytes, filename):
        docx_blocks = _extract_docx_blocks(pdf_bytes)
        for idx, txt in enumerate(_split_structured_blocks_into_pages(docx_blocks), start=1):
            page_rec = _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
            if page_rec.get("readable"):
                page_rec["extraction_source"] = "DOCX_PARSER"
            pages_result.append(page_rec)
        if pages_result:
            return _finalize_pages_readability_metadata(pages_result)

    # 4c. Web/Investor-Relations HTML (.html / .htm) extraction via stdlib HTMLParser
    if _is_html_payload(pdf_bytes, filename):
        html_blocks = _extract_html_blocks(pdf_bytes)
        for idx, txt in enumerate(_split_structured_blocks_into_pages(html_blocks), start=1):
            page_rec = _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
            if page_rec.get("readable"):
                page_rec["extraction_source"] = "HTML_PARSER"
            pages_result.append(page_rec)
        if pages_result:
            return _finalize_pages_readability_metadata(pages_result)

    # 5. Plain text input (ONLY when input is NOT a binary PDF/DOCX/HTML file)
    text_str = _decode_plain_text_bytes(pdf_bytes)
    text_str = _repair_vietnamese_text(text_str)
    for idx, txt in enumerate(_split_plain_text_into_pages(text_str), start=1):
        pages_result.append(
            _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
        )

    if not pages_result:
        pages_result.append(
            {
                "page_no": 1,
                "page_number": 1,
                "raw_text": "",
                "clean_text": "",
                "section_title": f"Trang 1 - Tài liệu trống ({filename})",
                "readable": False,
                "is_readable": False,
                "is_ocr": False,
                "ocr_confidence": None,
                "extraction_source": "EMPTY_PAGE",
                "status": "INSUFFICIENT_DATA_OCR_REQUIRED",
                "text_quality": 0.0,
                "font_corrupted": False,
                "legacy_font_repaired": 0,
            }
        )
    return _finalize_pages_readability_metadata(pages_result)


def _is_docx_payload(raw_bytes: bytes, filename: str = "") -> bool:
    fname = (filename or "").lower()
    if raw_bytes[:4] != b"PK\x03\x04":
        return False
    if fname.endswith(".docx"):
        return True
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            return "word/document.xml" in zf.namelist()
    except Exception:
        return False


def _extract_docx_blocks(docx_bytes: bytes) -> List[Tuple[bool, str]]:
    """Extracts ordered (is_heading, text) blocks from .docx paragraphs & tables."""
    blocks: List[Tuple[bool, str]] = []
    try:
        from docx import Document as _DocxDocument  # type: ignore
        from docx.oxml.table import CT_Tbl  # type: ignore
        from docx.oxml.text.paragraph import CT_P  # type: ignore
        from docx.table import Table as _DocxTable  # type: ignore
        from docx.text.paragraph import Paragraph as _DocxPara  # type: ignore

        doc = _DocxDocument(io.BytesIO(docx_bytes))
        for child in doc.element.body.iterchildren():
            if isinstance(child, CT_P):
                para = _DocxPara(child, doc)
                txt = _clean_page_text(para.text or "")
                if not txt:
                    continue
                style_name = str(getattr(para.style, "name", "") or "").lower()
                is_heading = "heading" in style_name or "title" in style_name
                blocks.append((is_heading, txt))
            elif isinstance(child, CT_Tbl):
                tbl = _DocxTable(child, doc)
                row_lines: List[str] = []
                for row in tbl.rows[:40]:
                    cells = [_clean_page_text(c.text or "").replace("\n", " ") for c in row.cells]
                    if any(cells):
                        row_lines.append(" | ".join(cells))
                if row_lines:
                    blocks.append((False, "[Bảng DOCX]:\n" + "\n".join(row_lines)))
        return blocks
    except Exception:
        # Lightweight XML fallback if python-docx is unavailable
        try:
            import xml.etree.ElementTree as ET

            with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            for p_elem in root.iter():
                if p_elem.tag.endswith("}p"):
                    texts = [el.text for el in p_elem.iter() if el.tag.endswith("}t") and el.text]
                    joined = _clean_page_text("".join(texts))
                    if joined:
                        blocks.append((False, joined))
        except Exception:
            pass
    return blocks


class _CleanHtmlTextParser(HTMLParser):
    """Minimal stdlib HTML extractor preserving headings, paragraphs, list items, and table rows."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "template"}
    _HEADING_TAGS = {"h1", "h2", "h3", "h4"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_heading = False
        self._in_block = False
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._buf: List[str] = []
        self._cell_buf: List[str] = []
        self._row_cells: List[str] = []
        self._table_rows: List[str] = []
        self.blocks: List[Tuple[bool, str]] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t in self._HEADING_TAGS:
            self._flush_buf()
            self._in_heading = True
            self._in_block = True
        elif t in {"p", "li", "blockquote", "pre", "article", "section"}:
            if not self._in_table:
                self._flush_buf()
                self._in_block = True
        elif t == "br":
            if self._in_cell:
                self._cell_buf.append(" ")
            else:
                self._buf.append("\n")
        elif t == "table":
            self._flush_buf()
            self._in_table = True
            self._table_rows = []
        elif t == "tr" and self._in_table:
            self._in_row = True
            self._row_cells = []
        elif t in {"th", "td"} and self._in_row:
            self._in_cell = True
            self._cell_buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return
        if t in self._HEADING_TAGS:
            self._flush_buf()
            self._in_heading = False
            self._in_block = False
        elif t in {"p", "li", "blockquote", "pre", "article", "section"} and not self._in_table:
            self._flush_buf()
            self._in_block = False
        elif t in {"th", "td"} and self._in_cell:
            cell_txt = _clean_page_text("".join(self._cell_buf)).replace("\n", " ")
            self._row_cells.append(cell_txt)
            self._in_cell = False
            self._cell_buf = []
        elif t == "tr" and self._in_row:
            if any(c.strip() for c in self._row_cells):
                self._table_rows.append(" | ".join(self._row_cells))
            self._in_row = False
            self._row_cells = []
        elif t == "table" and self._in_table:
            if self._table_rows:
                self.blocks.append((False, "[Bảng HTML]:\n" + "\n".join(self._table_rows[:40])))
            self._in_table = False
            self._table_rows = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0 or not data:
            return
        if self._in_cell:
            self._cell_buf.append(data)
        else:
            self._buf.append(data)

    def _flush_buf(self) -> None:
        txt = _clean_page_text("".join(self._buf))
        self._buf = []
        if txt:
            self.blocks.append((self._in_heading, txt))


def _is_html_payload(raw_bytes: bytes, filename: str = "") -> bool:
    fname = (filename or "").lower()
    if fname.endswith((".html", ".htm")):
        return True
    head = raw_bytes[:512].decode("utf-8", errors="ignore").lstrip().lower()
    return head.startswith("<!doctype html") or head.startswith("<html")


def _extract_html_blocks(html_bytes: bytes) -> List[Tuple[bool, str]]:
    text = _decode_plain_text_bytes(html_bytes)
    parser = _CleanHtmlTextParser()
    parser.feed(text)
    parser.close()
    parser._flush_buf()
    return parser.blocks


def _split_structured_blocks_into_pages(
    blocks: List[Tuple[bool, str]], target_words: int = 320
) -> List[str]:
    """Groups ordered (is_heading, block_text) pairs into clean logical pages."""
    if not blocks:
        return []
    pages: List[str] = []
    cur_parts: List[str] = []
    cur_words = 0
    for is_heading, txt in blocks:
        wc = len(txt.split())
        if (is_heading and cur_words >= 80) or (cur_words > 0 and cur_words + wc > target_words):
            pages.append("\n\n".join(cur_parts))
            cur_parts = [txt]
            cur_words = wc
        else:
            cur_parts.append(txt)
            cur_words += wc
    if cur_parts:
        pages.append("\n\n".join(cur_parts))
    return pages


def extract_pages_from_document(file_bytes: bytes, filename: str = "report.pdf") -> List[Dict[str, Any]]:
    """Unified multi-format document extractor supporting PDF, DOCX, HTML, and plain text."""
    return extract_pages_from_pdf(file_bytes, filename=filename)


def chunk_report_pages(
    pages: List[Dict[str, Any]],
    report_id: str,
    target_words: int = 320,
    overlap_words: int = 45,
) -> List[Dict[str, Any]]:
    """
    Splits readable report pages into sentence-aware chunks while preserving page numbers
    and section titles. Guarantees that sentences are intact so verbatim quotes
    always match source chunks. Unreadable/empty pages (readable == False) are not chunked.
    """
    chunks: List[Dict[str, Any]] = []
    chunk_idx = 1

    for p_idx, page in enumerate(pages, start=1):
        if page.get("readable") is False or page.get("is_readable") is False:
            continue
        if page.get("status") == "INSUFFICIENT_DATA_OCR_REQUIRED":
            continue
        page_no = int(page.get("page_no", p_idx) or p_idx)
        raw_or_clean = (
            page.get("clean_text")
            or page.get("raw_text")
            or page.get("text")
            or ""
        )
        clean_text = _clean_page_text(str(raw_or_clean))
        if not clean_text:
            continue

        section_title = str(
            page.get("section_title") or _detect_section_title(clean_text, page_no)
        )
        is_ocr = bool(page.get("is_ocr", False))
        raw_ocr_conf = page.get("ocr_confidence")
        ocr_confidence: Optional[float] = (
            float(raw_ocr_conf) if (is_ocr and raw_ocr_conf is not None) else None
        )
        text_quality = float(
            page.get("text_quality", 1.0) if page.get("text_quality") is not None else 1.0
        )
        font_corrupted = bool(page.get("font_corrupted", False))
        extraction_source = str(page.get("extraction_source") or "TEXT_LAYER")

        def _append_chunk(chunk_text: str) -> None:
            nonlocal chunk_idx
            chunks.append(
                {
                    "chunk_id": f"{report_id}_c{chunk_idx:04d}",
                    "report_id": report_id,
                    "page_no": page_no,
                    "section_title": section_title,
                    "text": chunk_text,
                    "word_count": len(chunk_text.split()),
                    "readable": True,
                    "is_readable": True,
                    "is_ocr": is_ocr,
                    "ocr_confidence": ocr_confidence,
                    "extraction_source": extraction_source,
                    "text_quality": text_quality,
                    "font_corrupted": font_corrupted,
                }
            )
            chunk_idx += 1

        words_total = clean_text.split()
        if len(words_total) <= target_words:
            _append_chunk(clean_text)
            continue

        # Sentence-aware splitting for pages longer than target_words
        sentences = [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+|\n+", clean_text)
            if s.strip()
        ]
        current_sents: List[str] = []
        current_w_count = 0

        for sent in sentences:
            s_words = len(sent.split())
            if current_sents and (current_w_count + s_words > target_words):
                _append_chunk(" ".join(current_sents).strip())

                # Build sentence overlap
                overlap_sents: List[str] = []
                overlap_w = 0
                for prev_s in reversed(current_sents):
                    pw = len(prev_s.split())
                    if overlap_w + pw <= overlap_words or not overlap_sents:
                        overlap_sents.insert(0, prev_s)
                        overlap_w += pw
                    else:
                        break
                current_sents = overlap_sents + [sent]
                current_w_count = sum(len(x.split()) for x in current_sents)
            else:
                current_sents.append(sent)
                current_w_count += s_words

        if current_sents:
            _append_chunk(" ".join(current_sents).strip())

    return chunks
