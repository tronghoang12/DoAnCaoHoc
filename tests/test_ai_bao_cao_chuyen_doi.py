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

    # (e) Scanned / empty binary PDF never leaks %PDF stream bytes
    empty_pdf_bytes = (
        b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\nstartxref\n0\n%%EOF"
    )
    scanned_pages = extract_pages_from_pdf(empty_pdf_bytes, filename="FPT_Scan_2024.pdf")
    assert len(scanned_pages) == 1
    assert "%PDF" not in scanned_pages[0]["clean_text"]
    assert scanned_pages[0]["is_ocr"] is True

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
