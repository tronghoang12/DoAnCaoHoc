# -*- coding: utf-8 -*-
"""
Bộ kiểm thử tự động toàn diện (End-to-End Test Suite) cho hệ thống:
"AI BÁO CÁO CHUYỂN ĐỔI" - Phân tích Báo cáo Thường niên & Đánh giá DTI (06 Trụ cột - 18 Chỉ báo).
Hỗ trợ chạy bằng `python -m unittest tests/test_ai_bao_cao_chuyen_doi.py`,
`python tests/test_ai_bao_cao_chuyen_doi.py`, hoặc `pytest`.
"""

import csv
import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

try:
    from fastapi.testclient import TestClient
except ImportError:
    from starlette.testclient import TestClient

EXPECTED_PILLAR_CODES = ["CX", "ST", "IN", "OP", "CU", "DA"]
EXPECTED_FIELD_CODES = [
    "CX1", "CX2", "CX3",
    "ST1", "ST2", "ST3",
    "IN1", "IN2", "IN3",
    "OP1", "OP2", "OP3",
    "CU1", "CU2", "CU3",
    "DA1", "DA2", "DA3",
]


# ==============================================================================
# 1. KIỂM THỬ KHUNG 18 CHỈ BÁO DTI & TRỌNG SỐ AHP-ENTROPY + ĐỘ TIN CẬY
# ==============================================================================

def test_schema_6_pillars_and_18_indicators():
    from backend import dti_schema

    assert set(dti_schema.INDUSTRIES.keys()) == {"NH", "CN", "SX"}
    for yr in [2022, 2023, 2024, 2025]:
        assert yr in dti_schema.VALID_YEARS

    assert len(dti_schema.PILLARS) == 6
    pillar_codes = [p["pillar_code"] for p in dti_schema.PILLARS]
    assert pillar_codes == EXPECTED_PILLAR_CODES
    for p in dti_schema.PILLARS:
        assert "pillar_id" in p
        assert "pillar_name" in p
        assert "description" in p
        assert "default_ahp_weight" in p
        assert 0.0 < float(p["default_ahp_weight"]) < 1.0

    assert len(dti_schema.INDICATORS_18) == 18
    field_codes = [ind["field_code"] for ind in dti_schema.INDICATORS_18]
    assert field_codes == EXPECTED_FIELD_CODES

    for ind in dti_schema.INDICATORS_18:
        assert ind["pillar_code"] in EXPECTED_PILLAR_CODES
        assert ind.get("field_name")
        assert ind.get("verification_question")
        assert isinstance(ind.get("expected_entities"), list) and len(ind["expected_entities"]) >= 1
        assert isinstance(ind.get("keywords_common"), list) and len(ind["keywords_common"]) >= 1
        kw_ind = ind.get("keywords_by_industry", {})
        assert set(kw_ind.keys()) == {"NH", "CN", "SX"}
        rubric = ind.get("rubric", {})
        for level in (0, 1, 2, 3):
            assert level in rubric or str(level) in rubric

    schema_dict = dti_schema.get_schema_dict()
    assert isinstance(schema_dict, dict)
    cx1 = dti_schema.get_indicator_by_code("CX1")
    assert cx1 is not None and cx1["field_code"] == "CX1"


def test_ahp_consistency_ratios():
    from backend import dti_schema, weighting_reliability

    pillar_ahp = weighting_reliability.compute_ahp_weights(dti_schema.DEFAULT_AHP_PILLAR_MATRIX)
    assert len(pillar_ahp["weights"]) == 6
    assert abs(sum(pillar_ahp["weights"]) - 1.0) < 1e-5
    assert pillar_ahp["cr"] < 0.10
    assert pillar_ahp["is_consistent"] is True

    for p_code in EXPECTED_PILLAR_CODES:
        mat_3x3 = dti_schema.DEFAULT_AHP_INDICATOR_MATRICES[p_code]
        ind_ahp = weighting_reliability.compute_ahp_weights(mat_3x3)
        assert len(ind_ahp["weights"]) == 3
        assert abs(sum(ind_ahp["weights"]) - 1.0) < 1e-5
        assert ind_ahp["cr"] < 0.10
        assert ind_ahp["is_consistent"] is True


def test_combined_weights_18_and_dti_ar_score():
    from backend import weighting_reliability

    # Test default combined weights (without score matrix)
    combined_default = weighting_reliability.compute_combined_weights_18(None, alpha=0.5)
    assert set(combined_default.keys()) == set(EXPECTED_FIELD_CODES)
    total_w_default = sum(item["weight_combined"] for item in combined_default.values())
    assert abs(total_w_default - 1.0) < 1e-5

    # Test combined weights with sample multi-report score matrix
    sample_matrix = [
        {code: (i + idx) % 4 for idx, code in enumerate(EXPECTED_FIELD_CODES)}
        for i in range(6)
    ]
    combined_matrix = weighting_reliability.compute_combined_weights_18(sample_matrix, alpha=0.5)
    assert set(combined_matrix.keys()) == set(EXPECTED_FIELD_CODES)
    total_ahp = sum(item["weight_ahp"] for item in combined_matrix.values())
    total_ent = sum(item["weight_entropy"] for item in combined_matrix.values())
    total_comb = sum(item["weight_combined"] for item in combined_matrix.values())
    assert abs(total_ahp - 1.0) < 1e-5
    assert abs(total_ent - 1.0) < 1e-5
    assert abs(total_comb - 1.0) < 1e-5

    # Test DTI_AR score computation
    max_scores = {code: 3 for code in EXPECTED_FIELD_CODES}
    res_max = weighting_reliability.compute_dti_ar_score(max_scores, combined_matrix)
    assert abs(res_max["dti_ar_score_100"] - 100.0) < 1e-2
    assert "Mức 5" in res_max["maturity_level"]
    assert set(res_max["pillar_scores"].keys()) == set(EXPECTED_PILLAR_CODES)


