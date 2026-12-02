"""Layer 2 Package: Vietnamese Segmentation, 4-Category DTI NER, Context Classifier & PhoBERT Filter."""

from backend.nlp.tokenizer import VIETNAMESE_COMPOUND_DICT, segment_vietnamese_words
from backend.nlp.ner import (
    METRIC_REGEX_PATTERNS,
    ORG_ROLE_GAZETTEER,
    PLAN_KW_GAZETTEER,
    TECH_SYS_GAZETTEER,
    extract_dti_entities,
)
from backend.nlp.context_classifier import (
    ACCOUNTING_NOISE_TERMS,
    classify_chunk_context,
)
from backend.nlp.relevance_filter import (
    BENCHMARK_CORPUS,
    DEFAULT_ONNX_MODEL_DIR,
    DTI_POSITIVE_TERMS,
    NEURAL_PHOBERT_MODEL_NAME,
    RULE_BASED_MODEL_NAME,
    PhoBERTFilter,
    _hf_pipeline,
    _onnx_runtime_available,
    _onnx_session,
    evaluate_phobert_filter_benchmark,
    get_nlp_engine_info,
)

__all__ = [
    "VIETNAMESE_COMPOUND_DICT",
    "segment_vietnamese_words",
    "TECH_SYS_GAZETTEER",
    "ORG_ROLE_GAZETTEER",
    "PLAN_KW_GAZETTEER",
    "METRIC_REGEX_PATTERNS",
    "extract_dti_entities",
    "ACCOUNTING_NOISE_TERMS",
    "classify_chunk_context",
    "RULE_BASED_MODEL_NAME",
    "NEURAL_PHOBERT_MODEL_NAME",
    "DEFAULT_ONNX_MODEL_DIR",
    "DTI_POSITIVE_TERMS",
    "BENCHMARK_CORPUS",
    "PhoBERTFilter",
    "get_nlp_engine_info",
    "evaluate_phobert_filter_benchmark",
]
