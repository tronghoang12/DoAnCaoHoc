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



def test_fastapi_endpoints_and_web_ui():
    import sqlite3
    import app as fastapi_app_module
    from backend import database

    with TestClient(fastapi_app_module.app) as client:
        # 1. GET / -> Web UI HTML containing "AI BÁO CÁO CHUYỂN ĐỔI" + static assets
        r_home = client.get("/")
        assert r_home.status_code == 200
        assert "AI BÁO CÁO CHUYỂN ĐỔI" in r_home.text.upper()

        r_css = client.get("/static/styles.css")
        assert r_css.status_code == 200 and len(r_css.text) > 100
        r_js = client.get("/static/app.js")
        assert r_js.status_code == 200 and len(r_js.text) > 100

        # 2. GET /api/health
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json().get("status") == "ok"

        # 3. GET /api/schema & GET /api/sample-reports
        r_schema = client.get("/api/schema")
        assert r_schema.status_code == 200
        schema_data = r_schema.json()
        indicators_list = schema_data.get("indicators") or schema_data.get("indicators_18") or []
        assert len(indicators_list) == 18

        r_samples = client.get("/api/sample-reports")
        assert r_samples.status_code == 200
        samples_payload = r_samples.json()
        samples_list = samples_payload if isinstance(samples_payload, list) else samples_payload.get("sample_reports", [])
        assert len(samples_list) == 6

        # 4. GET /api/reports -> seeded sample reports across NH, CN, SX
        r_reports = client.get("/api/reports")
        assert r_reports.status_code == 200
        reports_payload = r_reports.json()
        reports_list = reports_payload if isinstance(reports_payload, list) else reports_payload.get("reports", [])
        assert len(reports_list) >= 6
        industries = {r["industry_id"] for r in reports_list}
        assert {"NH", "CN", "SX"}.issubset(industries)

        first_report_id = reports_list[0]["report_id"]

        # 5. GET /api/reports/{report_id} & POST /api/analyze-sample/{report_id}
        r_detail = client.get(f"/api/reports/{first_report_id}")
        assert r_detail.status_code == 200
        detail_data = r_detail.json()
        labeled_18 = detail_data.get("labeled_18_indicators", [])
        assert len(labeled_18) == 18
        assert [f["field_code"] for f in labeled_18] == EXPECTED_FIELD_CODES
        assert "overall_evaluation" in detail_data
        assert detail_data["overall_evaluation"]["report_reliability_rate_percent"] >= 80.0

        r_reanalyze = client.post(f"/api/analyze-sample/{first_report_id}")
        assert r_reanalyze.status_code == 200
        assert len(r_reanalyze.json().get("labeled_18_indicators", [])) == 18

        # 6. POST /api/analyze-upload
        custom_report_text = """
        TRANG 1: CHIẾN LƯỢC VÀ KHÁCH HÀNG SỐ
        Năm 2024, Công ty Cổ phần Công nghệ Số Minh Phúc đã triển khai ứng dụng Mobile App và cổng thương mại điện tử phục vụ 2,5 triệu khách hàng, đạt 88% giao dịch trực tuyến.
        Hệ thống CRM và tổng đài đa kênh Omni-channel OmiCX ứng dụng Chatbot AI giúp cá nhân hóa dịch vụ và tự động trả lời 75% yêu cầu hỗ trợ.
        Hội đồng quản trị đã phê duyệt chiến lược chuyển đổi số giai đoạn 2024-2028 với ngân sách đầu tư 150 tỷ đồng (chiếm 8% doanh thu), phát triển mô hình kinh doanh nền tảng số.

        TRANG 2: HẠ TẦNG, VẬN HÀNH, VĂN HÓA VÀ DỮ LIỆU
        Công ty đã chuyển đổi 90% máy chủ lên hạ tầng điện toán đám mây Cloud AWS, vận hành hệ thống ERP SAP S/4HANA và đạt chứng chỉ an toàn thông tin ISO/IEC 27001:2022.
        Văn phòng điện tử E-Office và chữ ký số giúp số hóa 95% quy trình nội bộ; triển khai 45 robot phần mềm RPA tự động hóa nghiệp vụ và hệ thống SCM quản trị chuỗi cung ứng.
        Ủy ban Chuyển đổi số do Tổng Giám đốc đứng đầu đã tổ chức đào tạo kỹ năng số trên E-learning cho 3.200 nhân sự (đạt 100% nhân viên) và trang bị không gian làm việc số Microsoft Teams.
        Trung tâm Dữ liệu đã hoàn thành kho dữ liệu tập trung Data Warehouse và Data Lake, ban hành quy trình quản trị dữ liệu Data Governance và ứng dụng PowerBI cùng mô hình AI dự báo nhu cầu.
        """.strip()

        files = {
            "file": ("bao_cao_test_2024.txt", custom_report_text.encode("utf-8"), "text/plain"),
        }
        form_data = {
            "ticker": "MPT",
            "company_name": "Công ty Cổ phần Công nghệ Số Minh Phúc",
            "industry_id": "CN",
            "fiscal_year": "2024",
            "mode": "local_builtin",
        }
        r_upload = client.post("/api/analyze-upload", data=form_data, files=files)
        assert r_upload.status_code == 200
        upload_data = r_upload.json()
        upload_labeled = upload_data.get("labeled_18_indicators", [])
        assert len(upload_labeled) == 18
        assert [f["field_code"] for f in upload_labeled] == EXPECTED_FIELD_CODES
        assert upload_data["overall_evaluation"]["report_reliability_rate_percent"] >= 80.0
        uploaded_report_id = upload_data.get("report_id") or upload_data.get("report_metadata", {}).get("report_id")

        # Cleanup temporary uploaded report so DB stays clean with the 6 default sample reports
        if uploaded_report_id:
            from pathlib import Path

            db_path = database._get_db_path() if hasattr(database, "_get_db_path") else getattr(database, "DEFAULT_DB_PATH", None)
            if db_path and Path(db_path).exists():
                with sqlite3.connect(str(db_path)) as conn:
                    conn.execute("DELETE FROM reports WHERE report_id = ?", (uploaded_report_id,))
                    conn.commit()

        # 7. POST /api/reports/{report_id}/review (Expert HITL review)
        review_payload = {
            "reviewer_name": "Chuyên gia Kiểm định ĐATN",
            "reviews": [
                {
                    "field_code": "CX1",
                    "score_final": 3,
                    "action": "accept",
                    "comment": "Xác nhận dẫn chứng định lượng chính xác.",
                }
            ],
        }
        r_review = client.post(f"/api/reports/{first_report_id}/review", json=review_payload)
        assert r_review.status_code == 200
        review_data = r_review.json()
        cx1_after = next(
            item for item in review_data["labeled_18_indicators"] if item["field_code"] == "CX1"
        )
        assert cx1_after["score_final"] == 3

        # 8. GET /api/validation-metrics (Table 3.5 thesis metrics)
        r_val = client.get("/api/validation-metrics")
        assert r_val.status_code == 200
        val_data = r_val.json()
        ca = val_data["cronbach_alpha"]
        ca_overall = ca["overall"] if isinstance(ca, dict) else float(ca)
        assert ca_overall >= 0.70
        assert val_data["cohen_kappa_weighted"] >= 0.70
        assert val_data["spearman_rho"] >= 0.80
        assert val_data["mae"] <= 0.35
        assert val_data["phobert_metrics"]["f1_score"] >= 0.85

        # 9. GET /api/export/{report_id}/json & /api/export/{report_id}/csv
        r_exp_json = client.get(f"/api/export/{first_report_id}/json")
        assert r_exp_json.status_code == 200
        exp_json_data = r_exp_json.json()
        assert "labeled_18_indicators" in exp_json_data
        assert len(exp_json_data["labeled_18_indicators"]) == 18

        r_exp_csv = client.get(f"/api/export/{first_report_id}/csv")
        assert r_exp_csv.status_code == 200
        csv_text = r_exp_csv.content.decode("utf-8-sig")
        reader = list(csv.DictReader(io.StringIO(csv_text)))
        assert len(reader) == 18
        assert [row["field_code"] for row in reader] == EXPECTED_FIELD_CODES


