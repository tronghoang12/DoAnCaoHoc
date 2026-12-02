"""Backwards-compatible facade for `backend.core` DTI schema constants & indicators."""

from backend.core import (
    DEFAULT_AHP_INDICATOR_MATRICES,
    DEFAULT_AHP_PILLAR_MATRIX,
    DTI_MATURITY_LEVELS_100,
    FIELD_CODES_18,
    INDICATORS_18,
    INDUSTRIES,
    MATURITY_LABELS,
    PILLARS,
    VALID_YEARS,
    get_indicator_by_code,
    get_pillar_by_code,
    get_schema_dict,
)

__all__ = [
    "INDUSTRIES",
    "VALID_YEARS",
    "MATURITY_LABELS",
    "DTI_MATURITY_LEVELS_100",
    "PILLARS",
    "DEFAULT_AHP_PILLAR_MATRIX",
    "DEFAULT_AHP_INDICATOR_MATRICES",
    "INDICATORS_18",
    "FIELD_CODES_18",
    "get_indicator_by_code",
    "get_pillar_by_code",
    "get_schema_dict",
]
