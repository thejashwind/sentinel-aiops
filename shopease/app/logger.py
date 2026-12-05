"""Application logging configuration for ShopEase.

Logs events to both logs/shopease.log and an in-memory buffer so the
/logs endpoint can expose recent logs and errors to SENTINEL.
"""

from collections import deque
from datetime import datetime, timezone
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
LOG_DIR = Path(os.getenv("SHOPEASE_LOG_DIR", str(BASE_DIR / "logs")))
LOG_FILE = LOG_DIR / "shopease.log"

LOG_DIR.mkdir(parents=True, exist_ok=True)


class InMemoryLogHandler(logging.Handler):
    """Stores recent log records in memory for quick API retrieval."""

    def __init__(self, max_entries: int = 100) -> None:
        super().__init__()
        self.entries: deque[dict[str, str]] = deque(maxlen=max_entries)

    def emit(self, record: logging.LogRecord) -> None:
        timestamp = datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat()
        self.entries.append(
            {
                "timestamp": timestamp,
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            }
        )


memory_handler = InMemoryLogHandler(max_entries=100)


def _setup_logger() -> logging.Logger:
    app_logger = logging.getLogger("shopease")
    if app_logger.handlers:
        return app_logger

    app_logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    app_logger.addHandler(file_handler)
    app_logger.addHandler(console_handler)
    app_logger.addHandler(memory_handler)
    app_logger.propagate = False
    return app_logger


logger = _setup_logger()


def get_recent_logs(level: str | None = None, limit: int = 50) -> list[dict[str, str]]:
    """Return recent log entries, optionally filtered by log level (e.g. ERROR)."""
    entries = list(memory_handler.entries)
    if level:
        target_level = level.upper()
        entries = [entry for entry in entries if entry["level"] == target_level]
    if limit > 0:
        entries = entries[-limit:]
    return list(reversed(entries))
