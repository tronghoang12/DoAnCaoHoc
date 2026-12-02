"""
Builds and packages the complete deliverable bundle for "AI BÁO CÁO CHUYỂN ĐỔI":
1. Re-seeds `db/ai_bao_cao_chuyen_doi.sqlite` with latest backend analysis.
2. Generates `dist/AI_Bao_Cao_Chuyen_Doi_Standalone.html` with embedded offline data,
   `frontend/styles.css`, `frontend/standalone/offline_engine.js`, and modular `frontend/js/*.js`.
3. Syncs `dist/AI_Bao_Cao_Chuyen_Doi/` bundle recursively (`backend/`, `frontend/`, `db/`,
   `docs/`, `tests/`, `ml_pipeline/`, `Dockerfile`, `docker-compose.yml`).
4. Packages `AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip`.
"""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import zipfile
from typing import Any, Dict, List


ROOT = pathlib.Path(__file__).resolve().parent
DIST_ROOT = ROOT / "dist"
BUNDLE_DIR = DIST_ROOT / "AI_Bao_Cao_Chuyen_Doi"
STANDALONE_OUT = DIST_ROOT / "AI_Bao_Cao_Chuyen_Doi_Standalone.html"
ZIP_OUT = ROOT / "AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip"

STANDALONE_ENGINE_PATH = ROOT / "frontend" / "standalone" / "offline_engine.js"
FRONTEND_JS_MODULES: List[str] = [
    "state_api.js",
    "dashboard.js",
    "indicators_hitl.js",
    "validation_ner_rubric.js",
    "upload_batch.js",
    "main.js",
]

# Loaded at import time for backwards compatibility with scripts/tests inspecting STANDALONE_ENGINE_JS
STANDALONE_ENGINE_JS: str = (
    STANDALONE_ENGINE_PATH.read_text(encoding="utf-8")
    if STANDALONE_ENGINE_PATH.exists()
    else ""
)


