"""Application factory and entry point (`uvicorn app.main:app`)."""

import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.router import api_router
from app.api.routes import health
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, app_error_handler, invalid_request_handler
from app.core.logging import configure_logging
from app.db.session import SessionLocal

logger = logging.getLogger("app")

REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _bootstrap_admin(settings: Settings) -> None:
    if not (settings.first_admin_email and settings.first_admin_password):
        return
    from app.services.users import ensure_admin

    with SessionLocal() as db:
        ensure_admin(db, settings.first_admin_email, settings.first_admin_password)
    logger.info("bootstrap admin ensured")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info("starting", extra={"environment": settings.environment, "version": __version__})
        _bootstrap_admin(settings)
        yield
        logger.info("shutting down")

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        debug=settings.debug,
        lifespan=lifespan,
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    @app.middleware("http")
    async def request_logging(request: Request, call_next):
        sent_id = request.headers.get("X-Request-ID", "")
        # The ID goes into the logs, so one that isn't plainly an ID is replaced.
        request_id = sent_id if REQUEST_ID.fullmatch(sent_id) else uuid.uuid4().hex
        fields = {"request_id": request_id, "method": request.method, "path": request.url.path}
        start = time.perf_counter()
        response: Response
        try:
            response = await call_next(request)
        except Exception:
            if settings.debug:
                raise  # to Starlette's page with the traceback
            logger.exception("request failed", extra=fields)
            response = JSONResponse(
                {"detail": "Internal server error", "code": "internal_error", "request_id": request_id},
                status_code=500,
            )
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info("request", extra=fields | {"status": response.status_code, "duration_ms": duration_ms})
        return response

    # Added last, so it wraps the logging above and a web page can read the error responses too.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, invalid_request_handler)
    app.include_router(health.router)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
