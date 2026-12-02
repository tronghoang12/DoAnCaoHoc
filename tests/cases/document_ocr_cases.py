# -*- coding: utf-8 -*-
import csv
import io
import json
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

try:
    from fastapi.testclient import TestClient
except ImportError:
    from starlette.testclient import TestClient

from tests.cases import EXPECTED_FIELD_CODES, EXPECTED_PILLAR_CODES



def test_sample_reports_load_and_chunk():
    from backend import pdf_processor

    assert len(pdf_processor.SAMPLE_REPORTS) == 6
    industries_seen = set()
    for rep in pdf_processor.SAMPLE_REPORTS:
        report_id = rep["report_id"]
        industries_seen.add(rep["industry_id"])
        pages = rep["pages"]
        assert len(pages) >= 6
        for p in pages:
            assert p["page_no"] >= 1
            assert len(p.get("clean_text") or p.get("raw_text") or "") > 10

        chunks = pdf_processor.chunk_report_pages(pages, report_id=report_id)
        assert len(chunks) >= len(pages)
        for ch in chunks:
            assert ch["page_no"] >= 1
            assert ch["report_id"] == report_id
            assert len(ch["text"].strip()) > 0

        # Verify PDF byte generation & extraction round-trip
        pdf_bytes = pdf_processor.generate_sample_pdf_bytes(report_id)
        assert isinstance(pdf_bytes, (bytes, bytearray)) and len(pdf_bytes) > 50
        extracted_pages = pdf_processor.extract_pages_from_pdf(pdf_bytes, filename=f"{report_id}.pdf")
        assert len(extracted_pages) >= 1
        assert all(ep["page_no"] >= 1 for ep in extracted_pages)

    assert industries_seen == {"NH", "CN", "SX"}


