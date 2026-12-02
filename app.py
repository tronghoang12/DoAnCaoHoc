"""
ASGI Server Entrypoint for "AI Báo Cáo Chuyển Đổi" (MP Transformation).
Composes modular REST routes from `backend.api` and SQLite persistence from `backend.db`.
"""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path

from backend.api import (
    CORSMiddleware,
    EMPTY_UPLOAD_ERROR_DETAIL,
    ExpertReviewRequest,
    FastAPI,
    HTTPException,
    ReviewItemModel,
    StaticFiles,
    _FRAMEWORK_NAME,
    register_analytics_routes,
    register_report_routes,
)
from backend.db import init_db, seed_default_sample_reports


def _resolve_frontend_dir() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            cand = Path(meipass) / "frontend"
            if cand.exists():
                return cand
        exe_cand = Path(sys.executable).resolve().parent / "frontend"
        if exe_cand.exists():
            return exe_cand
    return Path(__file__).resolve().parent / "frontend"


BASE_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
FRONTEND_DIR = _resolve_frontend_dir()


def _ensure_ready() -> None:
    """Ensures SQLite database is initialized and sample reports are seeded."""
    init_db()
    seed_default_sample_reports(force=False)


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    _ensure_ready()
    yield


app = FastAPI(
    title="AI Báo Cáo Chuyển Đổi - MP Transformation",
    description=(
        "Hệ thống Phân tích Báo cáo Thường niên & Đánh giá Mức độ Chuyển đổi số "
        "Doanh nghiệp theo 06 Trụ cột – 18 Chỉ báo DTI kết hợp PhoBERT, NER, "
        "RAG-LLM và Trọng số kết hợp AHP – Entropy."
    ),
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_report_routes(app, ensure_ready=_ensure_ready, frontend_dir=FRONTEND_DIR)
register_analytics_routes(app, ensure_ready=_ensure_ready)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
    app.mount("/frontend", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
