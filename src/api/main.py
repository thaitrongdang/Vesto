"""FastAPI application factory with pure ASGI security middleware, body-size guard, and lifespan."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import AsyncIterator, MutableMapping
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from qdrant_client import AsyncQdrantClient
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.agents.graph import build_vesto_graph, create_checkpointer
from src.agents.llm_factory import TieredLLMFactory
from src.api.dependencies import AppContainer
from src.api.routes import analysis, benchmarks, chart, documents, forensic, health, sectors
from src.api.worker_providers import build_live_worker_dependencies
from src.core.config import Settings, get_settings
from src.core.database import DatabaseManager, create_redis_client
from src.core.tracing import VestoTracer
from src.forensic.yoy_diff import (
    DiffSummarizerFn,
    ForensicYoYDiffEngine,
    GeminiDiffSummarizer,
    OpenAIDiffSummarizer,
)
from src.rag.hybrid_retriever import OpenAIEmbeddingClient

logger = structlog.get_logger(__name__)

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
MAX_REQUEST_BODY_BYTES = 26 * 1024 * 1024  # 26 MiB ceiling (25 MiB PDF + multipart overhead)


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str,
    details: Any | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id,
        }
    }
    if details is not None:
        body["error"]["details"] = details
    return JSONResponse(status_code=status_code, content=body, headers=headers)


class SecurityAndBodyLimitMiddleware:
    """Pure ASGI middleware for X-Request-ID validation, OWASP headers & pre-parser body caps.

    Avoids Starlette BaseHTTPMiddleware issues with SSE streaming and unhandled 500 responses.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        is_production: bool = False,
        max_body_bytes: int = MAX_REQUEST_BODY_BYTES,
    ) -> None:
        self._app = app
        self._is_production = is_production
        self._max_body_bytes = max_body_bytes

    def _build_security_headers(self, path: str, request_id: str) -> list[tuple[bytes, bytes]]:
        headers: list[tuple[bytes, bytes]] = [
            (b"x-request-id", request_id.encode("ascii")),
            (b"x-content-type-options", b"nosniff"),
            (b"x-frame-options", b"DENY"),
            (b"referrer-policy", b"strict-origin-when-cross-origin"),
            (b"permissions-policy", b"geolocation=(), microphone=(), camera=()"),
        ]
        if not path.startswith(("/docs", "/redoc", "/openapi.json")):
            headers.append(
                (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'")
            )
        if self._is_production:
            headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
        if path.startswith(("/api/v1/analyze", "/api/v1/chat", "/api/v1/filings")):
            headers.append((b"cache-control", b"no-store"))
        return headers

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        raw_headers = dict(scope.get("headers") or [])
        raw_req_id = raw_headers.get(b"x-request-id", b"").decode("latin-1").strip()
        request_id = raw_req_id if _REQUEST_ID_RE.fullmatch(raw_req_id) else str(uuid.uuid4())
        state: MutableMapping[str, Any] = scope.setdefault("state", {})
        state["request_id"] = request_id

        sec_headers = self._build_security_headers(path, request_id)

        # Reject declared oversized Content-Length before multipart spooling starts
        content_length_raw = raw_headers.get(b"content-length")
        if content_length_raw is not None:
            try:
                declared_len = int(content_length_raw.decode("ascii").strip())
            except ValueError:
                declared_len = -1
            if declared_len > self._max_body_bytes:
                payload = json.dumps(
                    {
                        "error": {
                            "code": "HTTP_413",
                            "message": "Request body exceeds maximum allowed size.",
                            "request_id": request_id,
                        }
                    }
                ).encode("utf-8")
                await send(
                    {
                        "type": "http.response.start",
                        "status": 413,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(payload)).encode("ascii")),
                            *sec_headers,
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": payload})
                return

        bytes_received = 0
        body_exceeded = False

        async def bounded_receive() -> Message:
            nonlocal bytes_received, body_exceeded
            message = await receive()
            if message["type"] == "http.request":
                chunk = message.get("body", b"")
                bytes_received += len(chunk)
                if bytes_received > self._max_body_bytes:
                    body_exceeded = True
                    return {"type": "http.request", "body": b"", "more_body": False}
            return message

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                existing = list(message.get("headers") or [])
                existing_keys = {k.lower() for k, _ in existing}
                for hdr_k, hdr_v in sec_headers:
                    if hdr_k not in existing_keys:
                        existing.append((hdr_k, hdr_v))
                message = {**message, "headers": existing}
            await send(message)

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            await self._app(scope, bounded_receive, send_with_headers)
            if body_exceeded:
                logger.warning(
                    "request_body_limit_exceeded", path=path, bytes_received=bytes_received
                )
        finally:
            structlog.contextvars.clear_contextvars()


async def _wire_production_container(
    stack: AsyncExitStack,
    settings: Settings,
) -> AppContainer:
    """Initialize DB, Qdrant, Redis, Langfuse, Forensic Diff, and optional LangGraph safely."""
    settings.validate_production_security()

    db = DatabaseManager(settings.async_database_url, echo=settings.debug)
    stack.push_async_callback(db.dispose)

    qdrant_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
    qdrant = AsyncQdrantClient(url=settings.qdrant_url, api_key=qdrant_key)
    stack.push_async_callback(qdrant.close)

    redis_client = create_redis_client(settings.redis_url)
    stack.push_async_callback(redis_client.aclose)

    tracer = VestoTracer.from_settings(settings)
    stack.callback(tracer.flush)

    embed_fn = None
    if settings.openai_api_key is not None:
        embed_client = OpenAIEmbeddingClient(
            api_key=settings.openai_api_key.get_secret_value(),
            model=settings.embedding_model,
        )
        stack.push_async_callback(embed_client.aclose)
        embed_fn = embed_client

    summarizer_fn: DiffSummarizerFn | None = None
    if settings.gemini_api_key is not None:
        gm_sum = GeminiDiffSummarizer(settings.gemini_api_key.get_secret_value())
        stack.push_async_callback(gm_sum.aclose)
        summarizer_fn = gm_sum
    elif settings.openai_api_key is not None:
        oa_sum = OpenAIDiffSummarizer(settings.openai_api_key.get_secret_value())
        stack.push_async_callback(oa_sum.aclose)
        summarizer_fn = oa_sum

    forensic_engine = ForensicYoYDiffEngine(
        db=db,
        embed_fn=embed_fn,
        summarizer_fn=summarizer_fn,
    )

    compiled_graph: Any | None = None
    try:
        factory = TieredLLMFactory(settings)
        tier1_invoker = factory.get_structured_invoker("tier1", temperature=0.0)
        tier2_synth = factory.get_structured_invoker("tier2", temperature=0.1)
        tier2_critic = factory.get_structured_invoker("tier2", temperature=0.0)
        checkpointer = await stack.enter_async_context(create_checkpointer(settings.postgres_url))
        worker_deps = build_live_worker_dependencies(
            db=db,
            settings=settings,
            qdrant=qdrant,
            embed_fn=embed_fn,
            tier1_invoker=tier1_invoker,
        )
        compiled_graph = build_vesto_graph(
            worker_deps=worker_deps,
            router_invoker=tier1_invoker,
            synthesizer_invoker=tier2_synth,
            critic_invoker=tier2_critic,
            checkpointer=checkpointer,
        )
    except Exception:
        logger.warning("langgraph_startup_unconfigured_or_deferred", exc_info=True)

    return AppContainer(
        settings=settings,
        db=db,
        qdrant=qdrant,
        redis=redis_client,
        tracer=tracer,
        graph=compiled_graph,
        forensic_diff_engine=forensic_engine,
    )


def create_app(
    *,
    settings: Settings | None = None,
    container: AppContainer | None = None,
) -> FastAPI:
    """Build the Vesto FastAPI application with injectable container for clean offline tests."""
    resolved_settings = (
        container.settings if container is not None else (settings or get_settings())
    )
    is_prod = resolved_settings.app_env == "production"

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if container is not None:
            app.state.container = container
            yield
            return

        async with AsyncExitStack() as stack:
            runtime_container = await _wire_production_container(stack, resolved_settings)
            app.state.container = runtime_container
            logger.info(
                "vesto_api_started",
                env=resolved_settings.app_env,
                version=resolved_settings.app_version,
                langfuse_enabled=bool(
                    runtime_container.tracer and runtime_container.tracer.enabled
                ),
                graph_ready=runtime_container.graph is not None,
            )
            yield
            logger.info("vesto_api_stopping")

    app = FastAPI(
        title="Vesto API — Vietnam Stock FA × TA Intelligence",
        version=resolved_settings.app_version,
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    if container is not None:
        app.state.container = container

    # Strict CORS allowlist (never '*' with allow_credentials=True)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-API-Key", "X-Request-ID"],
    )
    app.add_middleware(SecurityAndBodyLimitMiddleware, is_production=is_prod)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        code = f"HTTP_{exc.status_code}"
        message = str(exc.detail) if isinstance(exc.detail, str) else "Request failed"
        forward_headers = dict(exc.headers) if exc.headers else None
        return _error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            request_id=request_id,
            headers=forward_headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        safe_details = [
            {
                "loc": list(err.get("loc") or []),
                "msg": str(err.get("msg", "Invalid value")),
                "type": str(err.get("type", "value_error")),
            }
            for err in exc.errors()
        ]
        return _error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Invalid request parameters",
            request_id=request_id,
            details=safe_details,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        logger.error("unhandled_api_exception", request_id=request_id, exc_info=True)
        return _error_response(
            status_code=500,
            code="INTERNAL_SERVER_ERROR",
            message="An internal error occurred. Please retry or contact support with request_id.",
            request_id=request_id,
        )

    app.include_router(health.router)
    app.include_router(sectors.router)
    app.include_router(chart.router)
    app.include_router(forensic.router)
    app.include_router(analysis.router)
    app.include_router(benchmarks.router)
    app.include_router(documents.router)
    return app


app = create_app()
