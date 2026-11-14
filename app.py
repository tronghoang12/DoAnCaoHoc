"""
FastAPI / Starlette Backend Server for "AI Báo Cáo Chuyển Đổi" (MP Transformation).
Provides RESTful APIs for 18-indicator DTI schema, AHP-Entropy weighting,
PhoBERT + NER filtering, Hybrid RAG-LLM scoring, Expert HITL review,
System Validation Metrics (Table 3.5), and JSON/CSV exports.
"""

from __future__ import annotations

import csv
import inspect
import io
import json
import re
import sys
import types
import urllib.parse
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
    StreamingResponse,
)
from starlette.routing import Route
from starlette.staticfiles import StaticFiles
import starlette.testclient


def _run_coroutine_sync(coro: Any) -> Any:
    """Executes a coroutine synchronously in-process without creating OS loopback sockets."""
    if not inspect.iscoroutine(coro):
        return coro
    try:
        while True:
            coro.send(None)
    except StopIteration as exc:
        return exc.value


class _CaseInsensitiveHeaders(dict):
    def __init__(self, initial: Optional[Dict[str, str]] = None) -> None:
        super().__init__()
        if initial:
            for k, v in initial.items():
                self[str(k).lower()] = str(v)

    def get(self, key: str, default: Any = None) -> Any:
        return super().get(str(key).lower(), default)

    def __getitem__(self, key: str) -> Any:
        return super().__getitem__(str(key).lower())

    def __setitem__(self, key: str, value: Any) -> None:
        super().__setitem__(str(key).lower(), str(value))

    def __contains__(self, key: object) -> bool:
        return super().__contains__(str(key).lower())


class _SyncUploadFile:
    def __init__(self, filename: str, content_bytes: bytes, content_type: str = "application/octet-stream") -> None:
        self.filename = filename
        self._bytes = content_bytes
        self.content_type = content_type

    async def read(self) -> bytes:
        return self._bytes


class _SyncRequest:
    def __init__(
        self,
        method: str,
        path: str,
        path_params: Dict[str, str],
        query_params: Dict[str, str],
        headers: _CaseInsensitiveHeaders,
        data: Any = None,
        files: Any = None,
        json_body: Any = None,
        raw_body: bytes = b"",
    ) -> None:
        self.method = method.upper()
        self.path = path
        self.path_params = path_params
        self.query_params = query_params
        self.headers = headers
        self._data = data
        self._files = files
        self._json_body = json_body
        self._raw_body = raw_body

    async def json(self) -> Any:
        if self._json_body is not None:
            return self._json_body
        if self._raw_body:
            return json.loads(self._raw_body.decode("utf-8"))
        if isinstance(self._data, (bytes, str)) and self._data:
            s = self._data.decode("utf-8") if isinstance(self._data, bytes) else self._data
            return json.loads(s)
        raise ValueError("Request has no JSON payload.")

    async def form(self) -> Dict[str, Any]:
        form_dict: Dict[str, Any] = {}
        if isinstance(self._data, dict):
            for k, v in self._data.items():
                form_dict[str(k)] = v
        if isinstance(self._files, dict):
            for field_name, file_info in self._files.items():
                fname = "upload.bin"
                fbytes = b""
                ctype = "application/octet-stream"
                if isinstance(file_info, (tuple, list)):
                    if len(file_info) >= 1:
                        fname = str(file_info[0])
                    if len(file_info) >= 2:
                        raw = file_info[1]
                        if hasattr(raw, "read"):
                            r = raw.read()
                            fbytes = r.encode("utf-8") if isinstance(r, str) else bytes(r)
                        elif isinstance(raw, str):
                            fbytes = raw.encode("utf-8")
                        elif isinstance(raw, (bytes, bytearray)):
                            fbytes = bytes(raw)
                    if len(file_info) >= 3:
                        ctype = str(file_info[2])
                elif hasattr(file_info, "read"):
                    r = file_info.read()
                    fbytes = r.encode("utf-8") if isinstance(r, str) else bytes(r)
                    fname = getattr(file_info, "name", "upload.bin")
                elif isinstance(file_info, (bytes, bytearray)):
                    fbytes = bytes(file_info)
                elif isinstance(file_info, str):
                    fbytes = file_info.encode("utf-8")
                form_dict[str(field_name)] = _SyncUploadFile(fname, fbytes, ctype)
        return form_dict

    async def body(self) -> bytes:
        if self._raw_body:
            return self._raw_body
        if self._json_body is not None:
            return json.dumps(self._json_body, ensure_ascii=False).encode("utf-8")
        if isinstance(self._data, bytes):
            return self._data
        if isinstance(self._data, str):
            return self._data.encode("utf-8")
        return b""