def test_11_vietnamese_pdf_font_repair_and_real_pymupdf_extraction():
    """Verifies real FlateDecode PDF extraction, TCVN3/VNI/Mojibake/NFD repair, and Tab 3 gibberish protection."""
    import os
    import pymupdf
    from fastapi.testclient import TestClient
    from app import app
    from backend.pdf_processor import (
        _fix_utf8_mojibake,
        _repair_vietnamese_text,
        _tcvn3_to_unicode,
        _vni_to_unicode,
        extract_pages_from_pdf,
        normalize_vietnamese_unicode,
    )

    # (a) Real compressed PyMuPDF PDF with Vietnamese diacritics (no %%PAGE_START marker)
    doc = pymupdf.open()
    page1 = doc.new_page(width=595, height=842)
    font_path = next(
        (p for p in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf") if os.path.exists(p)),
        None,
    )
    assert font_path is not None, "Expected Windows Unicode TTF font for test PDF generation"
    page1.insert_font(fontname="F0", fontfile=font_path)
    sample_vn = (
        "Báo cáo thường niên Công ty Cổ phần FPT năm 2024.\n"
        "Trụ cột Hạ tầng và Công nghệ số: FPT Cloud, AI và nền tảng dữ liệu tập trung đạt 95% giao dịch số."
    )
    page1.insert_textbox(pymupdf.Rect(40, 40, 550, 780), sample_vn, fontsize=11, fontname="F0")
    real_pdf_bytes = doc.tobytes(deflate=True)
    doc.close()

    assert b"%%PAGE_START" not in real_pdf_bytes
    extracted = extract_pages_from_pdf(real_pdf_bytes, filename="FPT_BCTN_2024.pdf")
    assert len(extracted) == 1
    assert "Công ty Cổ phần FPT" in extracted[0]["clean_text"]
    assert "Chuyển đổi số" in extracted[0]["clean_text"] or "giao dịch số" in extracted[0]["clean_text"]
    assert "\xad" not in extracted[0]["clean_text"]
    assert "\ufffd" not in extracted[0]["clean_text"]
    assert extracted[0]["font_corrupted"] is False

    # (b) TCVN3 (.VnTime) including 0xAD ('ư' -> 'được')
    tcvn3_sample = "C«ng ty Cæ phÇn FPT chuyÓn ®æi sè ®\u00adîc triÓn khai"
    assert _tcvn3_to_unicode(tcvn3_sample) == "Công ty Cổ phần FPT chuyển đổi số được triển khai"
    assert _repair_vietnamese_text(tcvn3_sample, font_name="ABCDEF+.VnTime") == "Công ty Cổ phần FPT chuyển đổi số được triển khai"

    # (c) VNI-Windows (VNI-Times), testing both 'oâ'->'ô' and standalone 'ô'->'ơ' in one pass
    vni_sample = "Coâng ty Coå phaàn FPT chuyeån ñoåi soá ñöôïc trieån khai döõ lieäu cô sôû"
    assert _vni_to_unicode(vni_sample) == "Công ty Cổ phần FPT chuyển đổi số được triển khai dữ liệu cơ sở"
    assert _repair_vietnamese_text(vni_sample, font_name="VNI-Times") == "Công ty Cổ phần FPT chuyển đổi số được triển khai dữ liệu cơ sở"

    # (d) UTF-8-as-CP1252 mojibake & out-of-order NFD combining marks
    mojibake_sample = "CÃ´ng ty Cá»• pháº§n FPT chuyá»ƒn Ä‘á»•i sá»‘"
    assert _fix_utf8_mojibake(mojibake_sample) == "Công ty Cổ phần FPT chuyển đổi số"
    broken_nfd = "Ba\u0301o ca\u0301o \u0111o\u0309\u0302i mo\u0301\u031bi a\u0301\u0302n \ufffd\uE001"
    repaired_nfd = normalize_vietnamese_unicode(broken_nfd)
    assert "Báo cáo đổi mới ấn" in repaired_nfd
    assert "\ufffd" not in repaired_nfd and "\uE001" not in repaired_nfd

    # (e) Scanned / empty binary PDF never leaks %PDF stream bytes and does not fabricate OCR
    empty_pdf_bytes = (
        b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\nstartxref\n0\n%%EOF"
    )
    scanned_pages = extract_pages_from_pdf(empty_pdf_bytes, filename="FPT_Scan_2024.pdf")
    assert len(scanned_pages) == 1
    assert "%PDF" not in scanned_pages[0]["clean_text"]
    assert scanned_pages[0]["is_readable"] is False
    assert scanned_pages[0]["is_ocr"] is False
    assert scanned_pages[0]["ocr_confidence"] is None

    # (f) Multi-page PDF with corrupted Page 1 + clean DTI Page 2 prioritizes clean DTI chunks in Tab 3
    doc2 = pymupdf.open()
    p_bad = doc2.new_page(width=595, height=842)
    p_bad.insert_textbox(
        pymupdf.Rect(40, 40, 550, 780),
        "\uE001\uE002\ufffd qwrty zxcvb ^~`|\\ ³µ¶·¹º»¼½¾ qwrty zxcvb ^~`|\\",
        fontsize=11,
    )
    p_good = doc2.new_page(width=595, height=842)
    p_good.insert_font(fontname="F0", fontfile=font_path)
    p_good.insert_textbox(
        pymupdf.Rect(40, 40, 550, 780),
        (
            "Công ty Cổ phần FPT đã vận hành trung tâm dữ liệu Data Center đạt chuẩn quốc tế "
            "và hệ thống ERP SAP S/4HANA phục vụ 10 triệu khách hàng số năm 2024."
        ),
        fontsize=11,
        fontname="F0",
    )
    mixed_pdf = doc2.tobytes(deflate=True)
    doc2.close()

    with TestClient(app) as client:
        uploaded_rid = None
        try:
            resp = client.post(
                "/api/analyze-upload",
                data={
                    "ticker": "FPT_TEST",
                    "company_name": "Công ty Cổ phần FPT Test",
                    "industry_id": "CN",
                    "fiscal_year": "2024",
                },
                files={"file": ("FPT_Test_2024.pdf", mixed_pdf, "application/pdf")},
            )
            assert resp.status_code == 200
            payload = resp.json()
            uploaded_rid = payload.get("report_id") or payload.get("report_metadata", {}).get("report_id")
            preview = payload["filtered_chunks_preview"]
            assert len(preview) >= 1
            assert "Công ty Cổ phần FPT" in preview[0]["text"]
            assert "\ufffd" not in preview[0]["text"]
            assert "\uE001" not in preview[0]["text"]
        finally:
            if uploaded_rid:
                from backend import database
                import sqlite3

                db_path = database._get_db_path()
                if db_path.exists():
                    with sqlite3.connect(str(db_path)) as conn:
                        conn.execute("DELETE FROM reports WHERE report_id = ?", (uploaded_rid,))
                        conn.commit()

    # (g) Partial CMap unmapped glyphs (U+FFFD / PUA) are filtered BEFORE stripping so broken words ("Chuyn i s") do not leak
    from backend.pdf_processor import _extract_pymupdf_page_text

    class _PartialCMapPage:
        def get_text(self, mode="text", sort=True, flags=0):
            if mode == "text":
                return ""
            return {
                "blocks": [
                    {
                        "type": 0,
                        "lines": [
                            {
                                "spans": [
                                    {
                                        "text": "Chuy\ufffdn \ufffd\ufffdi s\ufffd",
                                        "font": "CustomSubset+CID",
                                        "size": 11.0,
                                        "bbox": [40.0, 50.0, 220.0, 62.0],
                                    }
                                ]
                            },
                            {
                                "spans": [
                                    {
                                        "text": "C\u00f4ng ty C\u1ed5 ph\u1ea7n FPT \u0111\u1ea9y m\u1ea1nh chuy\u1ec3n \u0111\u1ed5i s\u1ed1.",
                                        "font": "ArialMT",
                                        "size": 11.0,
                                        "bbox": [40.0, 70.0, 350.0, 82.0],
                                    }
                                ]
                            },
                        ],
                    }
                ]
            }

    partial_txt, _, partial_bad_cnt = _extract_pymupdf_page_text(_PartialCMapPage())
    assert partial_bad_cnt >= 1
    assert "Chuyn" not in partial_txt
    assert "\ufffd" not in partial_txt
    assert "Công ty Cổ phần FPT đẩy mạnh chuyển đổi số." in partial_txt

    # Real PyMuPDF PDF with mixed partial-CMap gibberish + valid Vietnamese line
    doc3 = pymupdf.open()
    p_mix = doc3.new_page(width=595, height=842)
    p_mix.insert_font(fontname="F0", fontfile=font_path)
    p_mix.insert_textbox(
        pymupdf.Rect(40, 40, 550, 780),
        (
            "Chuy\ufffdn \ufffd\ufffdi s\ufffd doanh nghi\ufffdp\n"
            "Công ty Cổ phần FPT triển khai hạ tầng điện toán đám mây."
        ),
        fontsize=11,
        fontname="F0",
    )
    partial_pdf = doc3.tobytes(deflate=True)
    doc3.close()
    partial_pages = extract_pages_from_pdf(partial_pdf, filename="PartialCMap.pdf")
    assert len(partial_pages) == 1
    assert "Chuyn" not in partial_pages[0]["clean_text"]
    assert "nghip" not in partial_pages[0]["clean_text"]
    assert "Công ty Cổ phần FPT triển khai hạ tầng điện toán đám mây." in partial_pages[0]["clean_text"]


def test_advisor_06_10_blank_and_unreadable_pdf_and_ocr_honesty():
    """
    Findings #6 & #10:
    - Valid blank PDF (pymupdf.open(); doc.new_page(); doc.tobytes()) with 0 source chars ->
      does NOT extract %PDF structure as text, marks is_readable is False / analysis_status == 'INSUFFICIENT_DATA',
      dti_ar_score is None, verified_count == 0, and does NOT assign 18 verified zeros with 95.35% confidence.
    - Normal text-layer PDF pages have is_ocr is False and ocr_confidence is None.
    """
    import os
    import pymupdf
    from backend import pdf_processor, rag_llm_engine

    # 1. Valid blank PDF with 0 characters
    doc_blank = pymupdf.open()
    doc_blank.new_page(width=595, height=842)
    blank_pdf_bytes = doc_blank.tobytes()
    doc_blank.close()

    blank_pages = pdf_processor.extract_pages_from_pdf(blank_pdf_bytes, filename="Blank_Report.pdf")
    assert len(blank_pages) == 1
    assert blank_pages[0]["clean_text"] == ""
    assert "%PDF" not in blank_pages[0]["clean_text"]
    assert blank_pages[0]["is_readable"] is False
    assert blank_pages[0]["readable"] is False
    assert blank_pages[0]["is_ocr"] is False
    assert blank_pages[0]["ocr_confidence"] is None

    blank_res = rag_llm_engine.analyze_report_pipeline(
        pages=blank_pages,
        metadata={"report_id": "BLANK_PDF_2024", "ticker": "BLK", "company_name": "Công ty PDF Trống", "industry_id": "CN", "fiscal_year": 2024},
        mode="local_builtin",
    )
    assert blank_res["report_metadata"]["analysis_status"] == "INSUFFICIENT_DATA"
    assert blank_res["report_metadata"]["is_readable"] is False
    assert blank_res["overall_evaluation"]["dti_ar_score"] is None
    assert blank_res["overall_evaluation"]["dti_ar_score_100"] is None
    assert blank_res["overall_evaluation"]["verified_count"] == 0
    assert blank_res["overall_evaluation"]["verified_fields_count"] == 0
    assert blank_res["overall_evaluation"]["report_reliability"] == 0.0
    assert blank_res["overall_evaluation"]["report_reliability_rate_percent"] == 0.0

    for item in blank_res["labeled_18_indicators"]:
        assert item["ai_score"] is None
        assert item["score_suggested"] is None
        assert item["status_flag"] == "INSUFFICIENT_DATA"
        assert item["expert_review_status"] == "PENDING"
        assert item["field_reliability_score"] == 0.0

    # 2. Normal text-layer PDF page has is_ocr is False and ocr_confidence is None
    font_path = next(
        (p for p in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf") if os.path.exists(p)),
        None,
    )
    assert font_path is not None
    doc_text = pymupdf.open()
    p_txt = doc_text.new_page(width=595, height=842)
    p_txt.insert_font(fontname="F0", fontfile=font_path)
    p_txt.insert_textbox(
        pymupdf.Rect(40, 40, 550, 780),
        "Báo cáo thường niên năm 2024: Doanh nghiệp đã triển khai hệ thống ERP SAP S/4HANA phục vụ 500 nhân viên.",
        fontsize=11,
        fontname="F0",
    )
    text_pdf_bytes = doc_text.tobytes(deflate=True)
    doc_text.close()

    text_pages = pdf_processor.extract_pages_from_pdf(text_pdf_bytes, filename="Normal_Text.pdf")
    assert len(text_pages) == 1
    assert text_pages[0]["is_readable"] is True
    assert text_pages[0]["is_ocr"] is False
    assert text_pages[0]["ocr_confidence"] is None


def test_phase1_multipage_scan_signature_gate_and_spaced_letters():
    import fitz  # type: ignore
    from backend.pdf_processor import _repair_spaced_vietnamese_letters, extract_pages_from_pdf
    from backend.rag_llm_engine import analyze_report_pipeline

    repaired = _repair_spaced_vietnamese_letters("Công ty tri ể n khai chuy ể n đ ổ i s ố ở Hà Nội năm 2025.")
    assert "triển khai" in repaired, f"Expected 'triển khai' in: {repaired}"
    assert "chuyển đổi số" in repaired, f"Expected 'chuyển đổi số' in: {repaired}"
    assert "ở Hà Nội" in repaired, f"Must preserve standalone Vietnamese words: {repaired}"

    # 12-page PDF with only Foxit CA digital signature stamp on Page 1 & blank/image pages 2-12
    doc_sig = fitz.open()
    p1 = doc_sig.new_page()
    p1.insert_text(
        (50, 100),
        "Digitally signed by NGAN HANG TMCP ABC\nSignature is valid\nVNPT-CA\nFoxit Reader\nSigned Date: 2025-03-20",
        fontsize=11,
    )
    for _ in range(11):
        doc_sig.new_page()
    sig_pdf_bytes = doc_sig.tobytes()
    doc_sig.close()

    sig_pages = extract_pages_from_pdf(sig_pdf_bytes, filename="vib_scan_sig.pdf")
    assert len(sig_pages) == 12
    assert sig_pages[0]["document_is_readable"] is False
    sig_res = analyze_report_pipeline(
        sig_pages,
        metadata={"report_id": "SIG_SCAN", "ticker": "SIG", "company_name": "Scan Sig", "industry_id": "NH", "fiscal_year": 2025},
    )
    assert sig_res["report_metadata"]["analysis_status"] == "INSUFFICIENT_DATA"
    assert sig_res["overall_evaluation"]["dti_ar_score_100"] is None

    # 12-page PDF with only 1 readable non-signature page (< 15% ratio)
    doc_low = fitz.open()
    pl1 = doc_low.new_page()
    pl1.insert_text(
        (50, 100),
        "Bao cao thuong nien ngan hang nam 2025. Ngan hang trien khai he thong ngan hang so cho khach hang.",
        fontsize=11,
    )
    for _ in range(11):
        doc_low.new_page()
    low_pdf_bytes = doc_low.tobytes()
    doc_low.close()

    low_pages = extract_pages_from_pdf(low_pdf_bytes, filename="lpb_partial.pdf")
    assert low_pages[0]["document_is_readable"] is False
    assert low_pages[0]["document_readability_reason"] == "LOW_READABLE_PAGE_COVERAGE_OCR_REQUIRED"


def test_phase1_docx_and_html_document_extraction():
    from docx import Document as DocxDoc  # type: ignore
    from backend.pdf_processor import extract_pages_from_document
    from backend.rag_llm_engine import analyze_report_pipeline

    d = DocxDoc()
    d.add_heading("BÁO CÁO CHUYỂN ĐỔI SỐ NĂM 2025", level=1)
    d.add_paragraph("Công ty đã triển khai hệ thống ERP SAP S/4HANA và chữ ký số E-Office cho 95% văn bản nội bộ.")
    tbl = d.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Chỉ tiêu số"
    tbl.cell(0, 1).text = "Kết quả 2025"
    tbl.cell(1, 0).text = "Giao dịch qua kênh số"
    tbl.cell(1, 1).text = "89% tổng giao dịch"
    buf = io.BytesIO()
    d.save(buf)
    docx_bytes = buf.getvalue()

    docx_pages = extract_pages_from_document(docx_bytes, filename="bctn_2025.docx")
    assert len(docx_pages) >= 1
    assert docx_pages[0]["readable"] is True
    assert docx_pages[0]["extraction_source"] == "DOCX_PARSER"
    combined_docx = "\n".join(p["clean_text"] for p in docx_pages)
    assert "SAP S/4HANA" in combined_docx and "89%" in combined_docx

    html_bytes = (
        "<!DOCTYPE html><html><head><script>console.log('noise')</script></head>"
        "<body><h1>Chiến lược Chuyển đổi số</h1>"
        "<p>Ngân hàng đã vận hành hạ tầng Hybrid Cloud và Data Warehouse đạt 99,9% uptime.</p>"
        "<table><tr><th>Hạng mục</th><th>Tỷ lệ</th></tr><tr><td>Kênh số</td><td>91%</td></tr></table>"
        "</body></html>"
    ).encode("utf-8")
    html_pages = extract_pages_from_document(html_bytes, filename="ir_report.html")
    assert len(html_pages) >= 1
    assert html_pages[0]["extraction_source"] == "HTML_PARSER"
    combined_html = "\n".join(p["clean_text"] for p in html_pages)
    assert "Hybrid Cloud" in combined_html and "console.log" not in combined_html

    res = analyze_report_pipeline(
        docx_pages,
        metadata={"report_id": "DOCX_TEST", "ticker": "DXT", "company_name": "DX Corp", "industry_id": "CN", "fiscal_year": 2025},
    )
    assert res["overall_evaluation"]["dti_ar_score_100"] is not None
    assert res["overall_evaluation"]["dti_ar_score_100"] > 0
