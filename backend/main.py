"""Main FastAPI entry point for SENTINEL."""

import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

load_dotenv()

from ai_recovery_engine.planner import recovery_engine
from backend.logging_config import setup_logging
from backend.routes import router
from incident_history.database import incident_db
from monitoring_engine.monitor import monitoring_engine
from recovery_executor.executor import recovery_executor

setup_logging()

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite stores and start automatic background monitoring."""
    monitoring_engine.storage.init_db()
    recovery_engine.incident_storage.init_db()
    recovery_executor.storage.init_db()
    incident_db.init_db()
    monitor_task = asyncio.create_task(monitoring_engine.start_background_loop())
    try:
        yield
    finally:
        monitor_task.cancel()
        try:
            await monitor_task
        except asyncio.CancelledError:
            pass


enable_docs = os.getenv("ENABLE_DOCS", "true").strip().lower() in ("1", "true", "yes")

app = FastAPI(
    title="SENTINEL",
    description="AI-powered autonomous operations system.",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if enable_docs else None,
    redoc_url="/redoc" if enable_docs else None,
    openapi_url="/openapi.json" if enable_docs else None,
)

cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Sentinel-Key"],
    )

# Register API endpoints before mounting static frontend files at "/"
app.include_router(router)

app.mount(
    "/",
    StaticFiles(directory=FRONTEND_DIR, html=True),
    name="frontend",
)