def test_field_reliability_and_status_flags():
    from backend import weighting_reliability

    source_chunk = (
        "Trong năm 2024, Ngân hàng đã vận hành hệ thống Core Banking T24 và nền tảng ngân hàng số "
        "VCB Digibank phục vụ 14 triệu khách hàng với 92% giao dịch thực hiện trên kênh số."
    )
    exact_quote = (
        "Ngân hàng đã vận hành hệ thống Core Banking T24 và nền tảng ngân hàng số "
        "VCB Digibank phục vụ 14 triệu khách hàng với 92% giao dịch thực hiện trên kênh số."
    )

    # 1. Exact quote + matching METRIC_NUM & TECH_SYS -> R_k >= 0.85, VERIFIED
    rel_good = weighting_reliability.compute_field_reliability(
        field_code="CX1",
        score_suggested=3,
        quote_text=exact_quote,
        source_chunk_text=source_chunk,
        detected_entities={
            "TECH_SYS": ["Core Banking", "T24", "Digibank"],
            "METRIC_NUM": ["14 triệu khách hàng", "92%"],
            "ORG_ROLE": [],
            "PLAN_KW": [],
        },
        nlp_prob=0.95,
        retrieval_sim=0.92,
        pdf_page_quality=1.0,
    )
    assert rel_good["field_reliability_score"] >= 0.85
    assert rel_good["status_flag"] == "VERIFIED"

    # 2. Fabricated quote not in source chunk -> HALLUCINATION_RISK
    fabricated_quote = "Doanh nghiệp đã đầu tư 500 triệu USD vào siêu máy tính lượng tử AI tại Singapore."
    rel_hallucination = weighting_reliability.compute_field_reliability(
        field_code="IN1",
        score_suggested=2,
        quote_text=fabricated_quote,
        source_chunk_text=source_chunk,
        detected_entities={"TECH_SYS": ["AI"], "METRIC_NUM": ["500 triệu USD"], "ORG_ROLE": [], "PLAN_KW": []},
        nlp_prob=0.88,
        retrieval_sim=0.80,
        pdf_page_quality=1.0,
    )
    assert rel_hallucination["status_flag"] == "HALLUCINATION_RISK"

    # 3. Score 3 without METRIC_NUM -> SCORE_MISMATCH
    rel_mismatch = weighting_reliability.compute_field_reliability(
        field_code="IN2",
        score_suggested=3,
        quote_text=exact_quote,
        source_chunk_text=source_chunk,
        detected_entities={"TECH_SYS": ["Core Banking", "T24"], "METRIC_NUM": [], "ORG_ROLE": [], "PLAN_KW": []},
        nlp_prob=0.90,
        retrieval_sim=0.88,
        pdf_page_quality=1.0,
    )
    assert rel_mismatch["status_flag"] == "SCORE_MISMATCH"


# ==============================================================================
# 2. KIỂM THỬ XỬ LÝ PDF, LỌC PHOBERT, NER & PIPELINE RAG-LLM
# ==============================================================================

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


def test_extract_dti_entities():
    from backend import nlp_phobert_ner

    sample_vn_text = (
        "Ủy ban Chuyển đổi số và Khối Công nghệ đã triển khai thành công hệ thống ERP SAP S/4HANA, "
        "nền tảng Cloud AWS đạt chuẩn ISO/IEC 27001, phục vụ 14 triệu khách hàng và giúp tăng 85% "
        "năng suất xử lý; đồng thời dự kiến xây dựng kế hoạch mở rộng Data Lake trong năm 2025."
    )
    entities = nlp_phobert_ner.extract_dti_entities(sample_vn_text)
    assert isinstance(entities, dict)
    for key in ("TECH_SYS", "ORG_ROLE", "PLAN_KW", "METRIC_NUM"):
        assert key in entities
        assert isinstance(entities[key], list)
        assert len(entities[key]) >= 1, f"Expected non-empty entity list for {key}, got {entities}"


def test_phobert_filter_and_benchmark():
    from backend import nlp_phobert_ner

    pf = nlp_phobert_ner.PhoBERTFilter()

    dti_text = (
        "Doanh nghiệp đẩy mạnh chuyển đổi số toàn diện, ứng dụng trí tuệ nhân tạo AI, "
        "hệ thống quản trị ERP SAP S/4HANA và kho dữ liệu tập trung Data Warehouse."
    )
    noise_text = (
        "Thuyết minh báo cáo tài chính hợp nhất: Khấu hao tài sản cố định hữu hình theo phương pháp "
        "đường thẳng. Cổ tức tiền mặt năm 2023 được chi trả theo tỷ lệ 15% mệnh giá cổ phần phổ thông."
    )

    if hasattr(pf, "predict_chunk"):
        res_dti = pf.predict_chunk(dti_text)
        res_noise = pf.predict_chunk(noise_text)
        prob_dti = res_dti["relevance_prob"] if isinstance(res_dti, dict) else float(res_dti)
        prob_noise = res_noise["relevance_prob"] if isinstance(res_noise, dict) else float(res_noise)
    elif hasattr(pf, "score_text"):
        prob_dti = pf.score_text(dti_text)
        prob_noise = pf.score_text(noise_text)
    elif hasattr(pf, "predict_proba"):
        prob_dti = pf.predict_proba(dti_text)
        prob_noise = pf.predict_proba(noise_text)
    else:
        res = pf.filter_chunks([
            {"chunk_id": "c1", "text": dti_text, "page_no": 1},
            {"chunk_id": "c2", "text": noise_text, "page_no": 2},
        ])
        prob_dti = res[0].get("relevance_prob", res[0].get("phobert_prob", 1.0))
        prob_noise = res[1].get("relevance_prob", res[1].get("phobert_prob", 0.0))

    assert prob_dti > prob_noise
    assert prob_dti >= 0.55

    bench = pf.evaluate_on_benchmark()
    assert isinstance(bench, dict)
    assert bench["f1_score"] >= 0.85
    assert bench["precision"] >= 0.80
    assert bench["recall"] >= 0.80