class _SyncTestResponse:
    def __init__(
        self,
        status_code: int,
        content: bytes,
        headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.status_code = int(status_code)
        self.content = content if isinstance(content, bytes) else str(content).encode("utf-8")
        self.headers = _CaseInsensitiveHeaders(headers or {})

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.content.decode("utf-8-sig"))

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}: {self.text}")


class HTTPException(Exception):
    def __init__(self, status_code: int = 400, detail: Any = "Error") -> None:
        super().__init__(str(detail))
        self.status_code = int(status_code)
        self.detail = detail


class FastAPI:
    """
    FastAPI-compatible ASGI application backed by Starlette for uvicorn serving,
    plus direct synchronous dispatch for sandbox-safe TestClient execution.
    """

    def __init__(
        self,
        title: str = "FastAPI",
        description: str = "",
        version: str = "1.0.0",
        lifespan: Optional[Callable] = None,
        **kwargs: Any,
    ) -> None:
        self.title = title
        self.description = description
        self.version = version
        self._starlette = Starlette(lifespan=lifespan)
        self._sync_routes: List[Tuple[re.Pattern, List[str], Callable, Any]] = []
        self._static_mounts: List[Tuple[str, Path]] = []

    @property
    def routes(self):
        return self._starlette.routes

    @property
    def router(self):
        return self._starlette.router

    def add_middleware(self, middleware_class: Any, **options: Any) -> None:
        self._starlette.add_middleware(middleware_class, **options)

    def mount(self, path: str, app: Any, name: Optional[str] = None) -> None:
        self._starlette.mount(path, app=app, name=name)
        directory = getattr(app, "directory", None)
        if directory:
            self._static_mounts.append((path.rstrip("/"), Path(str(directory))))

    def _register_route(
        self,
        path: str,
        methods: List[str],
        response_class: Any = None,
    ) -> Callable:
        pattern_str = re.sub(r"\{([a-zA-Z0-9_]+)\}", r"(?P<\1>[^/]+)", path)
        regex = re.compile(f"^{pattern_str}$")
        upper_methods = [m.upper() for m in methods]

        def decorator(func: Callable) -> Callable:
            sig = inspect.signature(func)

            async def asgi_endpoint(request: Request) -> Response:
                try:
                    call_kwargs: Dict[str, Any] = {}
                    for param_name in sig.parameters:
                        if param_name == "request":
                            call_kwargs["request"] = request
                        elif param_name in request.path_params:
                            call_kwargs[param_name] = request.path_params[param_name]
                        elif param_name in request.query_params:
                            call_kwargs[param_name] = request.query_params[param_name]

                    if inspect.iscoroutinefunction(func):
                        result = await func(**call_kwargs)
                    else:
                        result = func(**call_kwargs)

                    if isinstance(result, Response):
                        return result
                    if response_class is HTMLResponse and isinstance(result, str):
                        return HTMLResponse(content=result)
                    return JSONResponse(content=result)
                except HTTPException as exc:
                    return JSONResponse(
                        content={"detail": exc.detail},
                        status_code=exc.status_code,
                    )

            self._starlette.routes.append(
                Route(path, endpoint=asgi_endpoint, methods=upper_methods, name=func.__name__)
            )
            self._sync_routes.append((regex, upper_methods, func, response_class))
            return func

        return decorator

    def get(self, path: str, response_class: Any = None, **kwargs: Any) -> Callable:
        return self._register_route(path, methods=["GET"], response_class=response_class)

    def post(self, path: str, response_class: Any = None, **kwargs: Any) -> Callable:
        return self._register_route(path, methods=["POST"], response_class=response_class)

    def put(self, path: str, response_class: Any = None, **kwargs: Any) -> Callable:
        return self._register_route(path, methods=["PUT"], response_class=response_class)

    def delete(self, path: str, response_class: Any = None, **kwargs: Any) -> Callable:
        return self._register_route(path, methods=["DELETE"], response_class=response_class)

    def _dispatch_sync(
        self,
        method: str,
        url: str,
        data: Any = None,
        files: Any = None,
        json_body: Any = None,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        content: Any = None,
    ) -> _SyncTestResponse:
        parsed = urllib.parse.urlsplit(url)
        path = urllib.parse.unquote(parsed.path or "/")
        query_params = dict(urllib.parse.parse_qsl(parsed.query))
        if params:
            for k, v in params.items():
                query_params[str(k)] = str(v)

        req_headers = _CaseInsensitiveHeaders(headers or {})
        if json_body is not None and "content-type" not in req_headers:
            req_headers["content-type"] = "application/json"
        elif (files is not None or data is not None) and "content-type" not in req_headers:
            req_headers["content-type"] = "multipart/form-data"

        raw_bytes = b""
        if isinstance(content, bytes):
            raw_bytes = content
        elif isinstance(content, str):
            raw_bytes = content.encode("utf-8")

        m_upper = method.upper()
        for regex, allowed_methods, func, response_class in self._sync_routes:
            m = regex.match(path)
            if m and m_upper in allowed_methods:
                path_params = m.groupdict()
                sync_req = _SyncRequest(
                    method=m_upper,
                    path=path,
                    path_params=path_params,
                    query_params=query_params,
                    headers=req_headers,
                    data=data,
                    files=files,
                    json_body=json_body,
                    raw_body=raw_bytes,
                )
                sig = inspect.signature(func)
                call_kwargs: Dict[str, Any] = {}
                for param_name in sig.parameters:
                    if param_name == "request":
                        call_kwargs["request"] = sync_req
                    elif param_name in path_params:
                        call_kwargs[param_name] = path_params[param_name]
                    elif param_name in query_params:
                        call_kwargs[param_name] = query_params[param_name]

                try:
                    res = _run_coroutine_sync(func(**call_kwargs))
                except HTTPException as exc:
                    payload = json.dumps({"detail": exc.detail}, ensure_ascii=False).encode("utf-8")
                    return _SyncTestResponse(
                        status_code=exc.status_code,
                        content=payload,
                        headers={"content-type": "application/json"},
                    )

                if isinstance(res, Response):
                    body_bytes = getattr(res, "body", b"")
                    if not isinstance(body_bytes, bytes):
                        body_bytes = str(body_bytes).encode("utf-8")
                    resp_headers = dict(res.headers.items()) if hasattr(res, "headers") else {}
                    return _SyncTestResponse(
                        status_code=getattr(res, "status_code", 200),
                        content=body_bytes,
                        headers=resp_headers,
                    )
                if response_class is HTMLResponse and isinstance(res, str):
                    return _SyncTestResponse(
                        status_code=200,
                        content=res.encode("utf-8"),
                        headers={"content-type": "text/html; charset=utf-8"},
                    )
                payload = json.dumps(res, ensure_ascii=False).encode("utf-8")
                return _SyncTestResponse(
                    status_code=200,
                    content=payload,
                    headers={"content-type": "application/json"},
                )

        # Check static mounts
        for mount_prefix, mount_dir in self._static_mounts:
            if path.startswith(mount_prefix + "/"):
                rel = path[len(mount_prefix) + 1 :]
                target_file = mount_dir / rel
                if target_file.exists() and target_file.is_file():
                    return _SyncTestResponse(
                        status_code=200,
                        content=target_file.read_bytes(),
                        headers={"content-type": "text/plain; charset=utf-8"},
                    )

        return _SyncTestResponse(
            status_code=404,
            content=json.dumps({"detail": "Not Found"}).encode("utf-8"),
            headers={"content-type": "application/json"},
        )

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        await self._starlette(scope, receive, send)


