"""Layer 3 Facade: Re-exports modular RAG & scoring components from `backend.scoring` for backwards compatibility."""

from backend.scoring import *  # noqa: F401, F403
from backend.scoring.llm_connector import _call_external_llm_pillar
from backend.scoring.modality import (
    _clause_has_active_deployment,
    _clause_has_future_plan,
    _clause_has_true_negation,
    _select_verbatim_evidence_quote,
)
from backend.scoring.pipeline import _score_indicator_local_builtin
from backend.scoring.retriever import _normalize_vi, _tokenize_vi
