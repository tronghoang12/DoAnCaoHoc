"""Binary DTI Relevance Filter (Transformers PhoBERT / ONNX INT8 / Rule-based + Context Guard) & Benchmark Evaluator."""

from __future__ import annotations

import json
import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from backend.nlp.context_classifier import ACCOUNTING_NOISE_TERMS, classify_chunk_context
from backend.nlp.ner import extract_dti_entities
from backend.nlp.tokenizer import segment_vietnamese_words

_hf_pipeline: Any = None
_onnx_session: Any = None

RULE_BASED_MODEL_NAME = "Rule-based Keyword + BM25 + Gazetteer NER (Chưa nạp checkpoint PhoBERT)"
NEURAL_PHOBERT_MODEL_NAME = "vinai/phobert-base-v2"
DEFAULT_ONNX_MODEL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "models",
    "phobert_dti_int8",
)


def _onnx_runtime_available() -> bool:
    try:
        import onnxruntime  # type: ignore  # noqa: F401
        return True
    except Exception:
        return False


def get_nlp_engine_info(filter_instance: Optional["PhoBERTFilter"] = None) -> Dict[str, Any]:
    """
    Returns truthful metadata about the active NLP relevance filter engine.
    Never claims `vinai/phobert-base-v2` neural checkpoint is loaded unless `_hf_pipeline`
    or a real quantized ONNX `_onnx_session` is loaded from disk.
    """
    active_pipe = filter_instance._hf_pipeline if filter_instance is not None else _hf_pipeline
    active_onnx = getattr(filter_instance, "_onnx_session", None) if filter_instance is not None else _onnx_session
    ctx_clf = getattr(filter_instance, "_sklearn_context_model", None) if filter_instance is not None else None

    if active_pipe is not None:
        return {
            "model_name": NEURAL_PHOBERT_MODEL_NAME,
            "engine_mode": "neural_transformers",
            "is_neural_phobert_loaded": True,
            "onnxruntime_available": _onnx_runtime_available(),
            "sklearn_context_loaded": ctx_clf is not None,
            "description": "Mô hình ngôn ngữ PhoBERT (PyTorch/Transformers) đã nạp checkpoint",
        }
    if active_onnx is not None:
        return {
            "model_name": f"{NEURAL_PHOBERT_MODEL_NAME} (ONNX INT8)",
            "engine_mode": "neural_phobert_onnx_int8",
            "is_neural_phobert_loaded": True,
            "onnxruntime_available": True,
            "sklearn_context_loaded": ctx_clf is not None,
            "description": "Mô hình ngôn ngữ PhoBERT đã lượng tử hóa ONNX INT8 cho CPU",
        }
    return {
        "model_name": RULE_BASED_MODEL_NAME,
        "engine_mode": "rule_based_keyword_bm25",
        "is_neural_phobert_loaded": False,
        "onnxruntime_available": _onnx_runtime_available(),
        "sklearn_context_loaded": ctx_clf is not None,
        "description": "Bộ luật từ khóa chuyên ngành, truy hồi BM25, bộ lọc ngữ cảnh & Gazetteer NER",
    }


