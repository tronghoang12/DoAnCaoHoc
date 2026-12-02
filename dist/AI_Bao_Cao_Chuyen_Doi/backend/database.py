"""SQLite Database Facade: Re-exports modular repository functions from `backend.db`."""

from backend.db import *  # noqa: F401, F403
from backend.db.analytics_repo import _extract_pillar_score_3
from backend.db.connection import (
    _extract_faithfulness_pair,
    _get_db_path,
    _opt_float,
    _opt_int,
    _resolve_base_dir,
    _resolve_storage_dir,
)
from backend.db.reports_repo import (
    _extract_18_score_dict,
    _extract_reviewed_expert_score_dict,
    _recalculate_all_reports_entropy_weights,
)
from backend.db.source_files import _get_source_file_meta_map