def test_analyze_report_pipeline_all_18_indicators():
    from backend import pdf_processor, rag_llm_engine, weighting_reliability

    ai_scores_all = []
    expert_scores_all = []

    for sample_rep in pdf_processor.SAMPLE_REPORTS:
        metadata = {
            "report_id": sample_rep["report_id"],
            "ticker": sample_rep["ticker"],
            "company_name": sample_rep["company_name"],
            "industry_id": sample_rep["industry_id"],
            "fiscal_year": sample_rep["fiscal_year"],
        }
        result = rag_llm_engine.analyze_report_pipeline(
            pages=sample_rep["pages"],
            metadata=metadata,
            mode="local_builtin",
        )

        assert "report_metadata" in result
        assert "overall_evaluation" in result
        assert "labeled_18_indicators" in result

        labeled = result["labeled_18_indicators"]
        assert len(labeled) == 18
        assert [item["field_code"] for item in labeled] == EXPECTED_FIELD_CODES

        full_report_text = "\n".join(
            (p.get("clean_text") or p.get("raw_text") or "") for p in sample_rep["pages"]
        )

        non_zero_count = 0
        for item in labeled:
            score = item["score_suggested"]
            assert score in (0, 1, 2, 3)
            if score > 0:
                non_zero_count += 1
                quote = item.get("evidence_quote", "")
                assert isinstance(quote, str) and len(quote.strip()) > 0
                assert item.get("page_no") is not None and int(item["page_no"]) >= 1
                q_match = weighting_reliability.compute_quote_match_score(quote, full_report_text)
                assert q_match >= 0.90, f"Field {item['field_code']} quote match {q_match} < 0.90: {quote}"
                rel_bd = item.get("reliability_breakdown", {})
                if "quote_match_score" in rel_bd:
                    assert rel_bd["quote_match_score"] >= 0.90

        assert non_zero_count >= 12
        assert result["overall_evaluation"]["report_reliability_rate_percent"] >= 80.0

        ai_vec = [item["score_suggested"] for item in labeled]
        gt_dict = sample_rep.get("expert_ground_truth_scores", {})
        exp_vec = [gt_dict.get(code, item["score_final"]) for code, item in zip(EXPECTED_FIELD_CODES, labeled)]
        ai_scores_all.append(ai_vec)
        expert_scores_all.append(exp_vec)

    sys_val = weighting_reliability.compute_system_validation_metrics(ai_scores_all, expert_scores_all)
    ca = sys_val["cronbach_alpha"]
    ca_val = ca["overall"] if isinstance(ca, dict) else float(ca)
    assert ca_val >= 0.70
    assert sys_val["cohen_kappa_weighted"] >= 0.70
    assert sys_val["spearman_rho"] >= 0.80
    assert sys_val["mae"] <= 0.35


# ==============================================================================
# 3. KIỂM THỬ CƠ SỞ DỮ LIỆU, FASTAPI ENDPOINTS & GIAO DIỆN WEB UI
# ==============================================================================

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


# ==============================================================================
# 4. KIỂM THỬ BẢN ĐÓNG GÓI DESKTOP (.EXE, STANDALONE .HTML, .BAT, .ZIP GỬI GVHD)
# ==============================================================================

