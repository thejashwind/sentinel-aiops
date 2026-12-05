"""Controlled failure simulation state for ShopEase.

Allows activating and deactivating each failure scenario independently
for testing SENTINEL monitoring, anomaly detection, and recovery.
"""

from app.logger import logger

RESPONSE_DELAY_SECONDS = 2.5
ERROR_RATE_PROBABILITY = 0.6

FAILURE_DEFINITIONS: dict[str, dict[str, str]] = {
    "app_unavailable": {
        "label": "Application Unavailable",
        "description": "Makes ShopEase pages and /health return HTTP 503 Service Unavailable.",
    },
    "high_response_time": {
        "label": "High Response Time",
        "description": f"Adds a {RESPONSE_DELAY_SECONDS}s delay to ShopEase requests and /health.",
    },
    "db_failure": {
        "label": "Database Connection Failure",
        "description": "Breaks SQLite database connections on /products, /login, and /health.",
    },
    "increased_error_rate": {
        "label": "Increased Error Rate",
        "description": "Causes ~60% of store requests to fail with HTTP 500 errors.",
    },
}

FAILURE_STATE: dict[str, bool] = {key: False for key in FAILURE_DEFINITIONS}


def is_valid_failure(name: str) -> bool:
    """Return True if the failure name is recognized."""
    return name in FAILURE_STATE


def is_active(name: str) -> bool:
    """Return True if the given failure simulation is currently active."""
    return FAILURE_STATE.get(name, False)


def get_failure_states() -> dict[str, bool]:
    """Return a copy of all failure simulation flags."""
    return dict(FAILURE_STATE)


def set_failure(name: str, active: bool) -> bool:
    """Activate or deactivate a named failure simulation."""
    if name not in FAILURE_STATE:
        return False

    FAILURE_STATE[name] = active
    label = FAILURE_DEFINITIONS[name]["label"]
    if active:
        logger.warning(f"Failure simulation ACTIVATED: {label} ({name})")
    else:
        logger.info(f"Failure simulation DEACTIVATED: {label} ({name})")
    return True


def activate_failure(name: str) -> bool:
    """Activate a specific failure simulation."""
    return set_failure(name, True)


def deactivate_failure(name: str) -> bool:
    """Deactivate a specific failure simulation."""
    return set_failure(name, False)
