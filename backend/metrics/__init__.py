"""Layer 4 Package: AHP-Entropy Weighting, Reliability Quantification & Table 3.5 Statistical Validation."""

from backend.metrics.weights import (
    SAATY_RI_TABLE,
    compute_ahp_weights,
    compute_combined_weights_18,
    compute_default_ahp_weights_18,
    compute_dti_ar_score,
    compute_entropy_weights_18,
    get_dti_maturity_level_100,
)
from backend.metrics.reliability import (
    _NEGATION_PATTERNS,
    _normalize_text_for_match,
    compute_field_reliability,
    compute_quote_match_score,
    compute_report_reliability,
)
from backend.metrics.validation import (
    _compute_cronbach_alpha,
    _compute_quadratic_weighted_kappa,
    _parse_scores_input,
    _pearson_corr,
    _rank_vector,
    _to_18_vector,
    compute_binary_classification_metrics,
    compute_cronbach_alpha,
    compute_inter_annotator_agreement,
    compute_item_total_correlations,
    compute_reliability_calibration_bins,
    compute_spearman_rho,
    compute_system_validation_metrics,
)

__all__ = [
    "SAATY_RI_TABLE",
    "compute_ahp_weights",
    "compute_default_ahp_weights_18",
    "compute_entropy_weights_18",
    "compute_combined_weights_18",
    "get_dti_maturity_level_100",
    "compute_dti_ar_score",
    "compute_quote_match_score",
    "compute_field_reliability",
    "compute_report_reliability",
    "compute_cronbach_alpha",
    "compute_item_total_correlations",
    "compute_spearman_rho",
    "compute_binary_classification_metrics",
    "compute_system_validation_metrics",
    "compute_reliability_calibration_bins",
    "compute_inter_annotator_agreement",
]
