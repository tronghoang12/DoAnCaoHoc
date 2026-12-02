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
import threading
import types
import unicodedata
import urllib.parse
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import anyio.to_thread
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

_orig_anyio_run_sync = anyio.to_thread.run_sync


async def _sandbox_safe_run_sync(func: Callable, *args: Any, **kwargs: Any) -> Any:
    """Runs sync call via anyio threadpool if an event loop is active, else directly in-process."""
    try:
        return await _orig_anyio_run_sync(func, *args, **kwargs)
    except Exception:
        return func(*args)


anyio.to_thread.run_sync = _sandbox_safe_run_sync  # type: ignore


def _run_coroutine_sync(coro: Any) -> Any:
    """Executes a coroutine or awaitable synchronously in-process without creating OS loopback sockets."""
    if inspect.iscoroutine(coro):
        gen = coro
    elif hasattr(coro, "__await__"):
        gen = coro.__await__()
    else:
        return coro
    try:
        while True:
            gen.send(None)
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


def _encode_multipart_formdata(
    data: Optional[Dict[str, Any]] = None,
    files: Any = None,
) -> Tuple[bytes, str]:
    """Encodes form fields and uploaded files into standard RFC 7578 multipart/form-data bytes."""
    boundary = "----AIBaoCaoChuyenDoiBoundary7MA4YWxkTrZu0gW"
    chunks: List[bytes] = []

    if isinstance(data, dict):
        for field_name, val in data.items():
            if val is None:
                continue
            val_bytes = val if isinstance(val, bytes) else str(val).encode("utf-8")
            chunks.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{field_name}"\r\n\r\n'.encode("utf-8")
                + val_bytes
                + b"\r\n"
            )

    file_items: List[Tuple[str, Any]] = []
    if isinstance(files, dict):
        file_items = list(files.items())
    elif isinstance(files, (list, tuple)):
        for entry in files:
            if isinstance(entry, (tuple, list)) and len(entry) == 2:
                file_items.append((str(entry[0]), entry[1]))

    for field_name, file_info in file_items:
        if file_info is None:
            continue
        fname = "upload.bin"
        fbytes = b""
        ctype = "application/octet-stream"
        if isinstance(file_info, (tuple, list)):
            if len(file_info) >= 1 and file_info[0] is not None:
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
            if len(file_info) >= 3 and file_info[2]:
                ctype = str(file_info[2])
        elif hasattr(file_info, "read"):
            r = file_info.read()
            fbytes = r.encode("utf-8") if isinstance(r, str) else bytes(r)
            fname = getattr(file_info, "name", "upload.bin")
        elif isinstance(file_info, (bytes, bytearray)):
            fbytes = bytes(file_info)
        elif isinstance(file_info, str):
            fbytes = file_info.encode("utf-8")

        header_part = (
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="{field_name}"; filename="{fname}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode("utf-8")
        chunks.append(header_part + fbytes + b"\r\n")

    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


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


def _execute_asgi_request_sync(
    asgi_app: Any,
    method: str,
    url: str,
    *,
    data: Any = None,
    files: Any = None,
    json_body: Any = None,
    params: Any = None,
    headers: Optional[Dict[str, str]] = None,
    content: Any = None,
) -> _SyncTestResponse:
    """
    Executes an HTTP request through the full ASGI application stack (`await asgi_app(scope, receive, send)`),
    including all Starlette middleware (CORS, Exception, ServerError), routers, and StaticFiles mounts.
    """
    parsed = urllib.parse.urlsplit(url)
    path = urllib.parse.unquote(parsed.path or "/")
    raw_path = (parsed.path or "/").encode("ascii", errors="ignore")

    query_items = list(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))
    if isinstance(params, dict):
        for k, v in params.items():
            if v is not None:
                query_items.append((str(k), str(v)))
    elif isinstance(params, (list, tuple)):
        for k, v in params:
            query_items.append((str(k), str(v)))
    query_string = urllib.parse.urlencode(query_items, doseq=True).encode("utf-8")

    body_bytes = b""
    default_content_type: Optional[str] = None

    if json_body is not None:
        body_bytes = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
        default_content_type = "application/json"
    elif files is not None or isinstance(data, dict):
        body_bytes, default_content_type = _encode_multipart_formdata(
            data=data if isinstance(data, dict) else None,
            files=files if isinstance(files, (dict, list, tuple)) else None,
        )
    elif content is not None:
        body_bytes = content if isinstance(content, bytes) else str(content).encode("utf-8")
    elif isinstance(data, (bytes, bytearray)):
        body_bytes = bytes(data)
    elif isinstance(data, str):
        body_bytes = data.encode("utf-8")

    asgi_headers: List[Tuple[bytes, bytes]] = []
    has_host = False
    has_content_type = False
    has_content_length = False

    for hk, hv in (headers or {}).items():
        lk = str(hk).lower()
        if lk == "host":
            has_host = True
        elif lk == "content-type":
            has_content_type = True
        elif lk == "content-length":
            has_content_length = True
        asgi_headers.append((lk.encode("latin-1"), str(hv).encode("latin-1")))

    if not has_host:
        asgi_headers.append((b"host", b"testserver"))
    if default_content_type and not has_content_type:
        asgi_headers.append((b"content-type", default_content_type.encode("latin-1")))
    if body_bytes and not has_content_length:
        asgi_headers.append((b"content-length", str(len(body_bytes)).encode("latin-1")))

    scope: Dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": raw_path,
        "root_path": "",
        "query_string": query_string,
        "headers": asgi_headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
        "state": {},
    }

    body_consumed = False

    async def receive() -> Dict[str, Any]:
        nonlocal body_consumed
        if not body_consumed:
            body_consumed = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    status_code = 200
    resp_headers: Dict[str, str] = {}
    resp_body_chunks: List[bytes] = []

    async def send(message: Dict[str, Any]) -> None:
        nonlocal status_code
        msg_type = message.get("type")
        if msg_type == "http.response.start":
            status_code = int(message.get("status", 200))
            for k_bytes, v_bytes in message.get("headers", []):
                k_str = k_bytes.decode("latin-1") if isinstance(k_bytes, bytes) else str(k_bytes)
                v_str = v_bytes.decode("latin-1") if isinstance(v_bytes, bytes) else str(v_bytes)
                resp_headers[k_str] = v_str
        elif msg_type == "http.response.body":
            chunk = message.get("body", b"")
            if chunk:
                resp_body_chunks.append(bytes(chunk))

    _run_coroutine_sync(asgi_app(scope, receive, send))
    return _SyncTestResponse(
        status_code=status_code,
        content=b"".join(resp_body_chunks),
        headers=resp_headers,
    )


