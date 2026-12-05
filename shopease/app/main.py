"""Main FastAPI entry point for ShopEase."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import random
import time

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.database import init_db
from app.failures import ERROR_RATE_PROBABILITY, RESPONSE_DELAY_SECONDS, is_active
from app.logger import logger
from app.metrics import metrics_tracker
from app.pages import render_error_page
from app.routes import router
from app.store_api import api_router

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

EXEMPT_PREFIXES = ("/static", "/metrics", "/logs", "/api/failures", "/simulator", "/favicon.ico")


def _is_monitored_path(path: str) -> bool:
    return not any(path == p or path.startswith(f"{p}/") for p in EXEMPT_PREFIXES)


def _is_user_traffic_path(path: str) -> bool:
    return path != "/health" and _is_monitored_path(path)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite database and log startup/shutdown."""
    init_db()
    logger.info("ShopEase application started and SQLite database initialized.")
    yield
    logger.info("ShopEase application shutting down.")


app = FastAPI(
    title="ShopEase",
    description="Complete e-commerce demo storefront monitored by SENTINEL.",
    version="0.2.0",
    lifespan=lifespan,
)


def _build_error_response(
    request: Request, status_code: int, title: str, message: str
) -> Response:
    """Return JSON for API callers and an HTML page for browser callers."""
    accept = request.headers.get("accept", "")
    if request.url.path.startswith("/api/") or "application/json" in accept:
        return JSONResponse(status_code=status_code, content={"detail": message})
    return HTMLResponse(
        content=render_error_page(status_code, title, message),
        status_code=status_code,
    )


@app.middleware("http")
async def monitor_and_simulate_middleware(request: Request, call_next) -> Response:
    """Apply controlled failure simulations and track metrics on app requests."""
    path = request.url.path
    if not _is_monitored_path(path):
        return await call_next(request)

    start = time.perf_counter()

    if is_active("high_response_time"):
        await asyncio.sleep(RESPONSE_DELAY_SECONDS)

    if is_active("app_unavailable") and path != "/health":
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.error(
            f"503 Service Unavailable on {request.method} {path}: simulated application unavailability"
        )
        metrics_tracker.record_request(elapsed_ms, 503)
        return _build_error_response(
            request,
            503,
            "Service Unavailable",
            "ShopEase is currently unavailable due to a simulated outage.",
        )

    if (
        is_active("increased_error_rate")
        and _is_user_traffic_path(path)
        and random.random() < ERROR_RATE_PROBABILITY
    ):
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.error(
            f"500 Internal Server Error on {request.method} {path}: simulated increased error rate"
        )
        metrics_tracker.record_request(elapsed_ms, 500)
        return _build_error_response(
            request,
            500,
            "Internal Server Error",
            "An unexpected application error occurred (simulated error rate spike).",
        )

    try:
        response = await call_next(request)
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.error(f"Unhandled error on {request.method} {path}: {exc}")
        metrics_tracker.record_request(elapsed_ms, 500)
        return _build_error_response(
            request,
            500,
            "Internal Server Error",
            "An unhandled application error occurred.",
        )

    elapsed_ms = (time.perf_counter() - start) * 1000
    if is_active("high_response_time") or elapsed_ms > 1000:
        logger.warning(
            f"High response time on {request.method} {path}: {elapsed_ms:.1f} ms"
        )

    metrics_tracker.record_request(elapsed_ms, response.status_code)
    return response


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(api_router)
app.include_router(router)
