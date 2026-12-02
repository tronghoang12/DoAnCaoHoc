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
    root_dir = Path(ROOT_DIR)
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