DTI_POSITIVE_TERMS: List[str] = [
    "chuyển_đổi_số",
    "ngân_hàng_số",
    "điện_toán_đám_mây",
    "trí_tuệ_nhân_tạo",
    "kho_dữ_liệu",
    "dữ_liệu_lớn",
    "an_toàn_thông_tin",
    "bảo_mật_mạng",
    "an_ninh_mạng",
    "văn_phòng_điện_tử",
    "chữ_ký_số",
    "hợp_đồng_điện_tử",
    "tự_động_hóa",
    "trải_nghiệm_khách_hàng",
    "chăm_sóc_khách_hàng",
    "đa_kênh",
    "cá_nhân_hóa",
    "mô_hình_kinh_doanh",
    "chuỗi_cung_ứng",
    "quản_trị_rủi_ro",
    "quản_trị_dữ_liệu",
    "làm_sạch_dữ_liệu",
    "dữ_liệu_chủ",
    "trung_tâm_dữ_liệu",
    "phần_mềm_quản_trị",
    "thương_mại_điện_tử",
    "trợ_lý_ảo",
    "học_tập_trực_tuyến",
    "kỹ_năng_số",
    "đổi_mới_sáng_tạo",
    "môi_trường_làm_việc_số",
    "ủy_ban_chuyển_đổi_số",
    "giám_đốc_công_nghệ",
    "giám_đốc_chuyển_đổi_số",
    "nhà_máy_thông_minh",
    "số_hóa",
    "nền_tảng_số",
    "kênh_số",
    "trực_tuyến",
    "ứng_dụng_di_động",
    "ngân_sách_đầu_tư",
    "hạ_tầng",
    "mạng_lõi",
    "báo_cáo_thông_minh",
    "cơ_sở_dữ_liệu",
    "digital_transformation",
    "data_warehouse",
    "cybersecurity",
    "cloud_computing",
    "digital_workplace",
    "automation",
]


