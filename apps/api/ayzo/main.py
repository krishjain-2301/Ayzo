"""AYZO API entry point. Single local user, no login, loopback only."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from ayzo.api.v1.router import api_router
from ayzo.core.config import settings
from ayzo.core.database import engine, ensure_schema
from ayzo.core.local_only import LocalOnlyMiddleware
from ayzo.core.logging import get_logger, setup_logging

# Import all models so ensure_schema() sees every table.
from ayzo.models.db import campaign, finding, target, test_result, user  # noqa: F401

setup_logging()
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("AYZO API v%s starting (local mode)", settings.APP_VERSION)
    db_display = settings.DATABASE_URL.split("///")[-1]
    log.info("Database: %s", db_display)

    added = await ensure_schema()
    if added:
        log.info("Database upgraded, added columns: %s", ", ".join(added))

    from ayzo.services import model_settings

    if model_settings.apply_saved():
        log.info("Judge model (from saved settings): %s", settings.DEFAULT_EVAL_MODEL)

    from ayzo.services import job_queue

    resumed = await job_queue.start()
    if resumed:
        log.info("Resuming %d scan(s) that were waiting or interrupted", resumed)

    yield

    await job_queue.stop()

    log.info("AYZO API shutting down")
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Local red teaming for LLM apps. Boots your app, attacks its chat "
        "endpoint, and reports which attacks worked."
    ),
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
        return response


# CORS — allow the local Next.js dev server
_origins = [origin for origin in settings.CORS_ORIGINS if origin != "*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)
app.add_middleware(SecurityHeadersMiddleware)
# Added last, so it runs first.
app.add_middleware(LocalOnlyMiddleware, origins=_origins)


@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "mode": "local",
    }


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME} API",
        "version": settings.APP_VERSION,
        "mode": "local — no auth required",
        "docs": "/docs",
    }


app.include_router(api_router, prefix="/api/v1")