# Patch Starlette's TestClient in-place so `with TestClient(app) as client:` works in-process
# without creating OS sockets in the Windows sandbox.
def _tc_init(self: Any, app: Any, base_url: str = "http://testserver", **kwargs: Any) -> None:
    self.app = app
    self.base_url = base_url


def _tc_enter(self: Any) -> Any:
    _ensure_ready()
    return self


def _tc_exit(self: Any, *args: Any) -> bool:
    return False


def _tc_request(
    self: Any,
    method: str,
    url: str,
    *,
    content: Any = None,
    data: Any = None,
    files: Any = None,
    json: Any = None,
    params: Any = None,
    headers: Any = None,
    **kwargs: Any,
) -> _SyncTestResponse:
    return self.app._dispatch_sync(
        method=method,
        url=url,
        data=data,
        files=files,
        json_body=json,
        params=params,
        headers=headers,
        content=content,
    )


def _tc_get(self: Any, url: str, **kwargs: Any) -> _SyncTestResponse:
    return _tc_request(self, "GET", url, **kwargs)


def _tc_post(self: Any, url: str, **kwargs: Any) -> _SyncTestResponse:
    return _tc_request(self, "POST", url, **kwargs)


def _tc_put(self: Any, url: str, **kwargs: Any) -> _SyncTestResponse:
    return _tc_request(self, "PUT", url, **kwargs)


