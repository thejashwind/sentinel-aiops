"""Monitoring Engine for SENTINEL.

Periodically checks the ShopEase target application, measures response latency,
collects error logs and host CPU/memory metrics, persists snapshots to SQLite,
detects unavailability, and forwards abnormal events to AnomalyDetector.
"""

import asyncio
from datetime import datetime, timezone
import logging
import os
import time

import psutil
import requests

from anomaly_detection_engine.detector import AnomalyDetector
from monitoring_engine.storage import MonitoringStorage

logger = logging.getLogger("sentinel.monitoring")


class MonitoringEngine:
    """Monitors ShopEase periodically and forwards abnormal events."""

    def __init__(
        self,
        target_url: str | None = None,
        service_name: str = "ShopEase",
        interval_seconds: float | None = None,
        storage: MonitoringStorage | None = None,
        anomaly_detector: AnomalyDetector | None = None,
    ) -> None:
        self.target_url = (
            target_url or os.getenv("SHOPEASE_URL", "http://127.0.0.1:8001")
        ).rstrip("/")
        self.service_name = service_name
        self.interval_seconds = (
            interval_seconds
            if interval_seconds is not None
            else float(os.getenv("MONITOR_INTERVAL_SECONDS", "5"))
        )
        self.request_timeout_seconds = 5.0
        self.high_response_time_threshold_ms = 1000.0
        self.high_error_rate_threshold_percent = 20.0
        self.high_cpu_threshold_percent = 90.0
        self.high_memory_threshold_percent = 90.0

        self.storage = storage or MonitoringStorage()
        self.anomaly_detector = anomaly_detector or AnomalyDetector()

        self.is_running = False
        self.checks_completed = 0
        self.last_check_at: str | None = None
        self._previous_available: bool | None = None

        # Prime psutil CPU percent baseline
        psutil.cpu_percent(interval=None)

    def _collect_system_metrics(self) -> dict[str, float]:
        """Collect current host CPU and memory usage via psutil."""
        cpu_percent = round(psutil.cpu_percent(interval=0.1), 2)
        memory = psutil.virtual_memory()
        return {
            "cpu_percent": cpu_percent,
            "memory_percent": round(memory.percent, 2),
            "memory_used_mb": round(memory.used / (1024 * 1024), 2),
        }

    def _check_health(self) -> dict:
        """Query ShopEase /health endpoint and measure HTTP response time."""
        url = f"{self.target_url}/health"
        start = time.perf_counter()
        try:
            response = requests.get(url, timeout=self.request_timeout_seconds)
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        except requests.RequestException as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return {
                "status": "unavailable",
                "is_available": False,
                "http_status": None,
                "response_time_ms": elapsed_ms,
                "database_status": "unknown",
                "error_message": str(exc),
            }

        try:
            payload = response.json()
        except ValueError:
            payload = {}

        raw_status = payload.get("status", "unknown")
        database_status = payload.get("database", "unknown")

        if response.status_code >= 500 and raw_status == "unavailable":
            return {
                "status": "unavailable",
                "is_available": False,
                "http_status": response.status_code,
                "response_time_ms": elapsed_ms,
                "database_status": database_status,
                "error_message": payload.get("detail", "Application unavailable"),
            }

        if response.status_code >= 500:
            return {
                "status": raw_status if raw_status != "unknown" else "unhealthy",
                "is_available": True,
                "http_status": response.status_code,
                "response_time_ms": elapsed_ms,
                "database_status": database_status,
                "error_message": payload.get(
                    "detail", f"Health check returned HTTP {response.status_code}"
                ),
            }

        return {
            "status": raw_status if raw_status != "unknown" else "healthy",
            "is_available": True,
            "http_status": response.status_code,
            "response_time_ms": elapsed_ms,
            "database_status": database_status,
            "error_message": None,
        }

    def _fetch_app_metrics(self) -> dict:
        """Fetch ShopEase application metrics from /metrics."""
        try:
            response = requests.get(f"{self.target_url}/metrics", timeout=2.0)
            if response.ok:
                return response.json()
        except (requests.RequestException, ValueError):
            pass
        return {}

    def _collect_error_logs(self) -> list[dict]:
        """Collect recent ERROR logs exposed by ShopEase /logs."""
        try:
            response = requests.get(
                f"{self.target_url}/logs",
                params={"level": "ERROR", "limit": 20},
                timeout=2.0,
            )
            if response.ok:
                return response.json().get("logs", [])
        except (requests.RequestException, ValueError):
            pass
        return []

    def _make_event(
        self,
        timestamp: str,
        event_type: str,
        severity: str,
        message: str,
        details: dict,
    ) -> dict:
        return {
            "timestamp": timestamp,
            "service": self.service_name,
            "event_type": event_type,
            "severity": severity,
            "message": message,
            "details": details,
        }

    def _detect_abnormal_events(self, check: dict) -> list[dict]:
        """Inspect a monitoring check for unavailability and abnormal metrics."""
        timestamp = check["timestamp"]
        is_available = check["is_available"]
        became_unavailable = (not is_available) and (
            self._previous_available is not False
        )
        recovered = is_available and (self._previous_available is False)
        self._previous_available = is_available

        if became_unavailable:
            logger.error(
                "Detected %s became UNAVAILABLE (%s)",
                self.service_name,
                check["error_message"],
            )
        elif recovered:
            logger.info("%s is AVAILABLE again (status=%s)", self.service_name, check["status"])

        events: list[dict] = []

        if not is_available:
            events.append(
                self._make_event(
                    timestamp,
                    "app_unavailable",
                    "critical",
                    (
                        f"{self.service_name} became unavailable"
                        if became_unavailable
                        else f"{self.service_name} remains unavailable"
                    ),
                    {
                        "transition": "became_unavailable" if became_unavailable else "ongoing",
                        "http_status": check["http_status"],
                        "error_message": check["error_message"],
                        "response_time_ms": check["response_time_ms"],
                    },
                )
            )
        else:
            if check["database_status"] == "disconnected" or check["status"] == "unhealthy":
                events.append(
                    self._make_event(
                        timestamp,
                        "database_failure",
                        "high",
                        f"{self.service_name} database connection failed",
                        {
                            "database_status": check["database_status"],
                            "http_status": check["http_status"],
                            "error_message": check["error_message"],
                        },
                    )
                )

            if check["response_time_ms"] > self.high_response_time_threshold_ms:
                events.append(
                    self._make_event(
                        timestamp,
                        "high_response_time",
                        "medium",
                        f"High response time detected: {check['response_time_ms']} ms",
                        {
                            "response_time_ms": check["response_time_ms"],
                            "threshold_ms": self.high_response_time_threshold_ms,
                        },
                    )
                )

            if check["error_rate_percent"] >= self.high_error_rate_threshold_percent:
                events.append(
                    self._make_event(
                        timestamp,
                        "high_error_rate",
                        "high",
                        f"Elevated error rate detected: {check['error_rate_percent']}%",
                        {
                            "error_rate_percent": check["error_rate_percent"],
                            "threshold_percent": self.high_error_rate_threshold_percent,
                        },
                    )
                )

        if check["cpu_percent"] >= self.high_cpu_threshold_percent:
            events.append(
                self._make_event(
                    timestamp,
                    "high_cpu",
                    "warning",
                    f"High CPU usage detected: {check['cpu_percent']}%",
                    {"cpu_percent": check["cpu_percent"]},
                )
            )

        if check["memory_percent"] >= self.high_memory_threshold_percent:
            events.append(
                self._make_event(
                    timestamp,
                    "high_memory",
                    "warning",
                    f"High memory usage detected: {check['memory_percent']}%",
                    {"memory_percent": check["memory_percent"]},
                )
            )

        return events

    def run_once(self) -> dict:
        """Execute a single monitoring cycle: check, log, store, and notify."""
        timestamp = datetime.now(timezone.utc).isoformat()
        system_metrics = self._collect_system_metrics()
        health = self._check_health()

        if health["http_status"] is not None:
            app_metrics = self._fetch_app_metrics()
            error_logs = self._collect_error_logs()
        else:
            app_metrics = {}
            error_logs = []

        database_status = health["database_status"]
        if database_status == "unknown" and "database_connected" in app_metrics:
            database_status = (
                "connected" if app_metrics["database_connected"] else "disconnected"
            )

        check_record = {
            "timestamp": timestamp,
            "service": self.service_name,
            "target_url": self.target_url,
            "status": health["status"],
            "is_available": health["is_available"],
            "http_status": health["http_status"],
            "response_time_ms": health["response_time_ms"],
            "database_status": database_status,
            "error_rate_percent": float(app_metrics.get("error_rate_percent", 0.0)),
            "cpu_percent": system_metrics["cpu_percent"],
            "memory_percent": system_metrics["memory_percent"],
            "memory_used_mb": system_metrics["memory_used_mb"],
            "error_message": health["error_message"],
        }

        check_id = self.storage.save_check(check_record)
        new_logs_saved = self.storage.save_error_logs(
            self.service_name, error_logs, timestamp
        )

        anomaly_report = self.anomaly_detector.detect(check_record)
        abnormal_events = self._detect_abnormal_events(check_record)
        for event in abnormal_events:
            ack = self.anomaly_detector.receive_event(event)
            self.storage.save_abnormal_event(event, sent=bool(ack.get("received")))

        self.checks_completed += 1
        self.last_check_at = timestamp

        return {
            "check_id": check_id,
            "check": check_record,
            "new_error_logs_saved": new_logs_saved,
            "anomaly_detection": anomaly_report,
            "abnormal_events_sent": len(abnormal_events),
        }

    def collect_metrics(self) -> dict:
        """Run one monitoring cycle and return the collected result."""
        return self.run_once()

    async def start_background_loop(self) -> None:
        """Continuously monitor ShopEase in the background without user input."""
        self.is_running = True
        logger.info(
            "Monitoring loop started for %s (%s) every %.1fs",
            self.service_name,
            self.target_url,
            self.interval_seconds,
        )
        try:
            while True:
                try:
                    await asyncio.to_thread(self.run_once)
                except Exception as exc:
                    logger.exception("Unexpected error during monitoring cycle: %s", exc)
                await asyncio.sleep(self.interval_seconds)
        except asyncio.CancelledError:
            logger.info("Monitoring loop stopped.")
            raise
        finally:
            self.is_running = False


monitoring_engine = MonitoringEngine()
