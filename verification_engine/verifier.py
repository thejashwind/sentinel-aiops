"""Verification Engine for SENTINEL.

Checks application health, response latency, and end-to-end functionality
after a recovery action. If recovery was unsuccessful, performs a limited retry
using an approved strategy via RecoveryExecutor, and escalates if recovery
still fails.
"""

from datetime import datetime, timezone
import logging
import os
import time

import requests

from incident_history.database import IncidentDatabase
from recovery_executor.executor import RecoveryExecutor

logger = logging.getLogger("sentinel.verification")

APPROVED_FALLBACK_STRATEGY: dict[str, str] = {
    "database_failure": "restore_database_connection",
    "high_response_time": "clear_latency_bottleneck",
    "high_error_rate": "reset_error_state",
    "app_unavailable": "restart_application",
}


class VerificationEngine:
    """Verifies post-recovery ShopEase health and handles limited retries/escalation."""

    def __init__(
        self,
        target_url: str | None = None,
        max_healthy_response_time_ms: float = 1000.0,
        max_verification_retries: int = 1,
        executor: RecoveryExecutor | None = None,
        incident_db: IncidentDatabase | None = None,
    ) -> None:
        self.target_url = (
            target_url or os.getenv("SHOPEASE_URL", "http://127.0.0.1:8001")
        ).rstrip("/")
        self.max_healthy_response_time_ms = max_healthy_response_time_ms
        self.max_verification_retries = max_verification_retries
        self.executor = executor or RecoveryExecutor()
        self.incident_db = incident_db or IncidentDatabase(
            db_path=self.executor.storage.db_path
        )

    def _check_endpoint(self, path: str, timeout: float = 5.0) -> dict:
        """Query an endpoint and measure HTTP status, latency, and JSON body."""
        url = f"{self.target_url}{path}"
        start = time.perf_counter()
        try:
            response = requests.get(url, timeout=timeout)
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            body = None
            if "application/json" in response.headers.get("content-type", ""):
                try:
                    body = response.json()
                except ValueError:
                    body = None
            return {
                "reachable": True,
                "status_code": response.status_code,
                "response_time_ms": elapsed_ms,
                "json": body,
                "error": None,
            }
        except requests.RequestException as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return {
                "reachable": False,
                "status_code": None,
                "response_time_ms": elapsed_ms,
                "json": None,
                "error": str(exc),
            }

    def check_application(self) -> dict:
        """Verify health, response time, and functional store routes on ShopEase."""
        health = self._check_endpoint("/health")
        health_json = health.get("json") or {}
        active_failures = health_json.get("active_failures") or {}
        db_status = health_json.get("database", "unknown")

        if not health["reachable"] or health_json.get("status") == "unavailable":
            return {
                "health_ok": False,
                "app_working": False,
                "http_status": health["status_code"],
                "response_time_ms": health["response_time_ms"],
                "max_response_time_ms": health["response_time_ms"],
                "database_status": db_status,
                "home_ok": False,
                "products_ok": False,
                "latency_ok": False,
                "active_failures": active_failures,
                "failure_reason": "app_unavailable",
            }

        home = self._check_endpoint("/")
        products_checks: list[dict] = []
        for _ in range(3):
            probe = self._check_endpoint("/api/products")
            products_checks.append(probe)
            if not probe["reachable"] or probe["status_code"] != 200:
                break

        latencies = [
            c["response_time_ms"] for c in [health, home, *products_checks] if c["reachable"]
        ]
        max_latency_ms = max(latencies) if latencies else health["response_time_ms"]

        health_ok = (
            health["reachable"]
            and health["status_code"] == 200
            and db_status == "connected"
            and not any(active_failures.values())
        )
        home_ok = home["reachable"] and home["status_code"] == 200
        products_ok = len(products_checks) == 3 and all(
            c["reachable"]
            and c["status_code"] == 200
            and isinstance((c.get("json") or {}).get("products"), list)
            and len((c.get("json") or {}).get("products", [])) > 0
            for c in products_checks
        )
        latency_ok = max_latency_ms <= self.max_healthy_response_time_ms
        app_working = health_ok and home_ok and products_ok and latency_ok

        failure_reason = self._diagnose_verification_failure(
            health=health,
            health_json=health_json,
            active_failures=active_failures,
            products_checks=products_checks,
            home=home,
            max_latency_ms=max_latency_ms,
        )

        return {
            "health_ok": health_ok,
            "app_working": app_working,
            "http_status": health["status_code"],
            "response_time_ms": health["response_time_ms"],
            "max_response_time_ms": max_latency_ms,
            "database_status": db_status,
            "home_ok": home_ok,
            "products_ok": products_ok,
            "latency_ok": latency_ok,
            "active_failures": active_failures,
            "failure_reason": failure_reason,
        }

    def _diagnose_verification_failure(
        self,
        health: dict,
        health_json: dict,
        active_failures: dict,
        products_checks: list[dict],
        home: dict,
        max_latency_ms: float,
    ) -> str | None:
        """Identify which check failed during post-recovery verification."""
        if not health["reachable"] or health_json.get("status") == "unavailable":
            return "app_unavailable"
        if health_json.get("database") == "disconnected" or active_failures.get("db_failure"):
            return "database_failure"
        if active_failures.get("increased_error_rate") or any(
            c["status_code"] == 500 for c in products_checks
        ):
            return "high_error_rate"
        if max_latency_ms > self.max_healthy_response_time_ms or active_failures.get("high_response_time"):
            return "high_response_time"
        if not home["reachable"] or home["status_code"] != 200 or any(
            not c["reachable"] or c["status_code"] != 200 for c in products_checks
        ):
            return "app_unavailable"
        return None

    def _choose_retry_action(
        self, failure_reason: str | None, previous_action_id: str | None
    ) -> str:
        """Select a safe, approved retry strategy for the remaining failure."""
        targeted = APPROVED_FALLBACK_STRATEGY.get(
            failure_reason or "", "restart_application"
        )
        # If the exact same targeted action already ran and failed, escalate to
        # an approved container restart if it is not already the last action.
        if previous_action_id and targeted == previous_action_id and targeted != "restart_application":
            return "restart_application"
        return targeted

    def verify(self, target: str = "ShopEase") -> dict:
        """Run a standalone post-recovery health & functionality verification."""
        return self.verify_and_recover(allow_retry=False)

    def _build_after_snapshot(self, check: dict) -> dict:
        return {
            "status": (
                "healthy"
                if check["app_working"]
                else (check.get("failure_reason") or "unhealthy")
            ),
            "http_status": check["http_status"],
            "response_time_ms": check["response_time_ms"],
            "database_status": check["database_status"],
            "health_ok": check["health_ok"],
            "app_working": check["app_working"],
        }

    def verify_and_recover(
        self,
        incident_id: int | None = None,
        execution_id: int | None = None,
        allow_retry: bool = True,
    ) -> dict:
        """Verify ShopEase after recovery; retry once via approved strategy or escalate."""
        before_recovery = self.incident_db.get_before_recovery_snapshot(
            incident_id=incident_id, execution_id=execution_id
        )
        check = self.check_application()
        now = datetime.now(timezone.utc).isoformat()

        if check["app_working"]:
            after_recovery = self._build_after_snapshot(check)
            result = {
                "timestamp": now,
                "incident_id": incident_id,
                "execution_id": execution_id,
                "service": "ShopEase",
                "health_ok": check["health_ok"],
                "app_working": True,
                "http_status": check["http_status"],
                "response_time_ms": check["response_time_ms"],
                "outcome": "verified_recovered",
                "retry_performed": False,
                "retry_action_id": None,
                "escalated": False,
                "before_recovery": before_recovery,
                "after_recovery": after_recovery,
                "message": (
                    f"ShopEase verified healthy and working "
                    f"(http_status={check['http_status']}, latency={check['response_time_ms']} ms)."
                ),
                "details": {
                    **check,
                    "before_recovery": before_recovery,
                    "after_recovery": after_recovery,
                },
            }
            result["verification_id"] = self.incident_db.save_verification_result(result)
            if incident_id is not None:
                self.incident_db.add_timeline_event(
                    incident_id=incident_id,
                    stage="verified",
                    actor="verification_engine",
                    summary=result["message"],
                    metadata={"outcome": result["outcome"], "response_time_ms": check["response_time_ms"]},
                    timestamp=now,
                )
                self.incident_db.add_timeline_event(
                    incident_id=incident_id,
                    stage="resolved",
                    actor="verification_engine",
                    summary="Incident marked resolved after successful post-recovery verification.",
                    timestamp=now,
                )
            return result

        # Initial verification detected unsuccessful recovery
        failure_reason = check["failure_reason"]
        if incident_id is not None:
            self.incident_db.add_timeline_event(
                incident_id=incident_id,
                stage="verified",
                actor="verification_engine",
                summary=(
                    f"Post-recovery verification FAILED ({failure_reason}); "
                    f"http_status={check['http_status']}, latency={check['response_time_ms']} ms."
                ),
                metadata={"failure_reason": failure_reason, "app_working": False},
                timestamp=now,
            )

        retry_action_id = None
        retry_result = None
        retry_performed = False

        if allow_retry and self.max_verification_retries >= 1:
            previous_action_id = None
            if execution_id is not None:
                prev_exec = self.executor.storage.get_action(execution_id)
                if prev_exec:
                    previous_action_id = prev_exec.get("action_id")

            retry_action_id = self._choose_retry_action(failure_reason, previous_action_id)
            retry_performed = True
            logger.warning(
                "Verification failed (%s); attempting approved retry strategy '%s'",
                failure_reason,
                retry_action_id,
            )
            retry_result = self.executor.execute(
                action_id=retry_action_id,
                incident_id=incident_id,
                triggered_by="verification_retry",
                force_even_if_healthy=True,
            )

            # Re-verify after approved retry
            post_retry_check = self.check_application()
            retry_ts = datetime.now(timezone.utc).isoformat()
            if post_retry_check["app_working"]:
                after_recovery = self._build_after_snapshot(post_retry_check)
                result = {
                    "timestamp": retry_ts,
                    "incident_id": incident_id,
                    "execution_id": retry_result.get("id") or execution_id,
                    "service": "ShopEase",
                    "health_ok": post_retry_check["health_ok"],
                    "app_working": True,
                    "http_status": post_retry_check["http_status"],
                    "response_time_ms": post_retry_check["response_time_ms"],
                    "outcome": "verified_recovered",
                    "retry_performed": True,
                    "retry_action_id": retry_action_id,
                    "escalated": False,
                    "before_recovery": before_recovery,
                    "after_recovery": after_recovery,
                    "message": (
                        f"Initial recovery did not restore ShopEase ({failure_reason}), "
                        f"but retry with '{retry_action_id}' succeeded "
                        f"(latency={post_retry_check['response_time_ms']} ms)."
                    ),
                    "details": {
                        "initial_check": check,
                        "retry_execution": retry_result,
                        "post_retry_check": post_retry_check,
                        "before_recovery": before_recovery,
                        "after_recovery": after_recovery,
                    },
                }
                result["verification_id"] = self.incident_db.save_verification_result(result)
                if incident_id is not None:
                    self.incident_db.add_timeline_event(
                        incident_id=incident_id,
                        stage="verified",
                        actor="verification_engine",
                        summary=result["message"],
                        metadata={"outcome": "verified_recovered", "retry_action_id": retry_action_id},
                        timestamp=retry_ts,
                    )
                    self.incident_db.add_timeline_event(
                        incident_id=incident_id,
                        stage="resolved",
                        actor="verification_engine",
                        summary="Incident resolved after approved verification retry.",
                        timestamp=retry_ts,
                    )
                return result

            check = post_retry_check
            now = retry_ts

        # Recovery failed even after retry (or retries disabled) -> Escalate!
        escalation_msg = (
            f"ESCALATION REQUIRED: ShopEase recovery verification failed "
            f"(reason={check['failure_reason'] or failure_reason}, "
            f"http_status={check['http_status']}, latency={check['response_time_ms']} ms)."
        )
        logger.error(escalation_msg)
        after_recovery = self._build_after_snapshot(check)

        result = {
            "timestamp": now,
            "incident_id": incident_id,
            "execution_id": (retry_result or {}).get("id") or execution_id,
            "service": "ShopEase",
            "health_ok": check["health_ok"],
            "app_working": False,
            "http_status": check["http_status"],
            "response_time_ms": check["response_time_ms"],
            "outcome": "escalated",
            "retry_performed": retry_performed,
            "retry_action_id": retry_action_id,
            "escalated": True,
            "before_recovery": before_recovery,
            "after_recovery": after_recovery,
            "message": escalation_msg,
            "details": {
                "latest_check": check,
                "retry_execution": retry_result,
                "before_recovery": before_recovery,
                "after_recovery": after_recovery,
            },
        }
        result["verification_id"] = self.incident_db.save_verification_result(result)
        if incident_id is not None:
            self.incident_db.add_timeline_event(
                incident_id=incident_id,
                stage="escalated",
                actor="verification_engine",
                summary=escalation_msg,
                metadata={
                    "retry_performed": retry_performed,
                    "retry_action_id": retry_action_id,
                    "failure_reason": check["failure_reason"],
                },
                timestamp=now,
            )
        return result


verification_engine = VerificationEngine()