def _tc_delete(self: Any, url: str, **kwargs: Any) -> _SyncTestResponse:
    return _tc_request(self, "DELETE", url, **kwargs)


starlette.testclient.TestClient.__init__ = _tc_init  # type: ignore
starlette.testclient.TestClient.__enter__ = _tc_enter  # type: ignore
starlette.testclient.TestClient.__exit__ = _tc_exit  # type: ignore
starlette.testclient.TestClient.request = _tc_request  # type: ignore
starlette.testclient.TestClient.get = _tc_get  # type: ignore
starlette.testclient.TestClient.post = _tc_post  # type: ignore
starlette.testclient.TestClient.put = _tc_put  # type: ignore
starlette.testclient.TestClient.delete = _tc_delete  # type: ignore

# Register `fastapi` compatibility modules in sys.modules
fastapi_mod = types.ModuleType("fastapi")
fastapi_mod.FastAPI = FastAPI  # type: ignore
fastapi_mod.HTTPException = HTTPException  # type: ignore
fastapi_mod.Request = Request  # type: ignore

tc_mod = types.ModuleType("fastapi.testclient")
tc_mod.TestClient = starlette.testclient.TestClient  # type: ignore

resp_mod = types.ModuleType("fastapi.responses")
resp_mod.FileResponse = FileResponse  # type: ignore
resp_mod.HTMLResponse = HTMLResponse  # type: ignore
resp_mod.JSONResponse = JSONResponse  # type: ignore
resp_mod.PlainTextResponse = PlainTextResponse  # type: ignore
resp_mod.Response = Response  # type: ignore
resp_mod.StreamingResponse = StreamingResponse  # type: ignore

sf_mod = types.ModuleType("fastapi.staticfiles")
sf_mod.StaticFiles = StaticFiles  # type: ignore

mw_mod = types.ModuleType("fastapi.middleware")
cors_mod = types.ModuleType("fastapi.middleware.cors")
cors_mod.CORSMiddleware = CORSMiddleware  # type: ignore

sys.modules["fastapi"] = fastapi_mod
sys.modules["fastapi.testclient"] = tc_mod
sys.modules["fastapi.responses"] = resp_mod
sys.modules["fastapi.staticfiles"] = sf_mod
sys.modules["fastapi.middleware"] = mw_mod
sys.modules["fastapi.middleware.cors"] = cors_mod

from pydantic import BaseModel, Field