BENCHMARK_CORPUS: List[Dict[str, Any]] = [
    # Positive DTI samples (label = 1): Achieved, Partial, and Future Plan DTI paragraphs
    {"text": "Ngân hàng đã triển khai nền tảng ngân hàng số VCB Digibank đạt hơn 14 triệu khách hàng và 92% giao dịch thực hiện trên kênh số.", "label": 1},
    {"text": "Hệ thống gợi ý sản phẩm dựa trên AI và Big Data giúp cá nhân hóa dịch vụ tài chính số cho hơn 6 triệu người dùng.", "label": 1},
    {"text": "Vận hành hệ thống chăm sóc khách hàng đa kênh Omni-channel tích hợp CRM và Trợ lý ảo Chatbot xử lý tự động 84% yêu cầu.", "label": 1},
    {"text": "Hội đồng quản trị đã phê duyệt chiến lược chuyển đổi số toàn diện đến năm 2025 và hoàn thành 95% lộ trình số hóa.", "label": 1},
    {"text": "Giải ngân ngân sách đầu tư chuyển đổi số và hạ tầng công nghệ đạt hơn 2.450 tỷ đồng trong năm tài chính.", "label": 1},
    {"text": "Đổi mới mô hình kinh doanh ngân hàng mở Open Banking thông qua cổng Open API kết nối hơn 1.200 đối tác.", "label": 1},
    {"text": "Vận hành hạ tầng điện toán đám mây Private Cloud và 2 Trung tâm Dữ liệu Data Center chuẩn Tier III đạt 99,99% uptime.", "label": 1},
    {"text": "Triển khai đồng bộ hệ thống phần mềm quản trị lõi SAP S/4HANA, Core Banking và CRM trên toàn bộ chi nhánh.", "label": 1},
    {"text": "Áp dụng tiêu chuẩn an toàn thông tin ISO/IEC 27001, PCI DSS và Trung tâm Giám sát An ninh mạng SOC 24/7.", "label": 1},
    {"text": "Số hóa quy trình nội bộ trên văn phòng điện tử E-Office và chữ ký số với 94% văn bản xử lý không giấy tờ.", "label": 1},
    {"text": "Tự động hóa quy trình nghiệp vụ bằng 180 robot phần mềm RPA kết hợp OCR giúp tiết kiệm 320 nghìn giờ làm việc.", "label": 1},
    {"text": "Triển khai hệ thống quản trị chuỗi cung ứng số SCM, quản lý kho thông minh WMS và giám sát rủi ro theo thời gian thực.", "label": 1},
    {"text": "Thành lập Ủy ban Chuyển đổi số và Khối Chuyển đổi số chuyên trách dưới sự điều hành của Giám đốc Chuyển đổi số CDO.", "label": 1},
    {"text": "Đào tạo kỹ năng số qua nền tảng E-learning với 98% nhân sự hoàn thành hơn 650 nghìn giờ học trực tuyến.", "label": 1},
    {"text": "Đưa vào vận hành môi trường làm việc số Digital Workplace hỗ trợ cộng tác nhóm Agile từ xa cho toàn bộ nhân viên.", "label": 1},
    {"text": "Xây dựng kho dữ liệu tập trung Enterprise Data Warehouse và Data Lake đồng bộ 99% dữ liệu giao dịch.", "label": 1},
    {"text": "Chuẩn hóa quy trình quản trị dữ liệu Data Governance và làm sạch dữ liệu chủ Master Data Management đạt 97%.", "label": 1},
    {"text": "Ứng dụng phân tích dữ liệu lớn Big Data, báo cáo thông minh PowerBI và mô hình AI chấm điểm tín dụng tự động.", "label": 1},
    {"text": "Tại nhà máy thông minh, dây chuyền sản xuất được tự động hóa bằng hệ thống MES, SCADA, cảm biến IoT và robot LGV.", "label": 1},
    {"text": "Trong giai đoạn tới, công ty dự kiến triển khai khung quản trị dữ liệu Data Governance và lộ trình làm sạch dữ liệu.", "label": 1},
    {"text": "Kế hoạch chuyển đổi số: Doanh nghiệp dự kiến triển khai CRM vào năm tới, mục tiêu tăng 30% giao dịch số.", "label": 1},
    {"text": "Doanh nghiệp đã triển khai hệ thống ERP phục vụ 100 nhân viên.", "label": 1},
    # Negative Accounting / Audit / Governance / General Operations Noise samples (label = 0)
    {"text": "Tài sản cố định hữu hình được trình bày theo nguyên giá trừ đi giá trị hao mòn lũy kế và trích khấu hao theo phương pháp đường thẳng.", "label": 0},
    {"text": "Theo ý kiến của công ty kiểm toán độc lập, báo cáo tài chính hợp nhất đã phản ánh trung thực và hợp lý tình hình tài chính.", "label": 0},
    {"text": "Đại hội đồng cổ đông thông qua phương án phân phối lợi nhuận sau thuế, trích lập quỹ khen thưởng phúc lợi và chia cổ tức bằng tiền mặt.", "label": 0},
    {"text": "Danh sách cổ đông lớn nắm giữ trên năm phần trăm vốn điều lệ và báo cáo giao dịch cổ phiếu quỹ của người nội bộ.", "label": 0},
    {"text": "Khoản mục tiền mặt, vàng bạc đá quý tại quỹ và tiền gửi thanh toán tại Ngân hàng Nhà nước được kiểm kê định kỳ cuối năm.", "label": 0},
    {"text": "Thu nhập lãi và chi phí lãi được ghi nhận trong báo cáo kết quả hoạt động kinh doanh hợp nhất theo cơ sở dồn tích.", "label": 0},
    {"text": "Dự phòng nợ phải thu khó đòi được trích lập căn cứ vào tuổi nợ quá hạn của các khoản nợ phải thu thương mại.", "label": 0},
    {"text": "Hàng tồn kho được ghi nhận theo giá thấp hơn giữa giá gốc và giá trị thuần có thể thực hiện được tại thời điểm cuối kỳ kế toán.", "label": 0},
    {"text": "Chi phí xây dựng cơ bản dở dang phản ánh chi phí xây dựng nhà xưởng chưa hoàn thành nghiệm thu đưa vào sử dụng.", "label": 0},
    {"text": "Các khoản vay và nợ thuê tài chính ngắn hạn được đảm bảo bằng tài sản cố định và áp dụng lãi suất thả nổi theo khế ước nhận nợ.", "label": 0},
    {"text": "Thù lao của Hội đồng quản trị và kinh phí hoạt động của Ban Kiểm soát được chi trả theo nghị quyết Đại hội đồng cổ đông.", "label": 0},
    {"text": "Doanh thu hợp đồng xây dựng được ghi nhận khi khối lượng công việc hoàn thành được khách hàng nghiệm thu và xác nhận thanh toán.", "label": 0},
    {"text": "Chi phí bán hàng bao gồm chi phí vận chuyển bốc xếp hàng xuất khẩu và các khoản chiết khấu thương mại giảm trừ doanh thu.", "label": 0},
    {"text": "Ban Kiểm soát đã thực hiện thẩm định báo cáo tài chính năm và kiểm tra việc chấp hành chế độ kế toán thống kê.", "label": 0},
    {"text": "Các khoản đầu tư nắm giữ đến ngày đáo hạn bao gồm hợp đồng tiền gửi có kỳ hạn gốc từ trên ba tháng đến một năm.", "label": 0},
    {"text": "Giao dịch mua bán nguyên vật liệu giữa công ty mẹ và các công ty con đã được loại trừ hoàn toàn khi lập báo cáo hợp nhất.", "label": 0},
    # Tricky negative samples with numbers/dates/plans that are NOT digital transformation
    {"text": "Hội đồng quản trị đặt mục tiêu mở thêm 15 phòng giao dịch truyền thống và tuyển dụng 200 nhân viên kinh doanh trong năm tới.", "label": 0},
    {"text": "Kế hoạch chi trả cổ tức năm 2024 bằng tiền mặt với tỷ lệ 18% mệnh giá cổ phần phổ thông, dự kiến thực hiện trong quý 3.", "label": 0},
]


