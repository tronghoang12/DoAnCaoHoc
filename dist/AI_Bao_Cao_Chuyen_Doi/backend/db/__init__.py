"""SQLite Persistence Package: Connection/Migrations, Source Files, Reports, Reviews & Analytics."""

from backend.db.connection import (
    BASE_DIR,
    DEFAULT_DB_PATH,
    FIELD_ORDER_18,
    HUMAN_REVIEWED_STATUSES,
    VALID_EXPERT_REVIEWED_STATUSES,
    _extract_faithfulness_pair,
    _get_db_path,
    _opt_float,
    _opt_int,
    _resolve_base_dir,
    _resolve_storage_dir,
    get_connection,
    init_db,
)
from backend.db.source_files import (
    _get_source_file_meta_map,
    delete_report_source_file,
    get_report_source_file,
    save_report_source_file,
)
from backend.db.reports_repo import (
    _extract_18_score_dict,
    _extract_reviewed_expert_score_dict,
    _recalculate_all_reports_entropy_weights,
    get_all_reports_summary,
    get_report_detail,
    save_analyzed_report,
    seed_default_sample_reports,
)
from backend.db.reviews_repo import (
    get_review_history,
    update_expert_review,
)
from backend.db.analytics_repo import (
    _extract_pillar_score_3,
    create_batch_job,
    get_batch_job,
    get_company_timeline,
    get_system_validation_dashboard,
    get_validation_metrics_from_db,
    update_batch_job,
)
from backend.db.storage import (
    get_storage_root,
    get_storage_stats,
    infer_document_media_type,
    read_document_bytes,
    store_document_bytes,
)

__all__ = [
    "BASE_DIR",
    "DEFAULT_DB_PATH",
    "FIELD_ORDER_18",
    "VALID_EXPERT_REVIEWED_STATUSES",
    "HUMAN_REVIEWED_STATUSES",
    "get_connection",
    "init_db",
    "save_report_source_file",
    "delete_report_source_file",
    "get_report_source_file",
    "save_analyzed_report",
    "seed_default_sample_reports",
    "get_all_reports_summary",
    "get_report_detail",
    "get_review_history",
    "update_expert_review",
    "get_validation_metrics_from_db",
    "get_system_validation_dashboard",
    "create_batch_job",
    "update_batch_job",
    "get_batch_job",
    "get_company_timeline",
    "get_storage_root",
    "get_storage_stats",
    "infer_document_media_type",
    "read_document_bytes",
    "store_document_bytes",
]
