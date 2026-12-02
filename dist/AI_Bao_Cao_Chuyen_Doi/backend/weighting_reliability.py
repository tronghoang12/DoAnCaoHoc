"""Layer 4 Facade: Re-exports modular weighting, reliability & validation utilities from `backend.metrics`."""

from backend.metrics import *  # noqa: F401, F403
from backend.metrics.reliability import _NEGATION_PATTERNS, _normalize_text_for_match
from backend.metrics.validation import (
    _compute_cronbach_alpha,
    _compute_quadratic_weighted_kappa,
    _parse_scores_input,
    _pearson_corr,
    _rank_vector,
    _to_18_vector,
)