def load_frontend_app_js() -> str:
    """Concatenates modular `frontend/js/*.js` files in deterministic browser load order."""
    js_dir = ROOT / "frontend" / "js"
    parts: List[str] = []
    for fname in FRONTEND_JS_MODULES:
        fpath = js_dir / fname
        if fpath.exists():
            parts.append(f"// --- {fname} ---\n" + fpath.read_text(encoding="utf-8"))
    if parts:
        return "\n\n".join(parts)
    return (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")


def collect_standalone_data() -> Dict[str, Any]:
    from fastapi.testclient import TestClient  # type: ignore
    from app import app
    from backend.db.connection import _get_db_path
    from backend.db.reports_repo import seed_default_sample_reports

    db_file = _get_db_path()
    if db_file.exists():
        db_file.unlink()
    seed_default_sample_reports(force=True)
    with TestClient(app) as client:
        schema = client.get("/api/schema").json()
        reports_summary = client.get("/api/reports").json()
        validation_metrics = client.get("/api/validation-metrics").json()
        sample_reports = client.get("/api/sample-reports").json()
        reports_detail_by_id: Dict[str, Any] = {}
        for rep in reports_summary:
            rid = rep["report_id"]
            reports_detail_by_id[rid] = client.get(f"/api/reports/{rid}").json()

    return {
        "schema": schema,
        "reportsSummary": reports_summary,
        "reportsDetailById": reports_detail_by_id,
        "validationMetrics": validation_metrics,
        "sampleReports": sample_reports,
    }


def build_standalone_html() -> pathlib.Path:
    standalone_data = collect_standalone_data()
    index_html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    styles_css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    offline_engine_js = STANDALONE_ENGINE_PATH.read_text(encoding="utf-8")
    app_js = load_frontend_app_js()

    data_json = json.dumps(standalone_data, ensure_ascii=False)
    data_json = data_json.replace("</script>", "<\\/script>").replace("</SCRIPT>", "<\\/SCRIPT>")

    html_out = index_html.replace(
        '<link rel="stylesheet" href="/static/styles.css" />',
        f"<style>\n{styles_css}\n</style>",
    )
    script_bundle = (
        f"<script>\nwindow.__STANDALONE_DATA__ = {data_json};\n"
        f"{offline_engine_js}\n{app_js}\n</script>"
    )
    if "<!-- APP_SCRIPTS_START -->" in html_out and "<!-- APP_SCRIPTS_END -->" in html_out:
        html_out = re.sub(
            r"<!-- APP_SCRIPTS_START -->.*?<!-- APP_SCRIPTS_END -->",
            lambda _: script_bundle,
            html_out,
            flags=re.DOTALL,
        )
    else:
        html_out = html_out.replace('<script src="/static/app.js"></script>', script_bundle)

    DIST_ROOT.mkdir(parents=True, exist_ok=True)
    STANDALONE_OUT.write_text(html_out, encoding="utf-8")
    return STANDALONE_OUT


def _copy_dir_clean(src_dir: pathlib.Path, dst_dir: pathlib.Path) -> None:
    """Recursively copies a directory tree into `dst_dir`, excluding `__pycache__` and `.pyc`."""
    if not src_dir.exists():
        return
    dst_dir.mkdir(parents=True, exist_ok=True)
    for item in src_dir.rglob("*"):
        if "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        rel = item.relative_to(src_dir)
        target = dst_dir / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif item.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def sync_dist_bundle() -> None:
    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)
    bundle_pycache = BUNDLE_DIR / "__pycache__"
    if bundle_pycache.exists():
        shutil.rmtree(bundle_pycache, ignore_errors=True)

    for rel in (
        "app.py",
        "build_package.py",
        "desktop_launcher.py",
        "README.md",
        "requirements.txt",
        "requirements-ml-ocr.txt",
        "Dockerfile",
        "docker-compose.yml",
    ):
        src = ROOT / rel
        if src.exists():
            shutil.copy2(src, BUNDLE_DIR / rel)

    for folder in ("backend", "frontend", "db", "docs", "tests", "ml_pipeline"):
        _copy_dir_clean(ROOT / folder, BUNDLE_DIR / folder)

    dist_root = STANDALONE_OUT.parent
    for helper_name in (
        "AI_Bao_Cao_Chuyen_Doi.exe",
        "Chay_Phan_Mem_AI_Bao_Cao_Chuyen_Doi.bat",
        "HUONG_DAN_CHAY_THU_CHO_GVHD.txt",
    ):
        dist_helper = dist_root / helper_name
        bundle_helper = BUNDLE_DIR / helper_name
        if dist_helper.exists():
            shutil.copy2(dist_helper, bundle_helper)
        elif bundle_helper.exists():
            shutil.copy2(bundle_helper, dist_helper)

    shutil.copy2(STANDALONE_OUT, BUNDLE_DIR / "AI_Bao_Cao_Chuyen_Doi_Standalone.html")


def build_zip_archive() -> pathlib.Path:
    if ZIP_OUT.exists():
        ZIP_OUT.unlink()
    with zipfile.ZipFile(ZIP_OUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(BUNDLE_DIR.rglob("*")):
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            if path.is_file():
                arcname = pathlib.Path("AI_Bao_Cao_Chuyen_Doi") / path.relative_to(BUNDLE_DIR)
                zf.write(path, arcname.as_posix())
    dist_zip = DIST_ROOT / "AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip"
    shutil.copy2(ZIP_OUT, dist_zip)
    return ZIP_OUT


def main() -> None:
    standalone = build_standalone_html()
    sync_dist_bundle()
    zip_path = build_zip_archive()
    print(f"[build_package] Built Standalone HTML: {standalone} ({standalone.stat().st_size} bytes)")
    print(f"[build_package] Synced Bundle Dir:   {BUNDLE_DIR}")
    print(f"[build_package] Built Zip Archive:   {zip_path} ({zip_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
