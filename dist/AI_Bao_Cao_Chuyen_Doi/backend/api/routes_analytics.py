"""REST API Routes for Validation Metrics (Table 3.5), Exports (JSON/CSV/PDF), Batch Analysis & Longitudinal Timelines."""

from __future__ import annotations

import csv
import io
import json
import re
import threading
import uuid
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from backend.api.asgi_compat import HTTPException, Request, Response
from backend.api.routes_reports import _build_content_disposition
from backend.db import (
    create_batch_job,
    get_all_reports_summary,
    get_batch_job,
    get_company_timeline,
    get_report_detail,
    get_system_validation_dashboard,
    save_analyzed_report,
    update_batch_job,
)
from backend.storage import infer_document_media_type


def _collect_batch_documents(
    raw_uploads: List[Tuple[str, bytes]],
) -> List[Tuple[str, bytes]]:
    """Expands plain uploads and .zip archives into a flat list of (filename, bytes)."""
    supported_exts = (".pdf", ".docx", ".html", ".htm", ".txt", ".md")
    docs: List[Tuple[str, bytes]] = []
    for fname, fbytes in raw_uploads:
        if not fbytes:
            continue
        clean_name = Path(str(fname or "report.pdf")).name or "report.pdf"
        low = clean_name.lower()
        is_zip = low.endswith(".zip")
        if not is_zip and fbytes[:4] == b"PK\x03\x04" and not low.endswith(".docx"):
            try:
                with zipfile.ZipFile(io.BytesIO(fbytes)) as zf:
                    is_zip = "word/document.xml" not in zf.namelist()
            except Exception:
                is_zip = False
        if is_zip:
            try:
                with zipfile.ZipFile(io.BytesIO(fbytes)) as zf:
                    for info in zf.infolist()[:50]:
                        if info.is_dir() or "__MACOSX/" in info.filename:
                            continue
                        inner_name = Path(info.filename).name
                        if not inner_name or not inner_name.lower().endswith(supported_exts):
                            continue
                        inner_bytes = zf.read(info.filename)
                        if inner_bytes:
                            docs.append((inner_name, inner_bytes))
            except Exception:
                continue
        else:
            docs.append((clean_name, bytes(fbytes)))
    return docs[:50]


def _execute_batch_job(
    job_id: str,
    documents: List[Tuple[str, bytes]],
    ticker_prefix: str,
    industry_id: str,
    default_fiscal_year: int,
    mode: str,
) -> Dict[str, Any]:
    from backend.pdf_processor import extract_pages_from_pdf
    from backend.rag_llm_engine import analyze_report_pipeline

    results: List[Dict[str, Any]] = []
    completed = 0
    failed = 0
    for idx, (fname, fbytes) in enumerate(documents, start=1):
        try:
            stem = Path(fname).stem.strip()
            m = re.match(r"^([A-Za-z0-9]{2,8})(?:[_\-\s]+(20\d{2}))?", stem)
            inferred_ticker = (m.group(1).upper() if m else f"{ticker_prefix}{idx}")[:12]
            inferred_year = int(m.group(2)) if (m and m.group(2)) else default_fiscal_year
            rep_id = f"{inferred_ticker}_{inferred_year}"
            pages = extract_pages_from_pdf(fbytes, filename=fname)
            meta = {
                "report_id": rep_id,
                "ticker": inferred_ticker,
                "company_name": f"{inferred_ticker} ({fname})",
                "industry_id": industry_id if industry_id in ("NH", "CN", "SX") else "CN",
                "fiscal_year": inferred_year,
            }
            analyzed = analyze_report_pipeline(pages=pages, metadata=meta, mode=mode)
            saved = save_analyzed_report(
                result_dict=analyzed,
                pages=pages,
                source_file_bytes=fbytes,
                source_filename=fname,
                source_media_type=infer_document_media_type(fname, fbytes),
                clear_source_file=False,
            )
            ov = saved.get("overall_evaluation", {})
            rm = saved.get("report_metadata", {})
            completed += 1
            results.append(
                {
                    "filename": fname,
                    "report_id": saved.get("report_id"),
                    "ticker": inferred_ticker,
                    "fiscal_year": inferred_year,
                    "analysis_status": rm.get("analysis_status", "COMPLETED"),
                    "dti_ar_score": ov.get("dti_ar_score_100"),
                    "reliability_rate": ov.get("report_reliability_rate_percent"),
                    "status": "OK",
                }
            )
        except Exception as exc:
            failed += 1
            results.append(
                {
                    "filename": fname,
                    "status": "FAILED",
                    "error": str(exc),
                }
            )

    final_status = (
        "COMPLETED"
        if failed == 0
        else ("PARTIAL_COMPLETED" if completed > 0 else "FAILED")
    )
    updated = update_batch_job(
        job_id=job_id,
        status=final_status,
        completed_files=completed,
        failed_files=failed,
        results=results,
    )
    return updated or {"job_id": job_id, "status": final_status, "results": results}


