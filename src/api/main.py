"""FastAPI application factory with async lifespan, strict CORS, security headers, and error envelopes."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from qdrant_client import AsyncQdrantClient

from src.api.dependencies import AppContainer
from src.api.routes import chart, forensic, health, sectors
from src.core.config import Settings, get_settings
from src.core.database import DatabaseManager, create_redis_client
from src.core.tracing import VestoTracer

logger = structlog.get_logger(__name__)


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str,
    details: Any | None = None,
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
    return JSONResponse(status_code=status_code, content=body)


def create_app(
    *,
    settings: Settings | None = None,
    container: AppContainer | None = None,
) -> FastAPI:
    """Build the Vesto FastAPI application with injectable container for clean offline tests."""
    resolved_settings = (
        container.settings if container is not None else (settings or get_settings())
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if container is not None:
            app.state.container = container
            yield
            return

        async with AsyncExitStack() as stack:
            db = DatabaseManager(resolved_settings.async_database_url, echo=resolved_settings.debug)
            qdrant_key = (
                resolved_settings.qdrant_api_key.get_secret_value()
                if resolved_settings.qdrant_api_key
                else None
            )
            qdrant = AsyncQdrantClient(url=resolved_settings.qdrant_url, api_key=qdrant_key)
            redis_client = create_redis_client(resolved_settings.redis_url)
            tracer = VestoTracer.from_settings(resolved_settings)

            runtime_container = AppContainer(
                settings=resolved_settings,
                db=db,
                qdrant=qdrant,
                redis=redis_client,
                tracer=tracer,
            )
            app.state.container = runtime_container

            stack.push_async_callback(db.dispose)
            stack.push_async_callback(qdrant.close)
            stack.push_async_callback(redis_client.aclose)
            stack.callback(tracer.flush)

            logger.info(
                "vesto_api_started",
                env=resolved_settings.app_env,
                version=resolved_settings.app_version,
                langfuse_enabled=tracer.enabled,
            )
            yield
            logger.info("vesto_api_stopping")

    app = FastAPI(
        title="Vesto API — Vietnam Stock FA × TA Intelligence",
        version=resolved_settings.app_version,
        lifespan=lifespan,
    )

    if container is not None:
        app.state.container = container

    # Strict CORS allowlist (never '*' with allow_credentials=True)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_and_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        raw_req_id = (request.headers.get("X-Request-ID") or "").strip()
        request_id = raw_req_id[:64] if raw_req_id else str(uuid.uuid4())
        request.state.request_id = request_id

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.clear_contextvars()

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        return response

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        code = f"HTTP_{exc.status_code}"
        message = str(exc.detail) if isinstance(exc.detail, str) else "Request failed"
        return _error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            request_id=request_id,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        return _error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Invalid request parameters",
            request_id=request_id,
            details=exc.errors(),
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
    return app


app = create_app()
