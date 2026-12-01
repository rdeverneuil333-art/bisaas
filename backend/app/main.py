from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.version import get_app_version
from app.core.health import check_db, check_redis
from app.core.logging import configure_logging
from app.core.security import decode_jwt_rs256
from app.db.session import create_engine_from_settings, create_redis_from_settings, dispose_all
from app.services.scheduler_service import run_scheduled_reports


logger = logging.getLogger("ccaas.analytics.api")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info(
            "%s %s status=%s duration_ms=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response


DEFAULT_RATE_LIMIT = "60/minute"


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """429 in the API's usual {"detail": ...} shape, with Retry-After."""
    return JSONResponse(
        status_code=429,
        content={"detail": f"Rate limit exceeded: {exc.detail}"},
        headers={"Retry-After": "60"},
    )


def _rate_limit_key(request: Request) -> str:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1].strip()
        try:
            payload = decode_jwt_rs256(token, settings=get_settings())
            sub = payload.get("sub")
            if sub:
                return str(sub)
        except Exception:
            pass
    return get_remote_address(request) or "anonymous"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        return response


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()

    app = FastAPI(title="CCaaS Analytics BI", version=get_app_version(), docs_url="/docs")

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Compression
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # Request logging
    app.add_middleware(RequestLoggingMiddleware)

    # Security headers
    app.add_middleware(SecurityHeadersMiddleware)

    # Rate limiting (keyed by JWT user id when possible). Counters live in Redis so the limit
    # is per user across all workers, not 60 x number of workers. If Redis is unreachable,
    # slowapi falls back to in-process counters instead of failing requests.
    limiter = Limiter(
        key_func=_rate_limit_key,
        default_limits=[DEFAULT_RATE_LIMIT],
        storage_uri=settings.RATE_LIMIT_STORAGE_URL or settings.REDIS_URL,
        in_memory_fallback=[DEFAULT_RATE_LIMIT],
        key_prefix="ratelimit",
    )
    app.state.limiter = limiter
    # Provider webhooks are HMAC-authenticated machine traffic from a few provider IPs; the
    # per-user 60/min default would drop real call events on any busy connector.
    from app.api.v1.routers import webhooks as webhooks_router

    limiter.exempt(webhooks_router.aircall_webhook)
    limiter.exempt(webhooks_router.amazon_connect_webhook)
    app.add_middleware(SlowAPIMiddleware)

    # Must be a plain (sync) function: SlowAPIMiddleware ignores coroutine handlers and
    # falls back to slowapi's own {"error": ...} body.
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "timestamp": time.time()}

    @app.get("/health/ready")
    async def readiness() -> JSONResponse:
        try:
            engine = create_engine_from_settings(get_settings())
            redis = await create_redis_from_settings(get_settings())
            try:
                db_res = await check_db(engine)
                redis_res = await check_redis(redis)
            finally:
                await redis.close()
            return JSONResponse(
                {
                    "status": "ready",
                    "db": db_res,
                    "redis": redis_res,
                }
            )
        except Exception as e:
            logger.exception("Readiness check failed")
            return JSONResponse(status_code=503, content={"status": "not-ready", "error": str(e)})

    # Mount API routers under /api/v1
    app.include_router(api_v1_router, prefix="/api/v1")

    return app


app = create_app()

scheduler = AsyncIOScheduler()


@app.on_event("startup")
async def start_scheduler():
    scheduler.add_job(
        run_scheduled_reports,
        trigger=CronTrigger(minute="*/15"),
        id="scheduled_reports",
        replace_existing=True,
    )
    scheduler.start()


@app.on_event("shutdown")
async def stop_scheduler():
    scheduler.shutdown(wait=False)
    await dispose_all()