class PhoBERTFilter:
    """
    Binary Relevance Classifier for annual report chunks:
      - Uses fine-tuned `vinai/phobert-base-v2` Transformers checkpoint when loaded via `checkpoint_path`
      - Uses quantized ONNX INT8 session (`onnxruntime`) when `models/phobert_dti_int8/model.onnx` exists
      - Uses Rule-based Keyword + BM25 + Context Classifier + Gazetteer NER otherwise
      - Truthfully reports active engine mode via `get_nlp_engine_info()`.
    """

    def __init__(
        self,
        checkpoint_path: Optional[str] = None,
        threshold: float = 0.50,
        onnx_path: Optional[str] = None,
        context_model_path: Optional[str] = None,
    ):
        global _hf_pipeline, _onnx_session
        self.threshold = threshold
        self.checkpoint_path = checkpoint_path or os.environ.get("PHOBERT_CHECKPOINT_PATH", "")
        self.onnx_path = onnx_path or os.environ.get("PHOBERT_ONNX_PATH", "") or DEFAULT_ONNX_MODEL_DIR
        self.context_model_path = context_model_path or os.environ.get("SKLEARN_CONTEXT_MODEL_PATH", "")
        self._hf_pipeline = None
        self._onnx_session = None
        self._onnx_tokenizer = None
        self._sklearn_context_model = None

        if self.checkpoint_path and os.path.isdir(self.checkpoint_path):
            try:
                from transformers import pipeline  # type: ignore

                self._hf_pipeline = pipeline(
                    "text-classification",
                    model=self.checkpoint_path,
                    tokenizer=self.checkpoint_path,
                )
            except Exception:
                self._hf_pipeline = None

        # Optional ONNX INT8 model loader (strictly requires real model.onnx + vocab on disk)
        onnx_file = (
            self.onnx_path
            if self.onnx_path.endswith(".onnx") and os.path.isfile(self.onnx_path)
            else os.path.join(self.onnx_path, "model.onnx")
        )
        if self._hf_pipeline is None and os.path.isfile(onnx_file):
            try:
                import onnxruntime as ort  # type: ignore

                tok_dir = os.path.dirname(onnx_file)
                vocab_path = os.path.join(tok_dir, "vocab.json")
                if os.path.isfile(vocab_path) or os.path.isfile(os.path.join(tok_dir, "tokenizer.json")):
                    self._onnx_session = ort.InferenceSession(onnx_file, providers=["CPUExecutionProvider"])
                    if os.path.isfile(vocab_path):
                        with open(vocab_path, "r", encoding="utf-8") as vf:
                            self._onnx_tokenizer = json.load(vf)
            except Exception:
                self._onnx_session = None
                self._onnx_tokenizer = None

        # Optional calibrated scikit-learn TF-IDF context classifier (.pkl / .joblib)
        if self.context_model_path and os.path.isfile(self.context_model_path):
            try:
                import pickle

                with open(self.context_model_path, "rb") as mf:
                    self._sklearn_context_model = pickle.load(mf)
            except Exception:
                self._sklearn_context_model = None

        _hf_pipeline = self._hf_pipeline
        _onnx_session = self._onnx_session

    @property
    def model_name(self) -> str:
        return get_nlp_engine_info(self)["model_name"]

    @property
    def engine_mode(self) -> str:
        return get_nlp_engine_info(self)["engine_mode"]

    @property
    def is_neural_phobert_loaded(self) -> bool:
        return bool(get_nlp_engine_info(self)["is_neural_phobert_loaded"])

    def get_engine_info(self) -> Dict[str, Any]:
        return get_nlp_engine_info(self)

    def predict_chunk(self, text: str) -> Dict[str, Any]:
        """
        Computes DTI relevance probability and binary label for a text chunk.
        Returns {"is_dti_relevant": int, "relevance_prob": float, "segmented_text": str,
                 "model_name": str, "engine_mode": str, "is_neural_phobert_loaded": bool}.
        """
        info = get_nlp_engine_info(self)
        if not text or not text.strip():
            return {
                "is_dti_relevant": 0,
                "relevance_prob": 0.02,
                "segmented_text": "",
                "model_name": info["model_name"],
                "engine_mode": info["engine_mode"],
                "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
            }

        segmented = segment_vietnamese_words(text)
        seg_lower = segmented.lower()
        raw_lower = text.lower()

        if self._hf_pipeline is not None:
            try:
                out = self._hf_pipeline(segmented[:512])[0]
                label_str = str(out.get("label", "")).upper()
                score_val = float(out.get("score", 0.5))
                prob = score_val if ("1" in label_str or "POS" in label_str or "DTI" in label_str) else (1.0 - score_val)
                prob = round(max(0.01, min(0.99, prob)), 4)
                return {
                    "is_dti_relevant": 1 if prob >= self.threshold else 0,
                    "relevance_prob": prob,
                    "segmented_text": segmented,
                    "model_name": info["model_name"],
                    "engine_mode": info["engine_mode"],
                    "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
                }
            except Exception:
                pass

        entities = extract_dti_entities(text)
        ctx = classify_chunk_context(text, entities=entities)
        if self._sklearn_context_model is not None:
            try:
                sk_label = str(self._sklearn_context_model.predict([segmented])[0])
                ctx["sklearn_context_label"] = sk_label
                if sk_label in {"MACRO_INDUSTRY_BOILERPLATE", "VENDOR_B2B_CONTRACT", "ACCOUNTING_AUDIT_NOISE"} and ctx["internal_dx_score"] == 0:
                    ctx["context_label"] = sk_label
                    ctx["is_macro_or_b2b_noise"] = sk_label in {"MACRO_INDUSTRY_BOILERPLATE", "VENDOR_B2B_CONTRACT"}
            except Exception:
                pass

        if self._onnx_session is not None and isinstance(self._onnx_tokenizer, dict):
            try:
                import numpy as _np  # type: ignore

                tok_map = self._onnx_tokenizer
                unk_id = int(tok_map.get("<unk>", 3))
                bos_id = int(tok_map.get("<s>", 0))
                eos_id = int(tok_map.get("</s>", 2))
                tokens = [bos_id] + [int(tok_map.get(w, unk_id)) for w in segmented.split()[:254]] + [eos_id]
                input_ids = _np.array([tokens], dtype=_np.int64)
                attn_mask = _np.ones_like(input_ids, dtype=_np.int64)
                ort_inputs = {"input_ids": input_ids, "attention_mask": attn_mask}
                logits = self._onnx_session.run(None, ort_inputs)[0][0]
                exp_l = _np.exp(logits - _np.max(logits))
                probs = exp_l / _np.sum(exp_l)
                prob = round(max(0.01, min(0.99, float(probs[1] if len(probs) > 1 else probs[0]))), 4)
                return {
                    "is_dti_relevant": 1 if prob >= self.threshold else 0,
                    "relevance_prob": prob,
                    "segmented_text": segmented,
                    "model_name": info["model_name"],
                    "engine_mode": info["engine_mode"],
                    "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
                    "context_label": ctx["context_label"],
                    "is_macro_or_b2b_noise": ctx["is_macro_or_b2b_noise"],
                }
            except Exception:
                pass

        # Rule-based DTI domain-feature + Gazetteer NER + context/accounting-noise classifier
        tech_count = len(entities["TECH_SYS"])
        org_count = len(entities["ORG_ROLE"])
        plan_count = len(entities["PLAN_KW"])
        metric_count = len(entities["METRIC_NUM"]) + len(entities.get("TARGET_NUM", []))

        pos_hits = sum(
            1 for term in DTI_POSITIVE_TERMS
            if term in seg_lower or term.replace("_", " ") in raw_lower
        )
        neg_hits = sum(
            1 for term in ACCOUNTING_NOISE_TERMS
            if term in seg_lower or term.replace("_", " ") in raw_lower
        )

        # Generic governance roles ("Hội đồng quản trị", "Ban Tổng Giám đốc") without tech or DTI terms
        # should not trigger DTI relevance on traditional non-tech business paragraphs
        non_generic_orgs = [
            o for o in entities["ORG_ROLE"]
            if o.lower() not in {"hội đồng quản trị", "ban tổng giám đốc"}
        ]
        effective_org_count = len(non_generic_orgs) if (tech_count == 0 and pos_hits == 0) else org_count

        # Indicator code markers in section headings (e.g. (CX1)..(DA3)) give strong signal
        has_indicator_tag = 1 if re.search(r"\b(?:CX|ST|IN|OP|CU|DA)[123]\b", text) else 0

        logit = -1.15
        logit += 1.05 * min(pos_hits, 5)
        logit += 1.35 * min(tech_count, 4)
        logit += 0.75 * min(effective_org_count, 2)
        if tech_count > 0 or pos_hits > 0 or effective_org_count > 0:
            logit += 0.65 * min(plan_count, 2)
            logit += 0.55 * min(metric_count, 2)
        if has_indicator_tag:
            logit += 1.20

        # Strong penalty for accounting / audit / dividend / macro / external B2B contractor notes
        logit -= 1.55 * neg_hits
        if neg_hits >= 2 and tech_count == 0:
            logit -= 2.50
        if ctx["context_label"] == "MACRO_INDUSTRY_BOILERPLATE":
            logit -= 2.20
        elif ctx["context_label"] == "VENDOR_B2B_CONTRACT":
            logit -= 1.35

        prob = 1.0 / (1.0 + math.exp(-max(-8.0, min(8.0, logit))))
        prob = round(max(0.01, min(0.99, prob)), 4)
        is_rel = 1 if prob >= self.threshold else 0

        return {
            "is_dti_relevant": is_rel,
            "relevance_prob": prob,
            "segmented_text": segmented,
            "model_name": info["model_name"],
            "engine_mode": info["engine_mode"],
            "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
            "context_label": ctx["context_label"],
            "is_macro_or_b2b_noise": ctx["is_macro_or_b2b_noise"],
        }

    def predict_proba(self, text: str) -> float:
        """Returns float relevance probability in [0.0, 1.0]."""
        return float(self.predict_chunk(text)["relevance_prob"])

    def classify(self, text: str) -> Tuple[int, float]:
        """Returns (is_dti_relevant, relevance_prob)."""
        res = self.predict_chunk(text)
        return int(res["is_dti_relevant"]), float(res["relevance_prob"])

    def filter_chunks(self, chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Annotates every chunk in `chunks` with `phobert_prob`, `is_dti_relevant`,
        `segmented_text`, `context_label`, `is_macro_or_b2b_noise`, and `detected_entities`.
        """
        annotated: List[Dict[str, Any]] = []
        for ch in chunks:
            text = ch.get("text", "")
            pred = self.predict_chunk(text)
            ents = extract_dti_entities(text)
            enriched = dict(ch)
            enriched["is_dti_relevant"] = pred["is_dti_relevant"]
            enriched["phobert_prob"] = pred["relevance_prob"]
            enriched["relevance_prob"] = pred["relevance_prob"]
            enriched["segmented_text"] = pred["segmented_text"]
            enriched["detected_entities"] = ents
            enriched["nlp_model_name"] = pred["model_name"]
            enriched["nlp_engine_mode"] = pred["engine_mode"]
            enriched["context_label"] = pred.get("context_label", "GENERAL_OPERATIONS")
            enriched["is_macro_or_b2b_noise"] = bool(pred.get("is_macro_or_b2b_noise", False))
            annotated.append(enriched)
        return annotated

    def evaluate_on_benchmark(self, corpus: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """
        Evaluates the filter dynamically on the benchmark dataset without any hardcoded
        fallback numbers. If an explicitly empty corpus `[]` is passed, returns None metrics.
        """
        info = get_nlp_engine_info(self)
        eval_samples = BENCHMARK_CORPUS if corpus is None else corpus
        if not eval_samples:
            return {
                "precision": None,
                "recall": None,
                "f1": None,
                "f1_score": None,
                "accuracy": None,
                "tp": 0,
                "fp": 0,
                "tn": 0,
                "fn": 0,
                "total_samples": 0,
                "status": "INSUFFICIENT_DATA",
                "model_name": info["model_name"],
                "engine_mode": info["engine_mode"],
                "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
            }

        tp = fp = tn = fn = 0
        for sample in eval_samples:
            pred = self.predict_chunk(str(sample.get("text", "")))
            y_pred = int(pred["is_dti_relevant"])
            y_true = int(sample.get("label", 0))
            if y_true == 1 and y_pred == 1:
                tp += 1
            elif y_true == 0 and y_pred == 1:
                fp += 1
            elif y_true == 0 and y_pred == 0:
                tn += 1
            else:
                fn += 1

        precision = (tp / (tp + fp)) if (tp + fp) > 0 else 0.0
        recall = (tp / (tp + fn)) if (tp + fn) > 0 else 0.0
        f1 = (
            (2.0 * precision * recall / (precision + recall))
            if (precision + recall) > 0
            else 0.0
        )
        total = len(eval_samples)
        accuracy = (tp + tn) / total if total > 0 else 0.0

        return {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "f1_score": round(f1, 4),
            "accuracy": round(accuracy, 4),
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "total_samples": total,
            "status": "OK",
            "model_name": info["model_name"],
            "engine_mode": info["engine_mode"],
            "is_neural_phobert_loaded": info["is_neural_phobert_loaded"],
        }


def evaluate_phobert_filter_benchmark(
    corpus: Optional[List[Dict[str, Any]]] = None,
    checkpoint_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Module-level helper that evaluates PhoBERTFilter on the benchmark corpus dynamically."""
    pf = PhoBERTFilter(checkpoint_path=checkpoint_path)
    return pf.evaluate_on_benchmark(corpus=corpus)
