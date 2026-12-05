"""In-memory application metrics tracker for ShopEase.

Tracks request volume, failure counts, error rate, uptime, and response times
so SENTINEL can monitor application health over time via /metrics.
"""

from collections import deque
from datetime import datetime, timezone
import time


class MetricsTracker:
    """Collects and summarizes ShopEase request and error metrics."""

    def __init__(self, window_size: int = 10) -> None:
        self.start_time = time.monotonic()
        self.total_requests = 0
        self.failed_requests = 0
        self.recent_outcomes: deque[int] = deque(maxlen=window_size)
        self.recent_response_times_ms: deque[float] = deque(maxlen=window_size)
        self.last_response_time_ms = 0.0

    def record_request(self, duration_ms: float, status_code: int) -> None:
        """Record a completed request's latency and HTTP status code."""
        self.total_requests += 1
        is_failure = 1 if status_code >= 500 else 0
        if is_failure:
            self.failed_requests += 1
        self.recent_outcomes.append(is_failure)
        rounded_ms = round(duration_ms, 2)
        self.recent_response_times_ms.append(rounded_ms)
        self.last_response_time_ms = rounded_ms

    def compute_status(
        self, failure_states: dict[str, bool], error_rate_percent: float
    ) -> str:
        """Derive overall application health status from active faults and errors."""
        if failure_states.get("app_unavailable"):
            return "unavailable"
        if failure_states.get("db_failure"):
            return "unhealthy"
        if (
            failure_states.get("high_response_time")
            or failure_states.get("increased_error_rate")
            or error_rate_percent >= 20.0
        ):
            return "degraded"
        return "healthy"

    def snapshot(self, failure_states: dict[str, bool]) -> dict:
        """Return a JSON-serializable snapshot of current metrics."""
        uptime_seconds = round(time.monotonic() - self.start_time, 2)
        error_rate_percent = (
            round((sum(self.recent_outcomes) / len(self.recent_outcomes)) * 100, 2)
            if self.recent_outcomes
            else 0.0
        )
        avg_response_time_ms = (
            round(
                sum(self.recent_response_times_ms)
                / len(self.recent_response_times_ms),
                2,
            )
            if self.recent_response_times_ms
            else 0.0
        )

        return {
            "service": "ShopEase",
            "status": self.compute_status(failure_states, error_rate_percent),
            "uptime_seconds": uptime_seconds,
            "total_requests": self.total_requests,
            "failed_requests": self.failed_requests,
            "error_rate_percent": error_rate_percent,
            "average_response_time_ms": avg_response_time_ms,
            "last_response_time_ms": self.last_response_time_ms,
            "database_connected": not failure_states.get("db_failure", False),
            "active_failures": failure_states,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


metrics_tracker = MetricsTracker()
