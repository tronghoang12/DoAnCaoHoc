"""Layer 3 Package: Hybrid RAG Retrieval, Evidence Modality Classification, LLM Connector & Scoring Pipeline."""

from backend.scoring.retriever import HybridRAGRetriever, _normalize_vi, _tokenize_vi
from backend.scoring.modality import (
    ACTIVE_DEPLOYMENT_PHRASES,
    DEPLOYMENT_VERBS,
    FUTURE_ONLY_PHRASES,
    FUTURE_YEAR_CONTEXT_RE,
    NEGATION_PHRASES,
    PLAN_TARGET_PHRASES,
    POSITIVE_ABSENCE_SECURITY_RE,
    _clause_has_active_deployment,
    _clause_has_future_plan,
    _clause_has_true_negation,
    _select_verbatim_evidence_quote,
    classify_evidence_modality,
)
from backend.scoring.llm_connector import _call_external_llm_pillar, build_pillar_prompt
from backend.scoring.pipeline import _score_indicator_local_builtin, analyze_report_pipeline

__all__ = [
    "HybridRAGRetriever",
    "build_pillar_prompt",
    "NEGATION_PHRASES",
    "POSITIVE_ABSENCE_SECURITY_RE",
    "PLAN_TARGET_PHRASES",
    "FUTURE_YEAR_CONTEXT_RE",
    "ACTIVE_DEPLOYMENT_PHRASES",
    "DEPLOYMENT_VERBS",
    "FUTURE_ONLY_PHRASES",
    "classify_evidence_modality",
    "analyze_report_pipeline",
]