def register_analytics_routes(app: Any, ensure_ready: Callable[[], None]) -> None:
    """Registers validation metrics, JSON/CSV/PDF exports, company timeline & batch job endpoints."""

    @app.get("/api/validation-metrics")
    async def api_validation_metrics() -> Dict[str, Any]:
        ensure_ready()
        return get_system_validation_dashboard()

    @app.get("/api/export/{report_id}/json")
    async def api_export_json(report_id: str) -> Response:
        ensure_ready()
        detail = get_report_detail(report_id)
        if not detail:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy báo cáo '{report_id}'.")

        export_payload = {
            "report_id": detail.get("report_id"),
            "report_metadata": detail.get("report_metadata"),
            "overall_evaluation": detail.get("overall_evaluation"),
            "labeled_18_indicators": detail.get("labeled_18_indicators"),
            "expert_scores": detail.get("expert_scores"),
            "updated_at": detail.get("updated_at"),
        }
        json_bytes = json.dumps(export_payload, ensure_ascii=False, indent=2).encode("utf-8")
        return Response(
            content=json_bytes,
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{report_id}_18_nhan_dti.json"',
            },
        )

    @app.get("/api/export/{report_id}/csv")
    async def api_export_csv(report_id: str) -> Response:
        ensure_ready()
        detail = get_report_detail(report_id)
        if not detail:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy báo cáo '{report_id}'.")

        fieldnames = [
            "field_code",
            "pillar_code",
            "field_name",
            "score_suggested",
            "score_final",
            "weight_combined",
            "field_reliability_score",
            "status_flag",
            "expert_review_status",
            "page_no",
            "evidence_quote",
        ]
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()

        for item in detail.get("labeled_18_indicators", []):
            score_sugg = item.get("score_suggested")
            score_fin = item.get("score_final")
            writer.writerow(
                {
                    "field_code": item.get("field_code", ""),
                    "pillar_code": item.get("pillar_code", ""),
                    "field_name": item.get("field_name", ""),
                    "score_suggested": "" if score_sugg is None else score_sugg,
                    "score_final": "" if score_fin is None else score_fin,
                    "weight_combined": item.get("weight_combined", 0.0),
                    "field_reliability_score": item.get("field_reliability_score", 0.0),
                    "status_flag": item.get("status_flag", ""),
                    "expert_review_status": item.get("expert_review_status", "PENDING"),
                    "page_no": item.get("page_no") if item.get("page_no") is not None else "",
                    "evidence_quote": item.get("evidence_quote", ""),
                }
            )

        csv_bytes = output.getvalue().encode("utf-8-sig")
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{report_id}_18_nhan_dti.csv"',
            },
        )

    @app.get("/api/analytics/company/{ticker}/timeline")
    async def api_company_timeline(ticker: str) -> Dict[str, Any]:
        ensure_ready()
        timeline_data = get_company_timeline(ticker)
        if not timeline_data:
            raise HTTPException(
                status_code=404,
                detail=f"Chưa có dữ liệu báo cáo cho mã doanh nghiệp '{ticker}'.",
            )
        return timeline_data

    @app.post("/api/batch-analyze")
    async def api_batch_analyze(request: Request) -> Dict[str, Any]:
        ensure_ready()
        form = await request.form()
        ticker_prefix = str(form.get("ticker_prefix") or request.query_params.get("ticker_prefix") or "BATCH").strip().upper()
        industry_id = str(form.get("industry_id") or request.query_params.get("industry_id") or "CN").strip().upper()
        mode = str(form.get("mode") or request.query_params.get("mode") or "local_builtin").strip()
        bg_raw = str(form.get("background") or request.query_params.get("background") or "").strip().lower()
        run_background = bg_raw in {"1", "true", "yes"}
        try:
            fiscal_year = int(str(form.get("fiscal_year") or request.query_params.get("fiscal_year") or "2024"))
        except ValueError:
            fiscal_year = 2024

        raw_uploads: List[Tuple[str, bytes]] = []
        for key in ("files", "file"):
            for item in form.getlist(key):
                if hasattr(item, "read"):
                    raw_bytes = await item.read()
                    fname = getattr(item, "filename", "report.pdf") or "report.pdf"
                    if raw_bytes:
                        raw_uploads.append((str(fname), bytes(raw_bytes)))
                elif isinstance(item, (bytes, bytearray)) and item:
                    raw_uploads.append(("upload.pdf", bytes(item)))

        documents = _collect_batch_documents(raw_uploads)
        if not documents:
            raise HTTPException(
                status_code=400,
                detail="Vui lòng chọn ít nhất 1 tệp (.pdf, .docx, .html, .txt hoặc .zip) để phân tích hàng loạt.",
            )

        job_id = f"batch_{uuid.uuid4().hex[:12]}"
        created = create_batch_job(
            job_id=job_id,
            total_files=len(documents),
            mode=mode,
            industry_id=industry_id if industry_id in ("NH", "CN", "SX") else "CN",
        )
        if run_background:
            th = threading.Thread(
                target=_execute_batch_job,
                args=(job_id, documents, ticker_prefix, industry_id, fiscal_year, mode),
                daemon=True,
            )
            th.start()
            return created

        return _execute_batch_job(
            job_id=job_id,
            documents=documents,
            ticker_prefix=ticker_prefix,
            industry_id=industry_id,
            default_fiscal_year=fiscal_year,
            mode=mode,
        )

    @app.get("/api/batch-jobs/{job_id}")
    async def api_get_batch_job(job_id: str) -> Dict[str, Any]:
        ensure_ready()
        job = get_batch_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy tác vụ hàng loạt '{job_id}'.")
        return job

    @app.get("/api/export/validation-report/pdf")
    async def api_export_validation_report_pdf() -> Response:
        ensure_ready()
        from backend.report_exporter import generate_validation_report_pdf_bytes

        dashboard = get_system_validation_dashboard()
        summaries = get_all_reports_summary()
        pdf_bytes = generate_validation_report_pdf_bytes(dashboard=dashboard, summaries=summaries)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": _build_content_disposition(
                    "Bao_Cao_Kiem_Dinh_He_Thong_DTI.pdf",
                    "Bao_Cao_Kiem_Dinh_He_Thong_DTI.pdf",
                ),
            },
        )