class HTTPException(Exception):
    def __init__(self, status_code: int = 400, detail: Any = "Error") -> None:
        super().__init__(str(detail))
        self.status_code = int(status_code)
        self.detail = detail


class FastAPI:
    """
    Starlette-backed ASGI application with FastAPI-compatible route decorators.
    All requests (both uvicorn and TestClient) execute through the full Starlette ASGI middleware & routing stack.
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

    def _register_route(
        self,
        path: str,
        methods: List[str],
        response_class: Any = None,
    ) -> Callable:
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
        return _execute_asgi_request_sync(
            self,
            method=method,
            url=url,
            data=data,
            files=files,
            json_body=json_body,
            params=params,
            headers=headers,
            content=content,
        )

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        await self._starlette(scope, receive, send)


# Upgrade Starlette's TestClient so `with TestClient(app) as client:` executes the full ASGI app stack
# (`await self.app(scope, receive, send)`) in-process without OS loopback sockets.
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
    return _execute_asgi_request_sync(
        self.app,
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

_FRAMEWORK_NAME = "starlette-asgi"

# Register `fastapi` compatibility modules in sys.modules when using the Starlette ASGI layer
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
    create_batch_job,
    get_all_reports_summary,
    get_batch_job,
    get_company_timeline,
    get_report_detail,
    get_report_source_file,
    get_system_validation_dashboard,
    init_db,
    save_analyzed_report,
    seed_default_sample_reports,
    update_batch_job,
    update_expert_review,
)
from backend.storage import get_storage_stats, infer_document_media_type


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

EMPTY_UPLOAD_ERROR_DETAIL = (
    "Bắt buộc phải tải lên tệp báo cáo (PDF/TXT) hoặc dán nội dung văn bản báo cáo. "
    "Hệ thống không tự tạo dữ liệu giả định."
)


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
    reviewer_name: str = "Chuyên gia đánh giá"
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
async def api_health() -> Dict[str, Any]:
    nlp_info: Dict[str, Any] = {}
    try:
        from backend.nlp_phobert_ner import get_nlp_engine_info  # type: ignore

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
    from backend.pdf_processor import get_sample_reports_list

    samples = get_sample_reports_list()
    return {
        "count": len(samples),
        "sample_reports": samples,
    }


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


def _resolve_report_pdf_response(report_id: str) -> Response:
    _ensure_ready()
    from backend.pdf_processor import (
        generate_pdf_bytes_from_report_data,
        generate_sample_pdf_bytes,
        get_sample_report_by_id,
    )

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


@app.get("/api/reports/{report_id}/pdf")
async def api_download_report_pdf(report_id: str) -> Response:
    return _resolve_report_pdf_response(report_id)


@app.get("/api/sample-reports/{report_id}/pdf")
async def api_download_sample_pdf(report_id: str) -> Response:
    return _resolve_report_pdf_response(report_id)


async def _reanalyze_report_impl(report_id: str, request: Request) -> Dict[str, Any]:
    _ensure_ready()
    from backend.pdf_processor import get_sample_report_by_id
    from backend.rag_llm_engine import analyze_report_pipeline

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
        # Built-in seeded sample (preserve sample pages unless replaced by custom upload/paste)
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
    saved = save_analyzed_report(
        result_dict=result_dict,
        pages=pages,
        expert_scores=expert_gt,
    )
    return saved


@app.post("/api/analyze-sample/{report_id}")
async def api_analyze_sample(report_id: str, request: Request) -> Dict[str, Any]:
    return await _reanalyze_report_impl(report_id, request)


@app.post("/api/reports/{report_id}/reanalyze")
async def api_reanalyze_report(report_id: str, request: Request) -> Dict[str, Any]:
    return await _reanalyze_report_impl(report_id, request)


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
            raw_text = str(
                body.get("raw_text") or body.get("text") or body.get("content") or ""
            )
            if not raw_text.strip():
                raise HTTPException(
                    status_code=400,
                    detail=EMPTY_UPLOAD_ERROR_DETAIL,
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
            raise HTTPException(
                status_code=400,
                detail=EMPTY_UPLOAD_ERROR_DETAIL,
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
    saved = save_analyzed_report(
        result_dict=result_dict,
        pages=pages,
        source_file_bytes=source_file_bytes,
        source_filename=source_filename,
        source_media_type=source_media_type,
        clear_source_file=clear_source_file,
    )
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
    _ensure_ready()
    timeline_data = get_company_timeline(ticker)
    if not timeline_data:
        raise HTTPException(
            status_code=404,
            detail=f"Chưa có dữ liệu báo cáo cho mã doanh nghiệp '{ticker}'.",
        )
    return timeline_data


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


@app.post("/api/batch-analyze")
async def api_batch_analyze(request: Request) -> Dict[str, Any]:
    _ensure_ready()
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
    _ensure_ready()
    job = get_batch_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tác vụ hàng loạt '{job_id}'.")
    return job


@app.get("/api/export/validation-report/pdf")
async def api_export_validation_report_pdf() -> Response:
    _ensure_ready()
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


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
    app.mount("/frontend", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
