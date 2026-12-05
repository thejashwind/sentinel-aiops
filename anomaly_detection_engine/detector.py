"""Anomaly Detection Engine for SENTINEL.

Analyzes monitoring snapshots using threshold rules and a rolling response-time
baseline, and receives abnormal events from the Monitoring Engine.
"""

from collections import deque
from datetime import datetime, timezone
import logging

logger = logging.getLogger("sentinel.anomaly_detector")

SEVERITY_SCORE = {"critical": 1.0, "high": 0.85, "medium": 0.6, "warning": 0.4}
SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "warning": 1}


class AnomalyDetector:
    """Detects anomalies from metrics and tracks received abnormal events."""

    def __init__(
        self,
        max_buffer: int = 100,
        latency_threshold_ms: float = 1000.0,
        error_rate_threshold_percent: float = 20.0,
        cpu_threshold_percent: float = 90.0,
        memory_threshold_percent: float = 90.0,
    ) -> None:
        self.received_events: deque[dict] = deque(maxlen=max_buffer)
        self.recent_detections: deque[dict] = deque(maxlen=max_buffer)
        self.baseline_latencies_ms: deque[float] = deque(maxlen=20)
        self.latency_threshold_ms = latency_threshold_ms
        self.error_rate_threshold_percent = error_rate_threshold_percent
        self.cpu_threshold_percent = cpu_threshold_percent
        self.memory_threshold_percent = memory_threshold_percent

    def receive_event(self, event: dict) -> dict:
        """Accept and record an abnormal event forwarded by the Monitoring Engine."""
        severity = str(event.get("severity", "medium"))
        enriched = {
            **event,
            "analyzed_at": datetime.now(timezone.utc).isoformat(),
            "anomaly_score": SEVERITY_SCORE.get(severity, 0.5),
        }
        self.received_events.append(enriched)
        logger.warning(
            "[AnomalyDetector] Received abnormal event | type=%s severity=%s message=%s",
            event.get("event_type"),
            severity,
            event.get("message"),
        )
        return {
            "received": True,
            "analyzed": True,
            "status": "analyzed",
            "event_type": event.get("event_type"),
            "anomaly_score": enriched["anomaly_score"],
        }

    def detect(self, metrics: dict) -> dict:
        """Analyze a metrics snapshot using threshold and baseline rules."""
        anomalies: list[dict] = []
        is_available = metrics.get("is_available", True)
        status = str(metrics.get("status", "healthy")).lower()
        db_status = str(metrics.get("database_status", "connected")).lower()
        response_time_ms = float(metrics.get("response_time_ms", 0.0) or 0.0)
        error_rate = float(metrics.get("error_rate_percent", 0.0) or 0.0)
        cpu = float(metrics.get("cpu_percent", 0.0) or 0.0)
        memory = float(metrics.get("memory_percent", 0.0) or 0.0)

        if not is_available or status == "unavailable":
            anomalies.append(
                {
                    "type": "app_unavailable",
                    "severity": "critical",
                    "reason": "Target application is unreachable or returning 503 unavailable.",
                }
            )
        else:
            if db_status == "disconnected" or status == "unhealthy":
                anomalies.append(
                    {
                        "type": "database_failure",
                        "severity": "high",
                        "reason": f"Database status is '{db_status}' (status='{status}').",
                    }
                )

            baseline_avg = (
                sum(self.baseline_latencies_ms) / len(self.baseline_latencies_ms)
                if len(self.baseline_latencies_ms) >= 5
                else None
            )
            spike_over_baseline = (
                baseline_avg is not None
                and baseline_avg >= 20.0
                and response_time_ms > baseline_avg * 4.0
                and response_time_ms > 200.0
            )
            if response_time_ms > self.latency_threshold_ms or spike_over_baseline:
                anomalies.append(
                    {
                        "type": "high_response_time",
                        "severity": "medium",
                        "reason": f"Response latency {response_time_ms} ms exceeded threshold ({self.latency_threshold_ms} ms).",
                    }
                )
            else:
                self.baseline_latencies_ms.append(response_time_ms)

            if error_rate >= self.error_rate_threshold_percent:
                anomalies.append(
                    {
                        "type": "high_error_rate",
                        "severity": "high",
                        "reason": f"Error rate {error_rate}% exceeded {self.error_rate_threshold_percent}%.",
                    }
                )

        if cpu >= self.cpu_threshold_percent:
            anomalies.append(
                {
                    "type": "high_cpu",
                    "severity": "warning",
                    "reason": f"CPU usage {cpu}% reached {self.cpu_threshold_percent}%.",
                }
            )

        if memory >= self.memory_threshold_percent:
            anomalies.append(
                {
                    "type": "high_memory",
                    "severity": "warning",
                    "reason": f"Memory usage {memory}% reached {self.memory_threshold_percent}%.",
                }
            )

        highest_severity = None
        anomaly_score = 0.0
        if anomalies:
            highest_severity = max(
                (a["severity"] for a in anomalies),
                key=lambda s: SEVERITY_RANK.get(s, 0),
            )
            anomaly_score = SEVERITY_SCORE.get(highest_severity, 0.5)

        result = {
            "analyzed_at": datetime.now(timezone.utc).isoformat(),
            "is_anomaly": bool(anomalies),
            "anomaly_count": len(anomalies),
            "highest_severity": highest_severity,
            "anomaly_score": anomaly_score,
            "anomalies": anomalies,
        }
        self.recent_detections.append(result)
        return result

    def get_status(self) -> dict:
        """Return latest anomaly detections and recently received events."""
        detections = list(self.recent_detections)
        return {
            "latest_detection": detections[-1] if detections else None,
            "recent_detections": list(reversed(detections[-20:])),
            "received_events": list(reversed(list(self.received_events)[-20:])),
        }
