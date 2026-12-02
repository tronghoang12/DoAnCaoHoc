"""REST API Routes for Health, DTI Schema, Sample Reports, Report CRUD, Upload Analysis, PDF Download & Expert HITL Review."""

from __future__ import annotations

import re
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel, Field

from backend.api.asgi_compat import (
    HTMLResponse,
    HTTPException,
    Request,
    Response,
    _FRAMEWORK_NAME,
)
from backend.db import (
    get_all_reports_summary,
    get_report_detail,
    get_report_source_file,
    save_analyzed_report,
    update_expert_review,
)
from backend.storage import get_storage_stats, infer_document_media_type

EMPTY_UPLOAD_ERROR_DETAIL = (
    "Bắt buộc phải tải lên tệp báo cáo (PDF/TXT) hoặc dán nội dung văn bản báo cáo. "
    "Hệ thống không tự tạo dữ liệu giả định."
)


class ReviewItemModel(BaseModel):
    field_code: str
    score_final: int = Field(ge=0, le=3)
    action: str = "accept"
    comment: str = ""


class ExpertReviewRequest(BaseModel):
    reviewer_name: str = "Chuyên gia đánh giá"
    reviews: List[ReviewItemModel]


def _build_content_disposition(filename: str, fallback_name: str = "report.pdf") -> str:
    clean_name = Path(str(filename or fallback_name)).name.replace("\r", "").replace("\n", "").replace('"', "_")
    if not clean_name:
        clean_name = fallback_name
    ascii_only = (
        unicodedata.normalize("NFKD", clean_name)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    ascii_safe = re.sub(r"[^A-Za-z0-9._\-]", "_", ascii_only).strip("._") or fallback_name
    if "." not in ascii_safe and "." in clean_name:
        ext = clean_name.rsplit(".", 1)[-1]
        ascii_safe = f"{ascii_safe}.{re.sub(r'[^A-Za-z0-9]', '', ext) or 'pdf'}"
    utf8_quoted = urllib.parse.quote(clean_name)
    return f"attachment; filename=\"{ascii_safe}\"; filename*=UTF-8''{utf8_quoted}"


def register_report_routes(app: Any, ensure_ready: Callable[[], None], frontend_dir: Path) -> None:
    """Registers UI index, health, schema, report CRUD, PDF download, analysis & review routes."""

    def _resolve_report_pdf_response(report_id: str) -> Response:
        ensure_ready()
        from backend.document.pdf_generator import (
            generate_pdf_bytes_from_report_data,
            generate_sample_pdf_bytes,
        )
        from backend.document.sample_reports import get_sample_report_by_id

        src = get_report_source_file(report_id)
        if src and src.get("file_bytes"):
            raw_bytes = bytes(src["file_bytes"])
            src_name = str(src.get("filename") or f"{report_id}.pdf")
            src_type = str(src.get("media_type") or "")
            if src_type == "application/pdf" or src_name.lower().endswith(".pdf") or b"%PDF" in raw_bytes[:1024]:
                return Response(
                    content=raw_bytes,
                    media_type="application/pdf",
                    headers={
                        "Content-Disposition": _build_content_disposition(src_name, f"{report_id}.pdf"),
                    },
                )

        detail = get_report_detail(report_id)
        if src and detail:
            stem = Path(str(src.get("filename") or report_id)).stem or report_id
            pdf_bytes = generate_pdf_bytes_from_report_data(detail)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": _build_content_disposition(f"{stem}.pdf", f"{report_id}.pdf"),
                },
            )

        sample = get_sample_report_by_id(report_id)
        if detail and sample is None:
            pdf_bytes = generate_pdf_bytes_from_report_data(detail)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": _build_content_disposition(f"{report_id}.pdf", f"{report_id}.pdf"),
                },
            )

        if sample is not None:
            pdf_bytes = generate_sample_pdf_bytes(report_id)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": _build_content_disposition(f"{report_id}.pdf", f"{report_id}.pdf"),
                },
            )

        raise HTTPException(status_code=404, detail=f"Không tìm thấy báo cáo '{report_id}'.")

    @app.get("/", response_class=HTMLResponse)
    async def serve_index() -> HTMLResponse:
        index_path = frontend_dir / "index.html"
        if not index_path.exists():
            return HTMLResponse(
                content="<h1>AI BÁO CÁO CHUYỂN ĐỔI</h1><p>Frontend chưa được khởi tạo.</p>",
                status_code=200,
            )
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"), status_code=200)

    @app.get("/api/health")
    async def api_health() -> Dict[str, Any]:
        nlp_info: Dict[str, Any] = {}
        try:
            from backend.nlp.relevance_filter import get_nlp_engine_info

            nlp_info = get_nlp_engine_info()
        except Exception:
            nlp_info = {
                "model_name": "Rule-based Keyword + BM25 + Gazetteer NER (Chưa nạp checkpoint PhoBERT)",
                "engine_mode": "rule_based_keyword_bm25",
                "is_neural_phobert_loaded": False,
            }
        storage_info: Dict[str, Any] = {}
        try:
            storage_info = get_storage_stats()
        except Exception:
            storage_info = {"mode": "sqlite_blob"}
        return {
            "status": "ok",
            "app_name": "AI Báo Cáo Chuyển Đổi",
            "version": "1.1.0",
            "framework": _FRAMEWORK_NAME,
            "supported_formats": [".pdf", ".docx", ".html", ".htm", ".txt", ".md"],
            "nlp_engine": nlp_info,
            "storage": storage_info,
        }

    @app.get("/api/schema")
    async def api_get_schema() -> Dict[str, Any]:
        ensure_ready()
        from backend.dti_schema import (
            DEFAULT_AHP_INDICATOR_MATRICES,
            DEFAULT_AHP_PILLAR_MATRIX,
            INDICATORS_18,
            INDUSTRIES,
            MATURITY_LABELS,
            PILLARS,
            VALID_YEARS,
            get_schema_dict,
        )
        from backend.metrics.weights import (
            compute_combined_weights_18,
            compute_default_ahp_weights_18,
        )

        schema_data = get_schema_dict() if callable(get_schema_dict) else {}
        ahp_default = compute_default_ahp_weights_18()

        summaries = get_all_reports_summary()
        score_matrix: List[Dict[str, float]] = []
        for s in summaries:
            detail = get_report_detail(s["report_id"])
            if detail:
                inds = detail.get("labeled_18_indicators", [])
                row_scores: Dict[str, float] = {}
                for item in inds:
                    fc = item.get("field_code")
                    raw_sc = item.get("score_suggested")
                    if raw_sc is None:
                        raw_sc = item.get("ai_score")
                    if fc and raw_sc is not None:
                        row_scores[str(fc)] = float(raw_sc)
                if len(row_scores) == 18:
                    score_matrix.append(row_scores)

        combined_weights = compute_combined_weights_18(
            reports_score_matrix=score_matrix if score_matrix else None,
            alpha=0.5,
        )

        return {
            "industries": INDUSTRIES,
            "valid_years": VALID_YEARS,
            "pillars": PILLARS,
            "indicators": INDICATORS_18,
            "indicators_18": INDICATORS_18,
            "maturity_labels": MATURITY_LABELS,
            "ahp_weights": ahp_default,
            "combined_weights_18": combined_weights,
            "default_ahp_pillar_matrix": DEFAULT_AHP_PILLAR_MATRIX,
            "default_ahp_indicator_matrices": DEFAULT_AHP_INDICATOR_MATRICES,
            "schema": schema_data,
        }

    @app.get("/api/sample-reports")
    async def api_get_sample_reports() -> Dict[str, Any]:
        from backend.document.sample_reports import get_sample_reports_list

        samples = get_sample_reports_list()
        return {"count": len(samples), "sample_reports": samples}

    @app.get("/api/reports/{report_id}/pdf")
    async def api_download_report_pdf(report_id: str) -> Response:
        return _resolve_report_pdf_response(report_id)

    @app.get("/api/sample-reports/{report_id}/pdf")
    async def api_download_sample_pdf(report_id: str) -> Response:
        return _resolve_report_pdf_response(report_id)

    async def _reanalyze_report_impl(report_id: str, request: Request) -> Dict[str, Any]:
        ensure_ready()
        from backend.document.sample_reports import get_sample_report_by_id
        from backend.scoring.pipeline import analyze_report_pipeline

        sample = get_sample_report_by_id(report_id)
        existing_detail = get_report_detail(report_id)
        has_uploaded_source = get_report_source_file(report_id) is not None

        if not sample and not existing_detail:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy báo cáo '{report_id}'.")

        mode = request.query_params.get("mode", "local_builtin")
        api_key = request.query_params.get("api_key")
        model_name = request.query_params.get("model_name")

        try:
            body = await request.json()
            if isinstance(body, dict):
                mode = body.get("mode", mode)
                api_key = body.get("api_key", api_key)
                model_name = body.get("model_name", model_name)
        except Exception:
            pass

        if sample and not has_uploaded_source and not existing_detail:
            use_sample = True
        elif sample and not has_uploaded_source and existing_detail:
            use_sample = str((existing_detail.get("report_metadata") or {}).get("source_filename") or "") == ""
        else:
            use_sample = False

        if use_sample and sample:
            metadata = {
                "report_id": sample.get("report_id", report_id),
                "ticker": sample.get("ticker", "DN"),
                "company_name": sample.get("company_name", ""),
                "industry_id": sample.get("industry_id", "CN"),
                "fiscal_year": int(sample.get("fiscal_year", 2024)),
            }
            pages = sample.get("pages", [])
            expert_gt = sample.get("expert_ground_truth_scores") if not existing_detail else None
        else:
            assert existing_detail is not None
            meta_src = existing_detail.get("report_metadata", {})
            metadata = {
                "report_id": existing_detail.get("report_id", report_id),
                "ticker": existing_detail.get("ticker") or meta_src.get("ticker", "DN"),
                "company_name": existing_detail.get("company_name") or meta_src.get("company_name", ""),
                "industry_id": existing_detail.get("industry_id") or meta_src.get("industry_id", "CN"),
                "fiscal_year": int(existing_detail.get("fiscal_year") or meta_src.get("fiscal_year", 2024)),
            }
            pages = existing_detail.get("pages", [])
            expert_gt = None

        llm_config = {"api_key": api_key, "model_name": model_name} if (api_key or model_name) else None
        result_dict = analyze_report_pipeline(
            pages=pages,
            metadata=metadata,
            mode=mode,
            llm_config=llm_config,
        )
        return save_analyzed_report(
            result_dict=result_dict,
            pages=pages,
            expert_scores=expert_gt,
        )

    @app.post("/api/analyze-sample/{report_id}")
    async def api_analyze_sample(report_id: str, request: Request) -> Dict[str, Any]:
        return await _reanalyze_report_impl(report_id, request)

    @app.post("/api/reports/{report_id}/reanalyze")
    async def api_reanalyze_report(report_id: str, request: Request) -> Dict[str, Any]:
        return await _reanalyze_report_impl(report_id, request)

    @app.post("/api/analyze-upload")
    async def api_analyze_upload(request: Request) -> Dict[str, Any]:
        ensure_ready()
        from backend.document.extractors import extract_pages_from_pdf
        from backend.scoring.pipeline import analyze_report_pipeline

        content_type = request.headers.get("content-type", "").lower()

        ticker = request.query_params.get("ticker", "DN_MOI")
        company_name = request.query_params.get("company_name", "Doanh nghiệp Tải lên")
        industry_id = request.query_params.get("industry_id", "CN")
        fiscal_year_raw = request.query_params.get("fiscal_year", "2024")
        mode = request.query_params.get("mode", "local_builtin")
        api_key: Optional[str] = request.query_params.get("api_key")
        model_name: Optional[str] = request.query_params.get("model_name")
        report_id_custom: Optional[str] = request.query_params.get("report_id")

        pages: List[Dict[str, Any]] = []
        source_file_bytes: Optional[bytes] = None
        source_filename: Optional[str] = None
        source_media_type: Optional[str] = None
        clear_source_file = True

        if "application/json" in content_type:
            body = await request.json()
            if not isinstance(body, dict):
                raise HTTPException(status_code=400, detail="JSON body must be an object.")
            ticker = str(body.get("ticker") or ticker).strip().upper()
            company_name = str(body.get("company_name") or company_name).strip()
            industry_id = str(body.get("industry_id") or industry_id).strip().upper()
            fiscal_year_raw = str(body.get("fiscal_year") or fiscal_year_raw)
            mode = str(body.get("mode") or mode)
            api_key = body.get("api_key") or api_key
            model_name = body.get("model_name") or model_name
            report_id_custom = body.get("report_id") or report_id_custom

            if isinstance(body.get("pages"), list) and body["pages"]:
                for idx, p in enumerate(body["pages"], start=1):
                    if isinstance(p, dict):
                        txt = str(p.get("clean_text") or p.get("raw_text") or p.get("text") or "")
                        pages.append(
                            {
                                "page_no": int(p.get("page_no", idx)),
                                "raw_text": str(p.get("raw_text") or txt),
                                "clean_text": txt,
                                "section_title": str(p.get("section_title") or f"Trang {idx}"),
                                "is_ocr": bool(p.get("is_ocr", False)),
                                "ocr_confidence": p.get("ocr_confidence"),
                            }
                        )
                    elif isinstance(p, str):
                        pages.append(
                            {
                                "page_no": idx,
                                "raw_text": p,
                                "clean_text": p,
                                "section_title": f"Trang {idx}",
                                "is_ocr": False,
                                "ocr_confidence": None,
                            }
                        )
                if not any((p.get("clean_text") or p.get("raw_text") or "").strip() for p in pages):
                    raise HTTPException(status_code=400, detail=EMPTY_UPLOAD_ERROR_DETAIL)
            else:
                raw_text = str(body.get("raw_text") or body.get("text") or body.get("content") or "")
                if not raw_text.strip():
                    raise HTTPException(status_code=400, detail=EMPTY_UPLOAD_ERROR_DETAIL)
                pages = extract_pages_from_pdf(raw_text.encode("utf-8"), filename="upload.txt")
        else:
            form = await request.form()
            ticker = str(form.get("ticker") or ticker).strip().upper()
            company_name = str(form.get("company_name") or company_name).strip()
            industry_id = str(form.get("industry_id") or industry_id).strip().upper()
            fiscal_year_raw = str(form.get("fiscal_year") or fiscal_year_raw)
            mode = str(form.get("mode") or mode)
            api_key = str(form.get("api_key")) if form.get("api_key") else api_key
            model_name = str(form.get("model_name")) if form.get("model_name") else model_name
            report_id_custom = str(form.get("report_id")) if form.get("report_id") else report_id_custom

            upload_file = form.get("file")
            raw_text_field = form.get("raw_text") or form.get("text") or form.get("content")
            raw_text_str = str(raw_text_field or "").strip()

            file_bytes = b""
            filename = "report.pdf"
            if upload_file is not None and hasattr(upload_file, "read"):
                file_bytes = await upload_file.read()
                filename = getattr(upload_file, "filename", "report.pdf") or "report.pdf"
            elif isinstance(upload_file, (bytes, bytearray)) and upload_file:
                file_bytes = bytes(upload_file)
                filename = "upload.txt"
            elif isinstance(upload_file, str) and upload_file.strip():
                file_bytes = upload_file.encode("utf-8")
                filename = "upload.txt"

            if file_bytes:
                source_file_bytes = bytes(file_bytes)
                source_filename = Path(str(filename or "report.pdf")).name or "report.pdf"
                source_media_type = infer_document_media_type(source_filename, source_file_bytes)
                clear_source_file = False
                pages = extract_pages_from_pdf(file_bytes, filename=filename)
            elif raw_text_str:
                clear_source_file = True
                pages = extract_pages_from_pdf(raw_text_str.encode("utf-8"), filename="upload.txt")
            else:
                raise HTTPException(status_code=400, detail=EMPTY_UPLOAD_ERROR_DETAIL)

        try:
            fiscal_year = int(fiscal_year_raw)
        except ValueError:
            fiscal_year = 2024

        if industry_id not in ("NH", "CN", "SX"):
            industry_id = "CN"

        report_id = report_id_custom or f"{ticker}_{fiscal_year}"
        metadata = {
            "report_id": report_id,
            "ticker": ticker,
            "company_name": company_name,
            "industry_id": industry_id,
            "fiscal_year": fiscal_year,
        }
        llm_config = {"api_key": api_key, "model_name": model_name} if (api_key or model_name) else None

        result_dict = analyze_report_pipeline(
            pages=pages,
            metadata=metadata,
            mode=mode,
            llm_config=llm_config,
        )
        return save_analyzed_report(
            result_dict=result_dict,
            pages=pages,
            source_file_bytes=source_file_bytes,
            source_filename=source_filename,
            source_media_type=source_media_type,
            clear_source_file=clear_source_file,
        )

    @app.get("/api/reports")
    async def api_get_reports() -> List[Dict[str, Any]]:
        ensure_ready()
        return get_all_reports_summary()

    @app.get("/api/reports/{report_id}")
    async def api_get_report_detail(report_id: str) -> Dict[str, Any]:
        ensure_ready()
        detail = get_report_detail(report_id)
        if not detail:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy báo cáo '{report_id}'.")
        return detail

    @app.post("/api/reports/{report_id}/review")
    async def api_review_report(report_id: str, request: Request) -> Dict[str, Any]:
        ensure_ready()
        try:
            body = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}")

        reviewer_name = "Chuyên gia đánh giá"
        reviews: List[Dict[str, Any]] = []

        if isinstance(body, dict):
            reviewer_name = str(body.get("reviewer_name") or reviewer_name).strip() or "Chuyên gia đánh giá"
            if isinstance(body.get("reviews"), list):
                reviews = body["reviews"]
            elif "field_code" in body:
                reviews = [body]
        elif isinstance(body, list):
            reviews = body

        try:
            return update_expert_review(
                report_id=report_id,
                reviews=reviews,
                reviewer_name=reviewer_name,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