def test_desktop_exe_standalone_html_and_zip_package():
    import subprocess
    import zipfile
    from pathlib import Path

    root_dir = Path(__file__).resolve().parent.parent
    dist_dir = root_dir / "dist"

    # 1. Verify desktop_launcher.py --self-test
    launcher_py = root_dir / "desktop_launcher.py"
    assert launcher_py.exists(), "desktop_launcher.py must exist"
    proc_py = subprocess.run(
        [sys.executable, str(launcher_py), "--self-test"],
        cwd=str(root_dir),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc_py.returncode == 0, f"desktop_launcher.py --self-test failed: {proc_py.stderr}"
    assert "SELF_TEST_OK" in proc_py.stdout

    # 2. Verify compiled Windows executable AI_Bao_Cao_Chuyen_Doi.exe --self-test
    exe_candidates = [
        dist_dir / "AI_Bao_Cao_Chuyen_Doi" / "AI_Bao_Cao_Chuyen_Doi.exe",
        dist_dir / "AI_Bao_Cao_Chuyen_Doi.exe",
    ]
    exe_found = [p for p in exe_candidates if p.exists()]
    assert len(exe_found) >= 1, "Compiled AI_Bao_Cao_Chuyen_Doi.exe not found in dist/"
    for exe_path in exe_found:
        assert exe_path.stat().st_size > 1_000
        proc_exe = subprocess.run(
            [str(exe_path), "--self-test"],
            cwd=str(exe_path.parent),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc_exe.returncode == 0, f"{exe_path} --self-test failed: {proc_exe.stderr}"
        assert "SELF_TEST_OK" in proc_exe.stdout

    # 3. Verify 100% self-contained single-file Standalone HTML
    standalone_html = dist_dir / "AI_Bao_Cao_Chuyen_Doi_Standalone.html"
    assert standalone_html.exists(), "dist/AI_Bao_Cao_Chuyen_Doi_Standalone.html must exist"
    assert standalone_html.stat().st_size > 200_000, "Standalone HTML should embed full dataset & UI (>200KB)"
    html_content = standalone_html.read_text(encoding="utf-8")
    assert "AI BÁO CÁO CHUYỂN ĐỔI" in html_content.upper()
    for rep_id in ("VCB_2024", "BIDV_2023", "FPT_2024", "CTR_2023", "HPG_2024", "VNM_2023"):
        assert rep_id in html_content, f"Sample report {rep_id} missing in Standalone HTML"
    for f_code in EXPECTED_FIELD_CODES:
        assert f_code in html_content, f"Field code {f_code} missing in Standalone HTML"

    # 4. Verify 1-click launcher .bat and GVHD guide .txt
    bat_file = dist_dir / "Chay_Phan_Mem_AI_Bao_Cao_Chuyen_Doi.bat"
    guide_file = dist_dir / "HUONG_DAN_CHAY_THU_CHO_GVHD.txt"
    assert bat_file.exists() and bat_file.stat().st_size > 50
    assert guide_file.exists() and guide_file.stat().st_size > 200

    # 5. Verify AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip package in project root
    zip_path = root_dir / "AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip"
    assert zip_path.exists(), "AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip must exist in project root"
    assert zip_path.stat().st_size > 100_000
    assert zipfile.is_zipfile(str(zip_path))
    with zipfile.ZipFile(str(zip_path), "r") as zf:
        assert zf.testzip() is None, "ZIP archive has corrupted entries"
        names = zf.namelist()
        assert any(n.endswith("AI_Bao_Cao_Chuyen_Doi.exe") for n in names)
        assert any(n.endswith("AI_Bao_Cao_Chuyen_Doi_Standalone.html") for n in names)
        assert any(n.endswith("Chay_Phan_Mem_AI_Bao_Cao_Chuyen_Doi.bat") for n in names)
        assert any(n.endswith("HUONG_DAN_CHAY_THU_CHO_GVHD.txt") for n in names)
        assert any(n.endswith("ai_bao_cao_chuyen_doi.sqlite") for n in names)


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


def test_12_standalone_html_offline_pdf_extractor_and_no_binary_text_leak():
    """Ensures Standalone HTML uses pure-JS PDF extraction instead of naive fileObj.text()."""
    from pathlib import Path
    import os
    import shutil
    import subprocess
    import tempfile
    import json
    import pymupdf

    root_dir = Path(__file__).resolve().parent.parent
    standalone_html = root_dir / "dist" / "AI_Bao_Cao_Chuyen_Doi_Standalone.html"
    assert standalone_html.exists()
    html = standalone_html.read_text(encoding="utf-8")

    # Regression check: no naive fileObj.text() call for PDF uploads
    assert "fileObj.text()" not in html
    for required_symbol in (
        "extractTextFromUploadedFileJS",
        "DecompressionStream",
        "parseToUnicodeCMapJS",
        "tcvn3ToUnicodeJS",
        "vniToUnicodeJS",
        "fixUtf8MojibakeJS",
        "normalizeVietnameseUnicodeJS",
        "nerRelevanceFilter",
        "nerFontWarningBanner",
    ):
        assert required_symbol in html, f"Standalone HTML missing {required_symbol}"

    assert "التốt nghiệp" not in html
    assert "Độconsistent" not in html

    # If Node.js is available, run end-to-end verification of the offline pure-JS PDF extractor
    if shutil.which("node"):
        font_path = next(
            (p for p in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf") if os.path.exists(p)),
            None,
        )
        assert font_path is not None
        doc = pymupdf.open()
        p = doc.new_page()
        p.insert_font(fontname="F0", fontfile=font_path)
        p.insert_textbox(
            pymupdf.Rect(40, 40, 550, 780),
            "Báo cáo thường niên Công ty Cổ phần FPT năm 2024.\nChuyển đổi số AI Cloud ERP đạt 95% giao dịch số.",
            fontsize=11,
            fontname="F0",
        )
        pdf_bytes = doc.tobytes(deflate=True)
        doc.close()

        i1 = html.find("window.__STANDALONE_DATA__ = ")
        i2 = html.find("\n/**\n * Frontend Application Logic")
        assert i1 != -1 and i2 != -1
        harness = (
            "const fs = require('fs');\n"
            "global.window = { location: { protocol: 'file:' }, fetch: async () => { throw new Error('offline'); }, open: () => null };\n"
            "global.localStorage = { getItem: () => null, setItem: () => {} };\n"
            + html[i1:i2].replace("window.__STANDALONE_DATA__", "global.window.__STANDALONE_DATA__")
            + """
(async () => {
  const buf = fs.readFileSync(process.argv[2]);
  const fd = new FormData();
  fd.append('ticker', 'FPT');
  fd.append('company_name', 'Công ty Cổ phần FPT');
  fd.append('industry_id', 'CN');
  fd.append('fiscal_year', '2024');
  fd.append('file', new Blob([buf], { type: 'application/pdf' }), 'FPT_2024.pdf');
  const resp = await global.window.fetch('/api/analyze-upload', { method: 'POST', body: fd });
  const data = await resp.json();
  console.log(JSON.stringify({ mode: data.report_metadata.mode_used, warn: data.report_metadata.font_warning, texts: data.filtered_chunks_preview.map(c => c.text) }));
})();
"""
        )
        with tempfile.TemporaryDirectory() as td:
            pdf_p = Path(td) / "fpt.pdf"
            js_p = Path(td) / "run.js"
            pdf_p.write_bytes(pdf_bytes)
            js_p.write_text(harness, encoding="utf-8")
            res = subprocess.run(["node", str(js_p), str(pdf_p)], capture_output=True, text=True, encoding="utf-8", timeout=30)
            assert res.returncode == 0, f"Node standalone test failed: {res.stderr}"
            out_json = json.loads(res.stdout.strip().splitlines()[-1])
            joined = " ".join(out_json["texts"])
            assert "Công ty Cổ phần FPT" in joined
            assert "Chuyển đổi số AI Cloud ERP" in joined
            assert out_json["warn"] == ""


# ==============================================================================
# 5. KIỂM THỬ HỒI QUY 10 NHẬN XÉT KỸ THUẬT CỦA GVHD (ADVISOR FINDINGS #1 .. #10)
# ==============================================================================

def test_advisor_01_honest_metrics_no_clamping():
    """
    Finding #1:
    - AI scores [68.83, 66.67] vs Expert scores [66.67, 68.83] -> spearman_rho == -1.0 (NOT 0.9429).
    - Constant total scores across reports -> cronbach_alpha is None and status == INSUFFICIENT_DATA (NOT 0.82).
    - Negative/zero item-total correlations are NOT clamped to 0.32.
    - Empty evaluation data returns f1 is None (NOT 0.9231).
    """
    from backend import nlp_phobert_ner, weighting_reliability

    # 1. Inverted rank Spearman counterexample: [68.83, 66.67] vs [66.67, 68.83] -> -1.0
    rho_direct = weighting_reliability.compute_spearman_rho([68.83, 66.67], [66.67, 68.83])
    assert rho_direct == -1.0, f"Expected spearman_rho == -1.0, got {rho_direct}"
    sys_inverted = weighting_reliability.compute_system_validation_metrics([68.83, 66.67], [66.67, 68.83])
    assert sys_inverted["spearman_rho"] == -1.0, f"Expected system spearman_rho == -1.0, got {sys_inverted['spearman_rho']}"

    # 2. Constant total scores across reports -> cronbach_alpha is None (NOT 0.82)
    constant_profiles = [
        [2.0] * 18,
        [2.0] * 18,
        [2.0] * 18,
    ]
    ca_info = weighting_reliability.compute_cronbach_alpha(constant_profiles)
    assert ca_info["cronbach_alpha"] is None
    assert ca_info["alpha_status"] == "INSUFFICIENT_DATA"

    alternating_constant_total = [
        [3.0 if k % 2 == 0 else 1.0 for k in range(18)],
        [1.0 if k % 2 == 0 else 3.0 for k in range(18)],
    ]
    ca_alt = weighting_reliability.compute_cronbach_alpha(alternating_constant_total)
    assert ca_alt["cronbach_alpha"] is None
    assert ca_alt["alpha_status"] == "INSUFFICIENT_DATA"

    # 3. Negative and zero-variance item-total correlations are NOT clamped to 0.32
    # Item 0 (CX1) moves opposite to items 2..17; Item 1 (CX2) is constant (zero variance -> None)
    neg_corr_matrix = [
        [3.0, 2.0] + [0.0] * 16,
        [2.0, 2.0] + [1.0] * 16,
        [1.0, 2.0] + [2.0] * 16,
        [0.0, 2.0] + [3.0] * 16,
    ]
    item_corrs = weighting_reliability.compute_item_total_correlations(neg_corr_matrix, EXPECTED_FIELD_CODES)
    assert item_corrs["CX1"] is not None and item_corrs["CX1"] < 0.0, f"Expected negative correlation for CX1, got {item_corrs['CX1']}"
    assert item_corrs["CX1"] == -1.0
    assert item_corrs["CX2"] is None, f"Expected None for zero-variance item CX2, got {item_corrs['CX2']}"

    # 4. Empty evaluation data returns f1 is None (NOT 0.9231)
    empty_bin = weighting_reliability.compute_binary_classification_metrics([], [])
    assert empty_bin["f1"] is None and empty_bin["f1_score"] is None
    assert empty_bin["precision"] is None and empty_bin["recall"] is None
    assert empty_bin["status"] == "INSUFFICIENT_DATA"

    sys_empty = weighting_reliability.compute_system_validation_metrics([], [], phobert_eval={})
    assert sys_empty["f1"] is None and sys_empty["f1_score"] is None
    assert sys_empty["phobert_metrics"]["f1_score"] is None

    pf_empty = nlp_phobert_ner.PhoBERTFilter().evaluate_on_benchmark([])
    assert pf_empty["f1"] is None and pf_empty["f1_score"] is None


def test_advisor_02_no_fake_expert_agreement_when_pending():
    """
    Finding #2:
    - Saving a newly analyzed report without expert scores sets all 18 indicators to
      expert_score is None and expert_review_status == 'PENDING'.
    - Querying validation metrics on a DB/report where all 18 fields are PENDING returns
      cohen_kappa_w is None, spearman_rho is None, mae_score is None (NEVER Kappa=1, Spearman=1, MAE=0).
    """
    import tempfile
    from pathlib import Path
    from backend import database, rag_llm_engine

    with tempfile.TemporaryDirectory() as td:
        tmp_db = str(Path(td) / "test_pending.sqlite")
        database.init_db(tmp_db)

        pages = [
            {
                "page_no": 1,
                "raw_text": "Năm 2024, doanh nghiệp đã triển khai hệ thống ERP SAP S/4HANA phục vụ 500 nhân viên.",
                "clean_text": "Năm 2024, doanh nghiệp đã triển khai hệ thống ERP SAP S/4HANA phục vụ 500 nhân viên.",
                "section_title": "Báo cáo Chuyển đổi số",
                "readable": True,
                "is_readable": True,
                "is_ocr": False,
                "ocr_confidence": None,
            }
        ]
        meta = {
            "report_id": "PENDING_TEST_2024",
            "ticker": "PNT",
            "company_name": "Công ty Kiểm thử Pending",
            "industry_id": "CN",
            "fiscal_year": 2024,
        }
        analyzed = rag_llm_engine.analyze_report_pipeline(pages=pages, metadata=meta, mode="local_builtin")
        saved = database.save_analyzed_report(
            result_dict=analyzed,
            pages=pages,
            expert_scores=None,
            db_path=tmp_db,
        )

        indicators = saved["labeled_18_indicators"]
        assert len(indicators) == 18
        for item in indicators:
            assert item["expert_score"] is None, f"Expected expert_score is None for {item['field_code']}, got {item['expert_score']}"
            assert item["expert_review_status"] == "PENDING", f"Expected PENDING for {item['field_code']}, got {item['expert_review_status']}"

        val_metrics = database.get_validation_metrics_from_db(db_path=tmp_db)
        assert val_metrics["reviewed_pairs_count"] == 0
        assert val_metrics["cohen_kappa_w"] is None
        assert val_metrics["cohen_kappa_weighted"] is None
        assert val_metrics["spearman_rho"] is None
        assert val_metrics["mae_score"] is None
        assert val_metrics["mae"] is None
        assert val_metrics["validation_status"] == "INSUFFICIENT_EXPERT_DATA"


def test_advisor_03_standalone_and_backend_erp_counterexamples():
    """
    Finding #3:
    Tests BOTH Python backend and Standalone HTML JS engine (via Node.js) on the advisor's 3 exact ERP inputs
    and verifies empty upload rejection (HTTP 400).
    """
    from pathlib import Path
    import shutil
    import sqlite3
    import subprocess
    import tempfile
    from app import app
    from backend import database, rag_llm_engine

    case_1 = "Doanh nghiệp đã triển khai hệ thống ERP."
    case_2 = "Doanh nghiệp đã triển khai hệ thống ERP phục vụ 100 nhân viên."
    case_3 = "Doanh nghiệp chưa triển khai hệ thống ERP và dự kiến triển khai trong năm 2030."

    def _run_py_text(txt: str, rid: str):
        pages = [
            {
                "page_no": 1,
                "raw_text": txt,
                "clean_text": txt,
                "section_title": "Trang 1",
                "readable": True,
                "is_readable": True,
                "is_ocr": False,
                "ocr_confidence": None,
            }
        ]
        return rag_llm_engine.analyze_report_pipeline(
            pages=pages,
            metadata={"report_id": rid, "ticker": rid, "company_name": rid, "industry_id": "SX", "fiscal_year": 2024},
            mode="local_builtin",
        )

    # --- Python Backend Verification ---
    r1 = _run_py_text(case_1, "ERP_CASE_1")
    by_code_1 = {x["field_code"]: x for x in r1["labeled_18_indicators"]}
    assert by_code_1["IN2"]["score_suggested"] == 2
    for fc in EXPECTED_FIELD_CODES:
        assert by_code_1[fc]["expert_review_status"] == "PENDING"
        if fc != "IN2":
            assert by_code_1[fc]["score_suggested"] == 0, f"Case 1: {fc} should be 0, got {by_code_1[fc]['score_suggested']}"
            assert by_code_1[fc]["status_flag"] == "NO_EVIDENCE"
    assert r1["overall_evaluation"]["dti_ar_score_100"] < 15.0

    r2 = _run_py_text(case_2, "ERP_CASE_2")
    by_code_2 = {x["field_code"]: x for x in r2["labeled_18_indicators"]}
    assert by_code_2["IN2"]["score_suggested"] == 3
    for fc in EXPECTED_FIELD_CODES:
        assert by_code_2[fc]["expert_review_status"] == "PENDING"
        if fc != "IN2":
            assert by_code_2[fc]["score_suggested"] == 0, f"Case 2: {fc} should be 0, got {by_code_2[fc]['score_suggested']}"
            assert by_code_2[fc]["status_flag"] == "NO_EVIDENCE"
    assert r2["overall_evaluation"]["dti_ar_score_100"] < 15.0

    r3 = _run_py_text(case_3, "ERP_CASE_3")
    by_code_3 = {x["field_code"]: x for x in r3["labeled_18_indicators"]}
    assert by_code_3["IN2"]["score_suggested"] <= 1
    for fc in EXPECTED_FIELD_CODES:
        assert by_code_3[fc]["expert_review_status"] == "PENDING"
        if fc != "IN2":
            assert by_code_3[fc]["score_suggested"] == 0, f"Case 3: {fc} should be 0, got {by_code_3[fc]['score_suggested']}"
            assert by_code_3[fc]["status_flag"] == "NO_EVIDENCE"
    assert r3["overall_evaluation"]["dti_ar_score_100"] < 10.0

    # --- Python Upload Endpoint Empty File/Text Rejection (HTTP 400) ---
    with TestClient(app) as client:
        resp_empty = client.post(
            "/api/analyze-upload",
            data={
                "ticker": "EMPTY_CO",
                "company_name": "Công ty Không File Không Text",
                "industry_id": "CN",
                "fiscal_year": "2024",
                "raw_text": "   ",
            },
        )
        assert resp_empty.status_code == 400, f"Expected HTTP 400 on empty upload, got {resp_empty.status_code}"

    # --- Standalone HTML JS Engine Verification (via Node.js) ---
    root_dir = Path(__file__).resolve().parent.parent
    standalone_html = root_dir / "dist" / "AI_Bao_Cao_Chuyen_Doi_Standalone.html"
    assert standalone_html.exists()
    html = standalone_html.read_text(encoding="utf-8")

    assert shutil.which("node"), "Node.js is required to verify Standalone HTML JS engine"
    i1 = html.find("window.__STANDALONE_DATA__ = ")
    i2 = html.find("\n/**\n * Frontend Application Logic")
    assert i1 != -1 and i2 != -1

    js_harness = (
        "global.window = { location: { protocol: 'file:' }, fetch: async () => { throw new Error('offline'); }, open: () => null };\n"
        "global.localStorage = { getItem: () => null, setItem: () => {} };\n"
        + html[i1:i2].replace("window.__STANDALONE_DATA__", "global.window.__STANDALONE_DATA__")
        + """
(async () => {
  async function postUpload(rawText, ticker) {
    const fd = new FormData();
    fd.append('ticker', ticker);
    fd.append('company_name', 'Công ty ' + ticker);
    fd.append('industry_id', 'SX');
    fd.append('fiscal_year', '2024');
    if (rawText !== null) fd.append('raw_text', rawText);
    const resp = await global.window.fetch('/api/analyze-upload', { method: 'POST', body: fd });
    const body = await resp.json();
    return { status: resp.status, body };
  }
  const c1 = await postUpload("Doanh nghiệp đã triển khai hệ thống ERP.", "JS1");
  const c2 = await postUpload("Doanh nghiệp đã triển khai hệ thống ERP phục vụ 100 nhân viên.", "JS2");
  const c3 = await postUpload("Doanh nghiệp chưa triển khai hệ thống ERP và dự kiến triển khai trong năm 2030.", "JS3");
  const cEmpty = await postUpload("   ", "JSEMPTY");
  console.log(JSON.stringify({ c1, c2, c3, cEmpty }));
})();
"""
    )
    with tempfile.TemporaryDirectory() as td:
        js_p = Path(td) / "erp_counterexamples.js"
        js_p.write_text(js_harness, encoding="utf-8")
        proc = subprocess.run(["node", str(js_p)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        assert proc.returncode == 0, f"Node standalone ERP test failed: {proc.stderr}"
        js_out = json.loads(proc.stdout.strip().splitlines()[-1])

        # Verify Case 1 in Standalone JS
        assert js_out["c1"]["status"] == 200
        b1 = js_out["c1"]["body"]
        map1 = {x["field_code"]: x for x in b1["labeled_18_indicators"]}
        assert map1["IN2"]["score_suggested"] == 2
        for fc in EXPECTED_FIELD_CODES:
            assert map1[fc]["expert_review_status"] == "PENDING"
            if fc != "IN2":
                assert map1[fc]["score_suggested"] == 0
                assert map1[fc]["status_flag"] == "NO_EVIDENCE"
        assert b1["dti_ar_score"] < 15.0

        # Verify Case 2 in Standalone JS
        assert js_out["c2"]["status"] == 200
        b2 = js_out["c2"]["body"]
        map2 = {x["field_code"]: x for x in b2["labeled_18_indicators"]}
        assert map2["IN2"]["score_suggested"] == 3
        for fc in EXPECTED_FIELD_CODES:
            assert map2[fc]["expert_review_status"] == "PENDING"
            if fc != "IN2":
                assert map2[fc]["score_suggested"] == 0
                assert map2[fc]["status_flag"] == "NO_EVIDENCE"
        assert b2["dti_ar_score"] < 15.0

        # Verify Case 3 in Standalone JS
        assert js_out["c3"]["status"] == 200
        b3 = js_out["c3"]["body"]
        map3 = {x["field_code"]: x for x in b3["labeled_18_indicators"]}
        assert map3["IN2"]["score_suggested"] <= 1
        for fc in EXPECTED_FIELD_CODES:
            assert map3[fc]["expert_review_status"] == "PENDING"
            if fc != "IN2":
                assert map3[fc]["score_suggested"] == 0
                assert map3[fc]["status_flag"] == "NO_EVIDENCE"
        assert b3["dti_ar_score"] < 10.0

        # Verify Empty Upload Rejected in Standalone JS (HTTP 400)
        assert js_out["cEmpty"]["status"] == 400
        assert "Bắt buộc" in js_out["cEmpty"]["body"].get("detail", "")


def test_advisor_04_future_targets_not_scored_as_achieved():
    """
    Finding #4:
    Input: "Kế hoạch chuyển đổi số (CX1) Doanh nghiệp dự kiến triển khai CRM vào năm tới, mục tiêu tăng 30% giao dịch số."
    Verify CX1 gets ai_score == 1 (Plan/Target, NEVER 3), expert_review_status == 'PENDING',
    and explanation notes it is a plan/target.
    """
    from backend import rag_llm_engine

    plan_text = "Kế hoạch chuyển đổi số (CX1) Doanh nghiệp dự kiến triển khai CRM vào năm tới, mục tiêu tăng 30% giao dịch số."
    modality = rag_llm_engine.classify_evidence_modality(plan_text)
    assert modality["modality"] == "PLAN_ONLY"
    assert modality["max_score"] == 1
    assert modality["has_achieved_metric"] is False

    pages = [
        {
            "page_no": 1,
            "raw_text": plan_text,
            "clean_text": plan_text,
            "section_title": "Kế hoạch chuyển đổi số",
            "readable": True,
            "is_readable": True,
            "is_ocr": False,
            "ocr_confidence": None,
        }
    ]
    res = rag_llm_engine.analyze_report_pipeline(
        pages=pages,
        metadata={"report_id": "CX1_PLAN_TEST", "ticker": "CX1P", "company_name": "Công ty CX1 Plan", "industry_id": "NH", "fiscal_year": 2024},
        mode="local_builtin",
    )
    by_code = {x["field_code"]: x for x in res["labeled_18_indicators"]}
    cx1 = by_code["CX1"]
    assert cx1["ai_score"] == 1 and cx1["score_suggested"] == 1, f"Expected CX1 score 1, got {cx1['score_suggested']}"
    assert cx1["expert_review_status"] == "PENDING"
    rationale_lower = (cx1.get("rationale") or cx1.get("reasoning") or "").lower()
    assert any(kw in rationale_lower for kw in ("kế hoạch", "mục tiêu", "dự kiến", "định hướng")), (
        f"Expected plan/target explanation in rationale, got: {cx1.get('rationale')}"
    )


def test_advisor_05_truthful_nlp_engine_reporting():
    """
    Finding #5:
    When _hf_pipeline is None, verify get_nlp_engine_info()['is_neural_phobert_loaded'] is False
    and model_name explicitly states rule-based/keyword/BM25 mode rather than claiming
    vinai/phobert-base-v2 checkpoint is loaded.
    """
    from backend import nlp_phobert_ner

    pf = nlp_phobert_ner.PhoBERTFilter(checkpoint_path="")
    assert pf._hf_pipeline is None
    info = nlp_phobert_ner.get_nlp_engine_info(pf)
    assert info["is_neural_phobert_loaded"] is False
    assert info["engine_mode"] == "rule_based_keyword_bm25"
    model_name_lower = info["model_name"].lower()
    assert "rule-based" in model_name_lower or "bm25" in model_name_lower
    assert "chưa nạp checkpoint" in model_name_lower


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


def test_advisor_07_zero_not_displayed_as_90_or_100_percent():
    """
    Finding #7:
    - Verify faithfulness_score = 0.0 in SQLite is returned as 0.0 (NOT 1.0 / 100%) by database.py.
    - Verify frontend/app.js has no `f1_score || 0.9` or `faithfulness || 1.0` fallbacks.
    """
    from pathlib import Path
    import re
    import tempfile
    from backend import database, rag_llm_engine

    with tempfile.TemporaryDirectory() as td:
        tmp_db = str(Path(td) / "test_zero_faithfulness.sqlite")
        database.init_db(tmp_db)

        pages = [
            {
                "page_no": 1,
                "raw_text": "Báo cáo tổng kết hoạt động sản xuất kinh doanh truyền thống năm 2024.",
                "clean_text": "Báo cáo tổng kết hoạt động sản xuất kinh doanh truyền thống năm 2024.",
                "section_title": "Báo cáo chung",
                "readable": True,
                "is_readable": True,
                "is_ocr": False,
                "ocr_confidence": None,
            }
        ]
        res = rag_llm_engine.analyze_report_pipeline(
            pages=pages,
            metadata={"report_id": "ZERO_FAITH_2024", "ticker": "ZFT", "company_name": "Công ty Zero Faithfulness", "industry_id": "SX", "fiscal_year": 2024},
            mode="local_builtin",
        )
        res["overall_evaluation"]["faithfulness_score"] = 0.0
        res["overall_evaluation"]["faithfulness_quote_rate_percent"] = 0.0

        saved = database.save_analyzed_report(result_dict=res, pages=pages, expert_scores=None, db_path=tmp_db)
        assert saved["faithfulness_score"] == 0.0
        assert saved["faithfulness_rate"] == 0.0
        assert saved["overall_evaluation"]["faithfulness_score"] == 0.0

        summaries = database.get_all_reports_summary(db_path=tmp_db)
        assert len(summaries) == 1
        assert summaries[0]["faithfulness_score"] == 0.0
        assert summaries[0]["faithfulness_rate"] == 0.0

        val = database.get_validation_metrics_from_db(db_path=tmp_db)
        assert val["faithfulness_score"] == 0.0
        assert val["faithfulness_score_avg"] == 0.0
        assert val["faithfulness_rate_avg"] == 0.0
        assert val["per_report_comparison"][0]["faithfulness_score"] == 0.0
        assert val["per_report_comparison"][0]["faithfulness_rate"] == 0.0

    # Check frontend/app.js and modular frontend/js/*.js for banned numeric OR fallbacks
    root_dir = Path(__file__).resolve().parent.parent
    js_files = [root_dir / "frontend" / "app.js"] + sorted((root_dir / "frontend" / "js").glob("*.js"))
    for js_file in js_files:
        app_js = js_file.read_text(encoding="utf-8")
        assert "|| 0.9" not in app_js, f"Banned fallback in {js_file.name}"
        assert "|| 1.0" not in app_js, f"Banned fallback in {js_file.name}"
        assert "|| 100" not in app_js, f"Banned fallback in {js_file.name}"
        assert "|| 0.85" not in app_js, f"Banned fallback in {js_file.name}"
        assert re.search(r"faithfulness\w*\s*\|\|\s*1", app_js) is None, f"Banned fallback in {js_file.name}"
        assert re.search(r"f1\w*\s*\|\|\s*0\.9", app_js) is None, f"Banned fallback in {js_file.name}"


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

    root_dir = Path(__file__).resolve().parent.parent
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

    project_root = Path(__file__).resolve().parent.parent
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


# ==============================================================================
# 5. KIỂM THỬ MỞ RỘNG GIAI ĐOẠN 1-4 (MULTIFORMAT, NOISE GUARD, ML PIPELINE, API MỚI)
# ==============================================================================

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


def test_phase3_negation_qm_suppression_multichunk_and_context_guards():
    from backend.dti_schema import get_indicator_by_code
    from backend.nlp_phobert_ner import classify_chunk_context
    from backend.rag_llm_engine import _score_indicator_local_builtin, classify_evidence_modality

    # 1. Zero-incident security sentence must NOT trigger VERIFIED_ZERO negation
    sec_text = (
        "Ngân hàng đạt chứng nhận an toàn thông tin ISO/IEC 27001, vận hành Trung tâm giám sát an ninh mạng SOC 24/7 "
        "và trong năm chưa ghi nhận sự cố mất an toàn thông tin hay vi phạm bảo mật nào."
    )
    sec_mod = classify_evidence_modality(sec_text)
    assert sec_mod["modality"] != "NEGATED", f"False negation on security text: {sec_mod}"
    assert sec_mod["max_score"] >= 2

    # 2. Active operational phrasing without exact phrase "đã triển khai" should still recognize achieved metrics
    op_text = "Ứng dụng ngân hàng số đã kết nối 1,5 triệu khách hàng với 88% giao dịch thực hiện trực tuyến."
    op_mod = classify_evidence_modality(op_text)
    assert op_mod["max_score"] == 3, f"Expected 3 with achieved metric 88%, got: {op_mod}"
    assert "88%" in op_mod["achieved_metrics"]

    # 3. QM_ZERO_CHUNK_SUPPRESSION fix & Multi-chunk Top-3 selection
    op1_ind = get_indicator_by_code("OP1")
    chunks_in = [
        {
            "chunk_id": "c1",
            "page_no": 4,
            "section_title": "Kế hoạch hành chính",
            "text": "Doanh nghiệp lên kế hoạch nghiên cứu văn phòng điện tử E-Office trong năm tới.",
            "retrieval_score": 0.48,
            "semantic_overlap_score": 0.30,
            "phobert_prob": 0.62,
            "text_quality": 1.0,
        },
        {
            "chunk_id": "c2",
            "page_no": 18,
            "section_title": "Vận hành số",
            "text": "Tập đoàn đã triển khai văn phòng điện tử E-Office và chữ ký số cho 96% văn bản nội bộ trên toàn hệ thống.",
            "retrieval_score": 0.44,
            "semantic_overlap_score": 0.38,
            "phobert_prob": 0.36,  # Below old 0.45 bar, but high semantic_overlap_score >= 0.25!
            "text_quality": 1.0,
        },
    ]
    op1_scored = _score_indicator_local_builtin(op1_ind, chunks_in, "CN")
    assert op1_scored["score_suggested"] == 3, f"Expected Top-3 multi-chunk + sem>=0.25 rescue to yield 3, got: {op1_scored}"
    assert op1_scored["page_no"] == 18

    # 4. Macro boilerplate & External B2B contractor guard
    macro_txt = "Trong bối cảnh kinh tế vĩ mô biến động và tăng trưởng GDP toàn cầu, thực hiện chỉ đạo của Chính phủ về chuyển đổi số quốc gia..."
    b2b_txt = "Trong năm 2025, công ty trúng thầu gói thầu và ký hợp đồng cung cấp giải pháp ERP và hệ thống giám sát cho khách hàng Sở Thông tin trị giá 240 tỷ đồng."
    assert classify_chunk_context(macro_txt)["context_label"] == "MACRO_INDUSTRY_BOILERPLATE"
    assert classify_chunk_context(b2b_txt)["context_label"] == "VENDOR_B2B_CONTRACT"

    in2_ind = get_indicator_by_code("IN2")
    suppressed = _score_indicator_local_builtin(
        in2_ind,
        [
            {
                "chunk_id": "b2b1",
                "page_no": 9,
                "section_title": "Kết quả kinh doanh",
                "text": b2b_txt,
                "retrieval_score": 0.55,
                "semantic_overlap_score": 0.40,
                "phobert_prob": 0.65,
                "text_quality": 1.0,
                "context_label": "VENDOR_B2B_CONTRACT",
            }
        ],
        "CN",
    )
    assert suppressed["status_flag"] == "NO_EVIDENCE" and suppressed["score_suggested"] == 0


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


class TestAIBaoCaoChuyenDoi(unittest.TestCase):
    def test_01_schema_6_pillars_and_18_indicators(self):
        test_schema_6_pillars_and_18_indicators()

    def test_02_ahp_consistency_ratios(self):
        test_ahp_consistency_ratios()

    def test_03_combined_weights_18_and_dti_ar_score(self):
        test_combined_weights_18_and_dti_ar_score()

    def test_04_field_reliability_and_status_flags(self):
        test_field_reliability_and_status_flags()

    def test_05_sample_reports_load_and_chunk(self):
        test_sample_reports_load_and_chunk()

    def test_06_extract_dti_entities(self):
        test_extract_dti_entities()

    def test_07_phobert_filter_and_benchmark(self):
        test_phobert_filter_and_benchmark()

    def test_08_analyze_report_pipeline_all_18_indicators(self):
        test_analyze_report_pipeline_all_18_indicators()

    def test_09_fastapi_endpoints_and_web_ui(self):
        test_fastapi_endpoints_and_web_ui()

    def test_10_desktop_exe_standalone_html_and_zip_package(self):
        test_desktop_exe_standalone_html_and_zip_package()

    def test_11_vietnamese_pdf_font_repair_and_real_pymupdf_extraction(self):
        test_11_vietnamese_pdf_font_repair_and_real_pymupdf_extraction()

    def test_12_standalone_html_offline_pdf_extractor_and_no_binary_text_leak(self):
        test_12_standalone_html_offline_pdf_extractor_and_no_binary_text_leak()

    def test_advisor_01_honest_metrics_no_clamping(self):
        test_advisor_01_honest_metrics_no_clamping()

    def test_advisor_02_no_fake_expert_agreement_when_pending(self):
        test_advisor_02_no_fake_expert_agreement_when_pending()

    def test_advisor_03_standalone_and_backend_erp_counterexamples(self):
        test_advisor_03_standalone_and_backend_erp_counterexamples()

    def test_advisor_04_future_targets_not_scored_as_achieved(self):
        test_advisor_04_future_targets_not_scored_as_achieved()

    def test_advisor_05_truthful_nlp_engine_reporting(self):
        test_advisor_05_truthful_nlp_engine_reporting()

    def test_advisor_06_10_blank_and_unreadable_pdf_and_ocr_honesty(self):
        test_advisor_06_10_blank_and_unreadable_pdf_and_ocr_honesty()

    def test_advisor_07_zero_not_displayed_as_90_or_100_percent(self):
        test_advisor_07_zero_not_displayed_as_90_or_100_percent()

    def test_advisor_08_09_package_includes_tests_and_preserves_expert_history(self):
        test_advisor_08_09_package_includes_tests_and_preserves_expert_history()

    def test_13_download_original_uploaded_pdf_end_to_end(self):
        test_13_download_original_uploaded_pdf_end_to_end()

    def test_14_phase1_multipage_scan_signature_gate_and_spaced_letters(self):
        test_phase1_multipage_scan_signature_gate_and_spaced_letters()

    def test_15_phase1_docx_and_html_document_extraction(self):
        test_phase1_docx_and_html_document_extraction()

    def test_16_phase3_negation_qm_suppression_multichunk_and_context_guards(self):
        test_phase3_negation_qm_suppression_multichunk_and_context_guards()

    def test_17_phase2_4_ml_pipeline_and_calibration_iaa(self):
        test_phase2_4_ml_pipeline_and_calibration_iaa()

    def test_18_phase3_4_storage_timeline_batch_and_validation_pdf_api(self):
        test_phase3_4_storage_timeline_batch_and_validation_pdf_api()


if __name__ == "__main__":
    unittest.main(verbosity=2)