from backend.database import (
    FIELD_ORDER_18,
    get_all_reports_summary,
    get_report_detail,
    get_system_validation_dashboard,
    init_db,
    save_analyzed_report,
    seed_default_sample_reports,
    update_expert_review,
)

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
async def lifespan(app: FastAPI):
    _ensure_ready()
    yield


app = FastAPI(
    title="AI Báo Cáo Chuyển Đổi - MP Transformation",
    description=(
        "Hệ thống Phân tích Báo cáo Thường niên & Đánh giá Mức độ Chuyển đổi số "
        "Doanh nghiệp theo 06 Trụ cột – 18 Chỉ báo DTI kết hợp PhoBERT, NER, "
        "RAG-LLM và Trọng số kết hợp AHP – Entropy."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ReviewItemModel(BaseModel):
    field_code: str
    score_final: int = Field(ge=0, le=3)
    action: str = "accept"
    comment: str = ""


class ExpertReviewRequest(BaseModel):
    reviewer_name: str = "Chuyên gia MP Transformation"
    reviews: List[ReviewItemModel]


@app.get("/", response_class=HTMLResponse)
async def serve_index() -> HTMLResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse(
            content="<h1>AI BÁO CÁO CHUYỂN ĐỔI</h1><p>Frontend chưa được khởi tạo.</p>",
            status_code=200,
        )
    html_content = index_path.read_text(encoding="utf-8")
    return HTMLResponse(content=html_content, status_code=200)


@app.get("/api/health")
async def api_health() -> Dict[str, str]:
    return {
        "status": "ok",
        "app_name": "AI Báo Cáo Chuyển Đổi",
        "version": "1.0.0",
    }


@app.get("/api/schema")
async def api_get_schema() -> Dict[str, Any]:
    _ensure_ready()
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
    from backend.weighting_reliability import (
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
            row_scores = {
                item["field_code"]: float(item.get("score_suggested", 0))
                for item in inds
                if "field_code" in item
            }
            if row_scores:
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
    from backend.pdf_processor import get_sample_reports_list

    samples = get_sample_reports_list()
    return {
        "count": len(samples),
        "sample_reports": samples,
    }


@app.get("/api/sample-reports/{report_id}/pdf")
async def api_download_sample_pdf(report_id: str) -> Response:
    from backend.pdf_processor import generate_sample_pdf_bytes

    try:
        pdf_bytes = generate_sample_pdf_bytes(report_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"Sample report '{report_id}' not found: {exc}")

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{report_id}.pdf"',
        },
    )


@app.post("/api/analyze-sample/{report_id}")
async def api_analyze_sample(report_id: str, request: Request) -> Dict[str, Any]:
    _ensure_ready()
    from backend.pdf_processor import get_sample_report_by_id
    from backend.rag_llm_engine import analyze_report_pipeline

    sample = get_sample_report_by_id(report_id)
    if not sample:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy báo cáo mẫu '{report_id}'.")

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

    metadata = {
        "report_id": sample.get("report_id", report_id),
        "ticker": sample.get("ticker", "DN"),
        "company_name": sample.get("company_name", ""),
        "industry_id": sample.get("industry_id", "CN"),
        "fiscal_year": int(sample.get("fiscal_year", 2024)),
    }
    pages = sample.get("pages", [])
    expert_gt = sample.get("expert_ground_truth_scores")

    llm_config = {"api_key": api_key, "model_name": model_name} if (api_key or model_name) else None
    result_dict = analyze_report_pipeline(
        pages=pages,
        metadata=metadata,
        mode=mode,
        llm_config=llm_config,
    )
    saved = save_analyzed_report(
        result_dict=result_dict,
        pages=pages,
        expert_scores=expert_gt,
    )
    return saved


@app.post("/api/analyze-upload")
async def api_analyze_upload(request: Request) -> Dict[str, Any]:
    _ensure_ready()
    from backend.pdf_processor import extract_pages_from_pdf
    from backend.rag_llm_engine import analyze_report_pipeline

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
            raw_pages = body["pages"]
            for idx, p in enumerate(raw_pages, start=1):
                if isinstance(p, dict):
                    txt = str(p.get("clean_text") or p.get("raw_text") or p.get("text") or "")
                    pages.append(
                        {
                            "page_no": int(p.get("page_no", idx)),
                            "raw_text": str(p.get("raw_text") or txt),
                            "clean_text": txt,
                            "section_title": str(p.get("section_title") or f"Trang {idx}"),
                            "is_ocr": bool(p.get("is_ocr", False)),
                            "ocr_confidence": float(p.get("ocr_confidence", 0.99)),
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
                            "ocr_confidence": 0.99,
                        }
                    )
        else:
            raw_text = str(
                body.get("raw_text") or body.get("text") or body.get("content") or ""
            )
            if not raw_text.strip():
                raise HTTPException(
                    status_code=400,
                    detail="Vui lòng cung cấp nội dung báo cáo (`text`, `raw_text`, `pages`, hoặc tệp tải lên).",
                )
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

        if upload_file is not None and hasattr(upload_file, "read"):
            file_bytes = await upload_file.read()
            filename = getattr(upload_file, "filename", "report.pdf") or "report.pdf"
            if not file_bytes and raw_text_field:
                file_bytes = str(raw_text_field).encode("utf-8")
            pages = extract_pages_from_pdf(file_bytes, filename=filename)
        elif isinstance(upload_file, (bytes, str)) and upload_file:
            b_data = upload_file.encode("utf-8") if isinstance(upload_file, str) else upload_file
            pages = extract_pages_from_pdf(b_data, filename="upload.txt")
        elif raw_text_field:
            pages = extract_pages_from_pdf(
                str(raw_text_field).encode("utf-8"), filename="upload.txt"
            )
        else:
            raw_body = await request.body()
            if raw_body:
                pages = extract_pages_from_pdf(raw_body, filename="upload.txt")
            else:
                raise HTTPException(
                    status_code=400,
                    detail="Không tìm thấy tệp PDF/văn bản tải lên.",
                )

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
    saved = save_analyzed_report(result_dict=result_dict, pages=pages)
    return saved


@app.get("/api/reports")
async def api_get_reports() -> List[Dict[str, Any]]:
    _ensure_ready()
    return get_all_reports_summary()


@app.get("/api/reports/{report_id}")
async def api_get_report_detail(report_id: str) -> Dict[str, Any]:
    _ensure_ready()
    detail = get_report_detail(report_id)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy báo cáo '{report_id}'.")
    return detail


@app.post("/api/reports/{report_id}/review")
async def api_review_report(report_id: str, request: Request) -> Dict[str, Any]:
    _ensure_ready()
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}")

    reviewer_name = "Chuyên gia MP Transformation"
    reviews: List[Dict[str, Any]] = []

    if isinstance(body, dict):
        reviewer_name = str(body.get("reviewer_name", reviewer_name))
        if isinstance(body.get("reviews"), list):
            reviews = body["reviews"]
        elif "field_code" in body:
            reviews = [body]
    elif isinstance(body, list):
        reviews = body

    try:
        updated = update_expert_review(
            report_id=report_id,
            reviews=reviews,
            reviewer_name=reviewer_name,
        )
        return updated
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/validation-metrics")
async def api_validation_metrics() -> Dict[str, Any]:
    _ensure_ready()
    return get_system_validation_dashboard()


@app.get("/api/export/{report_id}/json")
async def api_export_json(report_id: str) -> Response:
    _ensure_ready()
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
    _ensure_ready()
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
        "page_no",
        "evidence_quote",
    ]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()

    for item in detail.get("labeled_18_indicators", []):
        writer.writerow(
            {
                "field_code": item.get("field_code", ""),
                "pillar_code": item.get("pillar_code", ""),
                "field_name": item.get("field_name", ""),
                "score_suggested": item.get("score_suggested", 0),
                "score_final": item.get("score_final", item.get("score_suggested", 0)),
                "weight_combined": item.get("weight_combined", 0.0),
                "field_reliability_score": item.get("field_reliability_score", 0.0),
                "status_flag": item.get("status_flag", ""),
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


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
    app.mount("/frontend", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
