"""API Package: ASGI Compatibility Layer & Modular REST Route Registrations."""

from backend.api.asgi_compat import (
    CORSMiddleware,
    FastAPI,
    HTTPException,
    StaticFiles,
    _FRAMEWORK_NAME,
)
from backend.api.routes_analytics import register_analytics_routes
from backend.api.routes_reports import (
    EMPTY_UPLOAD_ERROR_DETAIL,
    ExpertReviewRequest,
    ReviewItemModel,
    register_report_routes,
)

__all__ = [
    "FastAPI",
    "HTTPException",
    "CORSMiddleware",
    "StaticFiles",
    "_FRAMEWORK_NAME",
    "EMPTY_UPLOAD_ERROR_DETAIL",
    "ReviewItemModel",
    "ExpertReviewRequest",
    "register_report_routes",
    "register_analytics_routes",
]
