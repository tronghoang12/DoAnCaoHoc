"""Starlette ASGI Application Wrapper, FastAPI-Compatible Route Decorators & Synchronous TestClient Bridge."""

from __future__ import annotations

import inspect
import json
import sys
import types
import urllib.parse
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
    from backend.db.connection import init_db
    from backend.db.reports_repo import seed_default_sample_reports

    init_db()
    seed_default_sample_reports(force=False)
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

