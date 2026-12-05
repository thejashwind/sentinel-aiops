"""Production logging configuration for SENTINEL.

Logs to both stdout (for Docker / cloud log aggregation) and a rotating log
file (logs/sentinel.log), while redacting configured secret values.
"""

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_ENV_KEYS = (
    "SENTINEL_API_KEY",
    "SHOPEASE_CONTROL_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
)


class SecretRedactingFilter(logging.Filter):
    """Masks configured API keys if they ever appear in a log message."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = message
        for env_key in SECRET_ENV_KEYS:
            secret = os.getenv(env_key, "").strip()
            if secret and secret in redacted:
                redacted = redacted.replace(secret, "[REDACTED]")
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def setup_logging() -> None:
    """Configure console + rotating file logging cleanly once."""
    log_level_name = os.getenv("LOG_LEVEL", "INFO").strip().upper()
    log_level = getattr(logging, log_level_name, logging.INFO)

    log_dir = Path(os.getenv("SENTINEL_LOG_DIR", str(BASE_DIR / "logs")))
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "sentinel.log"

    root_logger = logging.getLogger()
    if getattr(root_logger, "_sentinel_configured", False):
        root_logger.setLevel(log_level)
        return

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    redact_filter = SecretRedactingFilter()

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(redact_filter)

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redact_filter)

    root_logger.handlers.clear()
    root_logger.setLevel(log_level)
    root_logger.addHandler(stream_handler)
    root_logger.addHandler(file_handler)
    root_logger._sentinel_configured = True  # type: ignore[attr-defined]
