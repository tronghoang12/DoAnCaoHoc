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
    root_dir = Path(ROOT_DIR)
    js_files = [root_dir / "frontend" / "app.js"] + sorted((root_dir / "frontend" / "js").glob("*.js"))
    for js_file in js_files:
        app_js = js_file.read_text(encoding="utf-8")
        assert "|| 0.9" not in app_js, f"Banned fallback in {js_file.name}"
        assert "|| 1.0" not in app_js, f"Banned fallback in {js_file.name}"
        assert "|| 100" not in app_js, f"Banned fallback in {js_file.name}"
        assert "|| 0.85" not in app_js, f"Banned fallback in {js_file.name}"
        assert re.search(r"faithfulness\w*\s*\|\|\s*1", app_js) is None, f"Banned fallback in {js_file.name}"
        assert re.search(r"f1\w*\s*\|\|\s*0\.9", app_js) is None, f"Banned fallback in {js_file.name}"