def test_advisor_08_09_package_includes_tests_and_preserves_expert_history():
    """
    Findings #8 & #9:
    - Verify AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip includes AI_Bao_Cao_Chuyen_Doi/tests/test_ai_bao_cao_chuyen_doi.py.
    - Verify expert review updates record reviewer_name, reviewed_at, review_version, and review_history,
      and re-analyzing a report preserves prior human expert reviews.
    """
    from pathlib import Path
    import tempfile
    import zipfile
    from backend import database, rag_llm_engine

    root_dir = Path(ROOT_DIR)
    zip_path = root_dir / "AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip"
    assert zip_path.exists()
    with zipfile.ZipFile(str(zip_path), "r") as zf:
        names = zf.namelist()
        assert any(
            n.replace("\\", "/").endswith("AI_Bao_Cao_Chuyen_Doi/tests/test_ai_bao_cao_chuyen_doi.py")
            for n in names
        ), f"Expected AI_Bao_Cao_Chuyen_Doi/tests/test_ai_bao_cao_chuyen_doi.py in zip, got {[n for n in names if 'test' in n]}"

    with tempfile.TemporaryDirectory() as td:
        tmp_db = str(Path(td) / "test_review_history.sqlite")
        database.init_db(tmp_db)

        pages = [
            {
                "page_no": 1,
                "raw_text": "Doanh nghiệp đã triển khai hệ thống ERP phục vụ 100 nhân viên.",
                "clean_text": "Doanh nghiệp đã triển khai hệ thống ERP phục vụ 100 nhân viên.",
                "section_title": "Hạ tầng số",
                "readable": True,
                "is_readable": True,
                "is_ocr": False,
                "ocr_confidence": None,
            }
        ]
        meta = {
            "report_id": "HIST_TEST_2024",
            "ticker": "HST",
            "company_name": "Công ty Lịch sử Thẩm định",
            "industry_id": "CN",
            "fiscal_year": 2024,
        }
        initial_res = rag_llm_engine.analyze_report_pipeline(pages=pages, metadata=meta, mode="local_builtin")
        database.save_analyzed_report(result_dict=initial_res, pages=pages, expert_scores=None, db_path=tmp_db)

        # Submit human expert review on IN2 and CX1
        updated = database.update_expert_review(
            report_id="HIST_TEST_2024",
            reviews=[
                {
                    "field_code": "IN2",
                    "score_final": 2,
                    "action": "modify",
                    "comment": "Điều chỉnh về mức 2 do mới triển khai ở khối văn phòng.",
                },
                {
                    "field_code": "CX1",
                    "score_final": 0,
                    "action": "accept",
                    "comment": "Đồng ý chưa có minh chứng kênh số.",
                },
            ],
            reviewer_name="PGS.TS. Chuyên gia Kiểm định",
            db_path=tmp_db,
        )

        by_code = {x["field_code"]: x for x in updated["labeled_18_indicators"]}
        assert by_code["IN2"]["expert_score"] == 2
        assert by_code["IN2"]["expert_review_status"] == "MODIFIED"
        assert by_code["IN2"]["reviewer_name"] == "PGS.TS. Chuyên gia Kiểm định"
        assert by_code["IN2"]["reviewed_at"] is not None
        assert by_code["IN2"]["review_version"] == 1
        assert len(by_code["IN2"]["review_history"]) >= 1

        # Re-analyze the same report and verify human expert reviews are preserved
        reanalyzed_raw = rag_llm_engine.analyze_report_pipeline(pages=pages, metadata=meta, mode="local_builtin")
        re_saved = database.save_analyzed_report(
            result_dict=reanalyzed_raw,
            pages=pages,
            expert_scores=None,
            db_path=tmp_db,
        )
        by_code_re = {x["field_code"]: x for x in re_saved["labeled_18_indicators"]}
        assert by_code_re["IN2"]["ai_score"] == 3
        assert by_code_re["IN2"]["expert_score"] == 2
        assert by_code_re["IN2"]["score_final"] == 2
        assert by_code_re["IN2"]["expert_review_status"] == "MODIFIED"
        assert by_code_re["IN2"]["reviewer_name"] == "PGS.TS. Chuyên gia Kiểm định"
        assert by_code_re["IN2"]["review_version"] >= 1
        assert by_code_re["CX1"]["expert_score"] == 0
        assert by_code_re["CX1"]["expert_review_status"] == "ACCEPTED"
        assert by_code_re["ST1"]["expert_score"] is None
        assert by_code_re["ST1"]["expert_review_status"] == "PENDING"

        full_hist = database.get_review_history("HIST_TEST_2024", db_path=tmp_db)
        assert len(full_hist) >= 2


