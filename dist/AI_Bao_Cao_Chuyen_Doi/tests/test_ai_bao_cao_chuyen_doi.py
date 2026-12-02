# -*- coding: utf-8 -*-
"""
Bộ kiểm thử tự động toàn diện (End-to-End Test Suite) cho hệ thống:
"AI BÁO CÁO CHUYỂN ĐỔI" - Phân tích Báo cáo Thường niên & Đánh giá DTI (06 Trụ cột - 18 Chỉ báo).
Các ca kiểm thử được chia theo mô-đun chức năng trong `tests/cases/`.
Hỗ trợ chạy bằng `python -m unittest tests/test_ai_bao_cao_chuyen_doi.py`,
`python tests/test_ai_bao_cao_chuyen_doi.py`, hoặc `pytest`.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from tests.cases import EXPECTED_FIELD_CODES, EXPECTED_PILLAR_CODES  # noqa: F401
from tests.cases.api_storage_ml_cases import (
    test_13_download_original_uploaded_pdf_end_to_end,
    test_advisor_08_09_package_includes_tests_and_preserves_expert_history,
    test_fastapi_endpoints_and_web_ui,
    test_phase2_4_ml_pipeline_and_calibration_iaa,
    test_phase3_4_storage_timeline_batch_and_validation_pdf_api,
)
from tests.cases.document_ocr_cases import (
    test_11_vietnamese_pdf_font_repair_and_real_pymupdf_extraction,
    test_advisor_06_10_blank_and_unreadable_pdf_and_ocr_honesty,
    test_phase1_docx_and_html_document_extraction,
    test_phase1_multipage_scan_signature_gate_and_spaced_letters,
    test_sample_reports_load_and_chunk,
)
from tests.cases.nlp_rag_cases import (
    test_advisor_03_standalone_and_backend_erp_counterexamples,
    test_advisor_04_future_targets_not_scored_as_achieved,
    test_advisor_05_truthful_nlp_engine_reporting,
    test_analyze_report_pipeline_all_18_indicators,
    test_extract_dti_entities,
    test_phase3_negation_qm_suppression_multichunk_and_context_guards,
    test_phobert_filter_and_benchmark,
)
from tests.cases.packaging_standalone_cases import (
    test_12_standalone_html_offline_pdf_extractor_and_no_binary_text_leak,
    test_desktop_exe_standalone_html_and_zip_package,
)
from tests.cases.schema_metrics_cases import (
    test_advisor_01_honest_metrics_no_clamping,
    test_advisor_02_no_fake_expert_agreement_when_pending,
    test_advisor_07_zero_not_displayed_as_90_or_100_percent,
    test_ahp_consistency_ratios,
    test_combined_weights_18_and_dti_ar_score,
    test_field_reliability_and_status_flags,
    test_schema_6_pillars_and_18_indicators,
)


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