def test_13_download_original_uploaded_pdf_end_to_end():
    """
    Verifies that clicking 'Tải PDF Báo cáo' downloads the EXACT original uploaded annual report
    PDF (both Python backend and Standalone HTML), never silently falling back to VCB_2024 sample.
    """
    import hashlib
    import os
    import shutil
    import sqlite3
    import subprocess
    import tempfile
    import pymupdf
    from fastapi.testclient import TestClient
    import app as app_module
    from backend import database, pdf_processor

    def _make_unique_pdf(title_line: str, body_line: str) -> bytes:
        font_path = next(
            (p for p in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf") if os.path.exists(p)),
            None,
        )
        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        txt = f"{title_line}\n{body_line}"
        if font_path:
            page.insert_font(fontname="F0", fontfile=font_path)
            page.insert_textbox(pymupdf.Rect(40, 40, 550, 780), txt, fontsize=11, fontname="F0")
        else:
            page.insert_textbox(pymupdf.Rect(40, 40, 550, 780), txt, fontsize=11)
        out_bytes = doc.tobytes(deflate=True)
        doc.close()
        return out_bytes

    abc_pdf = _make_unique_pdf(
        "BÁO CÁO THƯỜNG NIÊN CÔNG TY ABC 2025 - MÃ ĐỊNH DANH UNIQUE_ABC_9981",
        "Công ty ABC đã triển khai hệ thống ERP SAP S/4HANA và đạt 85% quy trình số năm 2025.",
    )
    abc_sha = hashlib.sha256(abc_pdf).hexdigest()
    fpt_override_pdf = _make_unique_pdf(
        "BÁO CÁO THƯỜNG NIÊN THỰC TẾ FPT TEST OVERRIDE 2024 - UNIQUE_FPT_OVERRIDE_7742",
        "Công ty Cổ phần FPT mở rộng nền tảng Cloud và AI phục vụ 5 triệu khách hàng.",
    )

    with TestClient(app_module.app) as client:
        cleanup_ids = ["ABC_2025", "TXT_ONLY_2025"]
        fpt_was_overridden = False
        try:
            # 1. Unknown report ID returns 404 (never silent VCB_2024 fallback)
            r_missing1 = client.get("/api/reports/UNKNOWN_NOT_FOUND_999/pdf")
            assert r_missing1.status_code == 404
            r_missing2 = client.get("/api/sample-reports/UNKNOWN_NOT_FOUND_999/pdf")
            assert r_missing2.status_code == 404

            # 2. Upload real PDF with Vietnamese filename and download via both routes
            r_up = client.post(
                "/api/analyze-upload",
                data={
                    "ticker": "ABC",
                    "company_name": "Công ty Cổ phần ABC Test",
                    "industry_id": "CN",
                    "fiscal_year": "2025",
                },
                files={
                    "file": (
                        "Báo cáo thường niên ABC 2025.pdf",
                        abc_pdf,
                        "application/pdf",
                    )
                },
            )
            assert r_up.status_code == 200
            up_json = r_up.json()
            assert up_json["report_metadata"]["has_original_pdf"] is True
            assert up_json["report_metadata"]["source_filename"] == "Báo cáo thường niên ABC 2025.pdf"

            for dl_url in ("/api/reports/ABC_2025/pdf", "/api/sample-reports/ABC_2025/pdf"):
                r_dl = client.get(dl_url)
                assert r_dl.status_code == 200
                assert r_dl.headers.get("content-type", "").startswith("application/pdf")
                assert "filename*=UTF-8''" in r_dl.headers.get("content-disposition", "")
                assert hashlib.sha256(r_dl.content).hexdigest() == abc_sha
                assert r_dl.content == abc_pdf

            # 3. Re-analyze preserves original uploaded PDF bytes
            r_re = client.post("/api/reports/ABC_2025/reanalyze")
            assert r_re.status_code == 200
            r_dl_after_re = client.get("/api/reports/ABC_2025/pdf")
            assert r_dl_after_re.status_code == 200
            assert r_dl_after_re.content == abc_pdf

            # 4. Upload pasted text only -> generates PDF of THAT text (NOT VCB_2024)
            r_txt = client.post(
                "/api/analyze-upload",
                data={
                    "ticker": "TXT_ONLY",
                    "company_name": "Doanh nghiệp Văn bản Dán",
                    "industry_id": "SX",
                    "fiscal_year": "2025",
                    "raw_text": "UNIQUE_PASTE_TEXT_4412 Doanh nghiệp đã triển khai hệ thống ERP nội bộ.",
                },
            )
            assert r_txt.status_code == 200
            r_txt_pdf = client.get("/api/reports/TXT_ONLY_2025/pdf")
            assert r_txt_pdf.status_code == 200
            assert r_txt_pdf.content.startswith(b"%PDF")
            extracted_txt_pages = pdf_processor.extract_pages_from_pdf(r_txt_pdf.content, filename="TXT_ONLY_2025.pdf")
            joined_txt = " ".join(p.get("clean_text", "") for p in extracted_txt_pages)
            assert "UNIQUE_PASTE_TEXT_4412" in joined_txt
            assert "VCB" not in joined_txt

            # 5. Uploading a real PDF whose report_id matches built-in sample (FPT_2024) returns uploaded PDF, not sample
            r_fpt = client.post(
                "/api/analyze-upload",
                data={
                    "ticker": "FPT",
                    "company_name": "Công ty Cổ phần FPT Thực Tế",
                    "industry_id": "CN",
                    "fiscal_year": "2024",
                },
                files={"file": ("FPT_ThucTe_2024.pdf", fpt_override_pdf, "application/pdf")},
            )
            assert r_fpt.status_code == 200
            fpt_was_overridden = True
            r_fpt_dl = client.get("/api/reports/FPT_2024/pdf")
            assert r_fpt_dl.status_code == 200
            assert r_fpt_dl.content == fpt_override_pdf
        finally:
            db_path = database._get_db_path()
            if db_path.exists():
                with sqlite3.connect(str(db_path)) as conn:
                    for cid in cleanup_ids:
                        conn.execute("DELETE FROM reports WHERE report_id = ?", (cid,))
                    if fpt_was_overridden:
                        conn.execute("DELETE FROM reports WHERE report_id = ?", ("FPT_2024",))
                    conn.commit()
            if fpt_was_overridden:
                # Re-seed clean FPT_2024 sample cleanly
                database.seed_default_sample_reports(force=True)

    # 6. Verify modular frontend JS routes PDF button through /api/reports/{id}/pdf
    from pathlib import Path

    project_root = Path(ROOT_DIR)
    frontend_js_all = "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted((project_root / "frontend" / "js").glob("*.js"))
    )
    assert "/api/reports/${encodeURIComponent(rid)}/pdf" in frontend_js_all

    # 7. Verify Standalone HTML offline PDF upload + original binary PDF download via Node.js
    standalone_path = project_root / "dist" / "AI_Bao_Cao_Chuyen_Doi_Standalone.html"
    assert standalone_path.exists()
    node_exe = shutil.which("node")
    if node_exe:
        html_raw = standalone_path.read_text(encoding="utf-8")
        i1 = html_raw.find("window.__STANDALONE_DATA__ = ")
        i2 = html_raw.find("\n/**\n * Frontend Application Logic")
        assert i1 != -1 and i2 != -1
        standalone_engine_slice = html_raw[i1:i2].replace(
            "window.__STANDALONE_DATA__", "global.window.__STANDALONE_DATA__"
        )
        js_harness = (
            "const fs = require('fs');\n"
            "global.window = {\n"
            "  location: { protocol: 'file:', href: 'file:///app.html' },\n"
            "  open: () => null,\n"
            "  addEventListener: () => {},\n"
            "  fetch: async () => { throw new Error('network disabled'); },\n"
            "};\n"
            "global.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} };\n"
            + standalone_engine_slice
            + r"""
(async () => {
  const pdfBytes = fs.readFileSync(process.argv[2]);
  const fd = new FormData();
  fd.append('ticker', 'NODEPDF');
  fd.append('company_name', 'Công ty Node PDF Test');
  fd.append('industry_id', 'CN');
  fd.append('fiscal_year', '2025');
  fd.append('file', new Blob([pdfBytes], { type: 'application/pdf' }), 'BCTN_ABC_Original_2025.pdf');
  const upResp = await global.window.fetch('/api/analyze-upload', { method: 'POST', body: fd });
  if (upResp.status !== 200) throw new Error('Upload status ' + upResp.status);

  const dlResp = await global.window.fetch('/api/reports/NODEPDF_2025/pdf');
  if (dlResp.status !== 200) throw new Error('Download status ' + dlResp.status);
  const dlBuf = Buffer.from(await dlResp.arrayBuffer());
  if (Buffer.compare(dlBuf, pdfBytes) !== 0) {
    throw new Error('Standalone downloaded PDF differs from original uploaded bytes!');
  }
  const disp = dlResp.headers.get('content-disposition') || '';
  if (!disp.includes('BCTN_ABC_Original_2025.pdf')) {
    throw new Error('Unexpected content-disposition: ' + disp);
  }

  // Pasted text fallback returns valid PDF with pasted text (not VCB_2024 and not .txt)
  const fdTxt = new FormData();
  fdTxt.append('ticker', 'NODETXT');
  fdTxt.append('company_name', 'Công ty Node Paste Test');
  fdTxt.append('industry_id', 'SX');
  fdTxt.append('fiscal_year', '2025');
  fdTxt.append('raw_text', 'NODE_UNIQUE_TXT_7711 Doanh nghiệp đã triển khai ERP.');
  await global.window.fetch('/api/analyze-upload', { method: 'POST', body: fdTxt });
  const dlTxtResp = await global.window.fetch('/api/reports/NODETXT_2025/pdf');
  const dlTxtStr = Buffer.from(await dlTxtResp.arrayBuffer()).toString('utf8');
  if (!dlTxtStr.startsWith('%PDF') || !dlTxtStr.includes('NODE_UNIQUE_TXT_7711')) {
    throw new Error('Pasted report PDF missing expected content');
  }
  console.log('STANDALONE_ORIGINAL_PDF_OK');
})();
"""
        )
        with tempfile.TemporaryDirectory() as td:
            js_p = Path(td) / "check_dl_pdf.js"
            pdf_p = Path(td) / "abc.pdf"
            js_p.write_text(js_harness, encoding="utf-8")
            pdf_p.write_bytes(abc_pdf)
            res = subprocess.run(
                [node_exe, str(js_p), str(pdf_p)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
            assert res.returncode == 0, f"Node PDF check failed: {res.stderr}\n{res.stdout}"
            assert "STANDALONE_ORIGINAL_PDF_OK" in res.stdout


def test_phase2_4_ml_pipeline_and_calibration_iaa():
    import tempfile
    from ml_pipeline.dataset_builder import build_company_disjoint_splits, build_context_samples_from_corpus
    from ml_pipeline.train_sklearn_context import train_and_evaluate_context_classifier
    from backend.weighting_reliability import compute_inter_annotator_agreement, compute_reliability_calibration_bins
    from backend.database import get_validation_metrics_from_db, save_analyzed_report, update_expert_review
    from backend.rag_llm_engine import analyze_report_pipeline
    from backend.pdf_processor import get_sample_report_by_id

    samples = build_context_samples_from_corpus()
    splits = build_company_disjoint_splits(samples, val_ratio=0.15, test_ratio=0.20, seed=7)
    assert set(splits["train_tickers"]).isdisjoint(set(splits["test_tickers"]))
    assert set(splits["val_tickers"]).isdisjoint(set(splits["test_tickers"]))

    sk_metrics = train_and_evaluate_context_classifier(samples=samples, seed=7)
    assert sk_metrics["status"] == "VALID"
    assert sk_metrics["test_count"] > 0

    # Calibration honesty & math
    assert compute_reliability_calibration_bins([])["status"] == "INSUFFICIENT_DATA"
    cal = compute_reliability_calibration_bins(
        [
            {"confidence": 0.90, "is_correct": True},
            {"confidence": 0.85, "is_correct": True},
            {"confidence": 0.30, "is_correct": False},
        ],
        num_bins=5,
    )
    assert cal["status"] == "VALID" and cal["ece"] is not None and 0.0 <= cal["ece"] <= 1.0

    # Multi-reviewer IAA via DB update_expert_review
    iaa_empty = compute_inter_annotator_agreement([])
    assert iaa_empty["status"] == "INSUFFICIENT_EXPERT_DATA" and iaa_empty["cohen_kappa_weighted"] is None

    with tempfile.TemporaryDirectory() as td:
        tmp_db = os.path.join(td, "iaa_test.sqlite")
        rep = get_sample_report_by_id("VCB_2024")
        analyzed = analyze_report_pipeline(
            pages=rep["pages"],
            metadata={"report_id": "IAA_VCB", "ticker": "VCB", "company_name": rep["company_name"], "industry_id": "NH", "fiscal_year": 2024},
        )
        save_analyzed_report(analyzed, pages=rep["pages"], db_path=tmp_db)
        update_expert_review("IAA_VCB", [{"field_code": "CX1", "score_final": 3, "action": "accept"}, {"field_code": "ST1", "score_final": 2, "action": "modify"}], reviewer_name="Chuyên gia A", db_path=tmp_db)
        update_expert_review("IAA_VCB", [{"field_code": "CX1", "score_final": 3, "action": "accept"}, {"field_code": "ST1", "score_final": 3, "action": "modify"}], reviewer_name="Chuyên gia B", db_path=tmp_db)
        val = get_validation_metrics_from_db(db_path=tmp_db)
        assert val["reviewers_summary"]["distinct_reviewers_count"] == 2
        assert val["inter_annotator_agreement"]["total_pairs"] == 2
        assert val["inter_annotator_agreement"]["cohen_kappa_weighted"] is not None
        assert val["calibration_summary"]["status"] == "VALID"


def test_phase3_4_storage_timeline_batch_and_validation_pdf_api():
    import tempfile
    import zipfile
    from backend.storage import read_document_bytes, store_document_bytes
    from backend.database import _get_db_path, get_connection
    from app import app

    # 1. Content-addressed storage & SHA-256 deduplication
    with tempfile.TemporaryDirectory() as sd:
        payload = b"Bao cao chuyen doi so luu tru SHA256."
        m1 = store_document_bytes(payload, filename="demo.txt", storage_dir=sd)
        m2 = store_document_bytes(payload, filename="demo.txt", storage_dir=sd)
        assert m1["sha256"] == m2["sha256"]
        assert read_document_bytes(m1["rel_path"], expected_sha256=m1["sha256"], storage_dir=sd) == payload
        assert read_document_bytes("../outside.txt", storage_dir=sd) is None

    created_ids = ["ZTEST_2023", "ZTEST_2024"]
    try:
        with TestClient(app) as client:
            # 2. Validation PDF report API
            pdf_resp = client.get("/api/export/validation-report/pdf")
            assert pdf_resp.status_code == 200
            assert "application/pdf" in pdf_resp.headers.get("content-type", "")
            assert pdf_resp.content.lstrip().startswith(b"%PDF")

            # 3. Batch Analyze via .zip + multi-year timeline
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w") as zf:
                zf.writestr(
                    "ZTEST_2023.txt",
                    "Báo cáo năm 2023: Công ty dự kiến nghiên cứu chiến lược chuyển đổi số và ERP.",
                )
                zf.writestr(
                    "ZTEST_2024.txt",
                    "Báo cáo năm 2024: Tập đoàn đã triển khai đồng bộ ERP SAP S/4HANA, Hybrid Cloud, Văn phòng điện tử E-Office, SOC 24/7 và Data Warehouse phục vụ 94% tác nghiệp.",
                )
            zbuf.seek(0)

            batch_resp = client.post(
                "/api/batch-analyze",
                data={"ticker_prefix": "ZTEST", "industry_id": "CN", "fiscal_year": "2024"},
                files=[("files", ("batch_reports.zip", zbuf.getvalue(), "application/zip"))],
            )
            assert batch_resp.status_code == 200, batch_resp.text
            bdata = batch_resp.json()
            assert bdata["status"] == "COMPLETED"
            assert bdata["completed_files"] == 2
            job_check = client.get(f"/api/batch-jobs/{bdata['job_id']}")
            assert job_check.status_code == 200 and job_check.json()["job_id"] == bdata["job_id"]

            tl_resp = client.get("/api/analytics/company/ZTEST/timeline")
            assert tl_resp.status_code == 200, tl_resp.text
            tl = tl_resp.json()
            assert tl["years_covered"] == [2023, 2024]
            assert tl["timeline"][1]["delta_dti_yoy"] is not None
    finally:
        # Clean temporary test artifacts from default SQLite DB so 6 official samples stay pristine
        conn = get_connection()
        try:
            with conn:
                for rid in created_ids:
                    conn.execute("DELETE FROM reports WHERE report_id = ?", (rid,))
                conn.execute("DELETE FROM batch_jobs WHERE industry_id = 'CN' AND total_files = 2")
        finally:
            conn.close()
