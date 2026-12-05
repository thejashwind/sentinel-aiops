"""Recovery Executor for SENTINEL.

Executes only allowlisted recovery actions against ShopEase, prevents restart
loops with cooldowns and max retry limits, requires human approval for
sensitive actions, and records every action attempt in SQLite.
"""

from datetime import datetime, timedelta, timezone
import gc
import logging
import os

import requests

from incident_history.database import IncidentDatabase
from recovery_executor.allowlist import (
    get_allowed_containers,
    get_permitted_operation,
    is_permitted_operation,
)
from recovery_executor.docker_client import DockerRestartClient
from recovery_executor.storage import RecoveryStorage

logger = logging.getLogger("sentinel.recovery_executor")


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class RecoveryExecutor:
    """Safely executes predefined recovery operations on ShopEase."""

    def __init__(
        self,
        target_url: str | None = None,
        container_name: str | None = None,
        restart_cooldown_seconds: float | None = None,
        max_retries: int | None = None,
        retry_window_seconds: float | None = None,
        storage: RecoveryStorage | None = None,
        docker_client: DockerRestartClient | None = None,
        incident_db: IncidentDatabase | None = None,
    ) -> None:
        self.target_url = (
            target_url or os.getenv("SHOPEASE_URL", "http://127.0.0.1:8001")
        ).rstrip("/")
        self.container_name = (
            container_name or os.getenv("SHOPEASE_CONTAINER_NAME", "shopease-app")
        ).strip()
        self.restart_cooldown_seconds = (
            restart_cooldown_seconds
            if restart_cooldown_seconds is not None
            else float(os.getenv("RESTART_COOLDOWN_SECONDS", "60"))
        )
        self.max_retries = (
            max_retries
            if max_retries is not None
            else int(os.getenv("MAX_RECOVERY_RETRIES", "3"))
        )
        self.retry_window_seconds = (
            retry_window_seconds
            if retry_window_seconds is not None
            else float(os.getenv("RETRY_WINDOW_SECONDS", "600"))
        )
        self.storage = storage or RecoveryStorage()
        self.docker_client = docker_client or DockerRestartClient()
        self.incident_db = incident_db or IncidentDatabase(db_path=self.storage.db_path)

    def _is_shopease_healthy(self) -> tuple[bool, str]:
        """Check ShopEase /health directly before restarting."""
        try:
            response = requests.get(f"{self.target_url}/health", timeout=3.0)
            if response.status_code == 200:
                payload = response.json()
                if payload.get("status") == "healthy":
                    return True, "ShopEase /health returned 200 healthy"
                return False, f"ShopEase /health reported status={payload.get('status')}"
            return False, f"ShopEase /health returned HTTP {response.status_code}"
        except (requests.RequestException, ValueError) as exc:
            return False, f"ShopEase /health unreachable: {exc}"

    def _deactivate_shopease_failure(self, failure_key: str) -> tuple[bool, str, dict]:
        """Deactivate a specific ShopEase failure flag via HTTP API."""
        url = f"{self.target_url}/api/failures/{failure_key}/deactivate"
        control_key = os.getenv("SHOPEASE_CONTROL_KEY", "").strip()

        if not control_key:
            return False, "ShopEase control key is not configured.", {}
        try:
            response = requests.post(
                url,
                headers={"X-ShopEase-Key": control_key},
                timeout=5.0,
            )
            if response.ok:
                return (
                    True,
                    f"Deactivated '{failure_key}' on ShopEase.",
                    {"http_status": response.status_code, "response": response.json()},
                )
            return (
                False,
                f"ShopEase returned HTTP {response.status_code} when deactivating '{failure_key}'.",
                {"http_status": response.status_code},
            )
        except (requests.RequestException, ValueError) as exc:
            return (
                False,
                f"Failed to call ShopEase failure control API: {exc}",
                {"error": str(exc)},
            )

    def _execute_restart(self, sensitive: bool = False) -> tuple[str, str, dict]:
        """Restart the allowlisted ShopEase Docker container (with local HTTP fallback)."""
        if self.container_name not in get_allowed_containers():
            return (
                "blocked_unauthorized",
                f"Container '{self.container_name}' is not in the permitted allowlist.",
                {"container_name": self.container_name},
            )

        docker_result = self.docker_client.restart_container(self.container_name)
        if docker_result["success"]:
            return (
                "executed",
                str(docker_result["detail"]),
                docker_result,
            )

        # If Docker is not installed or the ShopEase container isn't running in Docker,
        # check if local ShopEase has simulated app_unavailable active and restore it.
        detail_lower = str(docker_result.get("detail", "")).lower()
        if (not docker_result.get("docker_available", True)) or (
            "no such container" in detail_lower
        ):
            ok, msg, details = self._deactivate_shopease_failure("app_unavailable")
            if ok:
                return (
                    "executed",
                    "ShopEase container not running in Docker; restored local ShopEase by deactivating app_unavailable.",
                    {
                        "execution_mode": "local_http_fallback",
                        "docker_info": docker_result,
                        "http_result": details,
                    },
                )
            return (
                "failed",
                f"{docker_result['detail']} Local ShopEase fallback also failed: {msg}",
                {"docker_info": docker_result, "http_result": details},
            )

        return (
            "failed",
            str(docker_result["detail"]),
            docker_result,
        )

    def _perform_operation(self, op: dict[str, object]) -> tuple[str, str, dict]:
        """Dispatch ONLY predefined operation types—never shell strings."""
        op_type = str(op["operation_type"])

        if op_type == "docker_restart":
            return self._execute_restart(sensitive=False)

        if op_type == "docker_restart_sensitive":
            return self._execute_restart(sensitive=True)

        if op_type == "shopease_deactivate_failure":
            failure_key = str(op["failure_key"])
            ok, msg, details = self._deactivate_shopease_failure(failure_key)
            return ("executed" if ok else "failed", msg, details)

        if op_type == "shopease_reset_all_sensitive":
            results = {}
            all_ok = True
            for key in (
                "app_unavailable",
                "high_response_time",
                "db_failure",
                "increased_error_rate",
            ):
                ok, msg, details = self._deactivate_shopease_failure(key)
                results[key] = {"ok": ok, "message": msg}
                if not ok:
                    all_ok = False
            return (
                "executed" if all_ok else "failed",
                "Reset all ShopEase failure flags." if all_ok else "Failed to reset one or more ShopEase flags.",
                {"reset_results": results},
            )

        if op_type == "system_cleanup":
            collected = gc.collect()
            return (
                "executed",
                f"Performed safe memory garbage collection (collected {collected} objects).",
                {"gc_collected": collected},
            )

        if op_type == "no_op":
            return (
                "executed",
                "Recorded manual investigation escalation; no automated change performed.",
                {"no_op": True},
            )

        return ("blocked_unauthorized", f"Unsupported operation type: {op_type}", {})

    def _check_safety_limits(
        self,
        op: dict[str, object],
        target: str,
        now: datetime,
        force_even_if_healthy: bool,
    ) -> tuple[str, str, dict] | None:
        """Check restart cooldown, max retry limits, and healthy-skip rules."""
        action_id = str(op["action_id"])
        is_restart = bool(op.get("is_restart"))

        # No-op escalations are never throttled
        if op["operation_type"] == "no_op":
            return None

        if is_restart:
            latest = self.storage.get_latest_execution(action_id, target)
            if latest:
                elapsed = (now - _parse_iso(latest["timestamp"])).total_seconds()
                if elapsed < self.restart_cooldown_seconds:
                    remaining = round(self.restart_cooldown_seconds - elapsed, 1)
                    return (
                        "blocked_cooldown",
                        (
                            f"Restart loop prevented: '{action_id}' already ran {round(elapsed, 1)}s ago. "
                            f"Wait {remaining}s before retrying."
                        ),
                        {
                            "cooldown_seconds": self.restart_cooldown_seconds,
                            "cooldown_remaining_seconds": remaining,
                        },
                    )

        since_iso = (now - timedelta(seconds=self.retry_window_seconds)).isoformat()
        attempts = self.storage.count_recent_executions(action_id, target, since_iso)
        if attempts >= self.max_retries:
            return (
                "blocked_max_retries",
                (
                    f"Maximum retry limit ({self.max_retries}) reached for '{action_id}' "
                    f"within {int(self.retry_window_seconds)}s. Escalating to human operator."
                ),
                {
                    "retries_used": attempts,
                    "max_retries": self.max_retries,
                    "retry_window_seconds": self.retry_window_seconds,
                },
            )

        if action_id == "restart_application" and not force_even_if_healthy:
            healthy, health_msg = self._is_shopease_healthy()
            if healthy:
                return (
                    "skipped_healthy",
                    f"Skipped container restart because target appears healthy ({health_msg}).",
                    {"health_check": health_msg},
                )

        return None

    def _save_and_track(self, record: dict) -> dict:
        """Persist action in RecoveryStorage and append to Incident Memory timeline."""
        execution_id = self.storage.record_action(record)
        saved = self.storage.get_action(execution_id) or record
        self.incident_db.record_recovery_step(saved)
        return saved

    def _update_and_track(
        self,
        execution_id: int,
        status: str,
        approved_by: str | None,
        approved_at: str | None,
        message: str,
        details: dict,
    ) -> dict | None:
        """Update action in RecoveryStorage and append to Incident Memory timeline."""
        updated = self.storage.update_action(
            execution_id,
            status=status,
            approved_by=approved_by,
            approved_at=approved_at,
            message=message,
            details=details,
        )
        if updated:
            self.incident_db.record_recovery_step(updated)
        return updated

    def execute(
        self,
        action_id: str,
        incident_id: int | None = None,
        triggered_by: str = "automatic",
        approved_by: str | None = None,
        force_even_if_healthy: bool = False,
    ) -> dict:
        """Validate allowlist, approvals, cooldowns, and retries, then execute."""
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        if not is_permitted_operation(action_id):
            logger.warning("Blocked unauthorized recovery action request: %r", action_id)
            return self._save_and_track(
                {
                    "timestamp": now_iso,
                    "incident_id": incident_id,
                    "action_id": str(action_id),
                    "target": "ShopEase",
                    "status": "blocked_unauthorized",
                    "requires_approval": False,
                    "approved_by": None,
                    "approved_at": None,
                    "triggered_by": triggered_by,
                    "message": (
                        f"Blocked unauthorized action {action_id!r}: not in the permitted operations allowlist."
                    ),
                    "details": {"reason": "not_in_allowlist"},
                }
            )

        op = get_permitted_operation(action_id)
        assert op is not None
        target = self.container_name if op.get("is_restart") else "ShopEase"
        requires_approval = bool(op.get("requires_approval"))

        if requires_approval and not approved_by:
            logger.info("Sensitive action '%s' queued for human approval.", action_id)
            return self._save_and_track(
                {
                    "timestamp": now_iso,
                    "incident_id": incident_id,
                    "action_id": action_id,
                    "target": target,
                    "status": "pending_approval",
                    "requires_approval": True,
                    "approved_by": None,
                    "approved_at": None,
                    "triggered_by": triggered_by,
                    "message": f"Sensitive action '{action_id}' requires human approval before execution.",
                    "details": {"risk_level": op["risk_level"]},
                }
            )

        blocked = self._check_safety_limits(op, target, now, force_even_if_healthy)
        if blocked:
            status, message, details = blocked
            logger.warning("Recovery action '%s' prevented (%s): %s", action_id, status, message)
            return self._save_and_track(
                {
                    "timestamp": now_iso,
                    "incident_id": incident_id,
                    "action_id": action_id,
                    "target": target,
                    "status": status,
                    "requires_approval": requires_approval,
                    "approved_by": approved_by,
                    "approved_at": now_iso if approved_by else None,
                    "triggered_by": triggered_by,
                    "message": message,
                    "details": details,
                }
            )

        status, message, details = self._perform_operation(op)
        logger.info("Recovery action '%s' finished with status=%s: %s", action_id, status, message)
        return self._save_and_track(
            {
                "timestamp": now_iso,
                "incident_id": incident_id,
                "action_id": action_id,
                "target": target,
                "status": status,
                "requires_approval": requires_approval,
                "approved_by": approved_by,
                "approved_at": now_iso if approved_by else None,
                "triggered_by": triggered_by,
                "message": message,
                "details": details,
            }
        )

    def execute_plan(self, plan: dict) -> dict:
        """Execute a recommendation dictionary produced by AIRecoveryEngine."""
        if "command" in plan or "shell_command" in plan:
            raw_cmd = plan.get("command") or plan.get("shell_command")
            return self.execute(
                action_id=f"raw_command:{raw_cmd}",
                incident_id=plan.get("incident_id"),
                triggered_by="rejected_raw_command",
            )

        recommended = plan.get("recommended_recovery_action", {})
        action_id = (
            recommended.get("action_id")
            if isinstance(recommended, dict)
            else plan.get("action_id")
        )
        return self.execute(
            action_id=str(action_id or ""),
            incident_id=plan.get("incident_id"),
            triggered_by="ai_recommendation",
        )

    def approve_action(
        self,
        execution_id: int,
        approved_by: str = "human_operator",
        force_even_if_healthy: bool = True,
    ) -> dict | None:
        """Approve and execute a pending sensitive action."""
        existing = self.storage.get_action(execution_id)
        if not existing:
            return None
        if existing["status"] != "pending_approval":
            return existing

        action_id = existing["action_id"]
        op = get_permitted_operation(action_id)
        if not op:
            return self._update_and_track(
                execution_id,
                status="blocked_unauthorized",
                approved_by=approved_by,
                approved_at=datetime.now(timezone.utc).isoformat(),
                message="Action is no longer in the permitted operations allowlist.",
                details={"reason": "not_in_allowlist"},
            )

        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        target = existing["target"]

        blocked = self._check_safety_limits(op, target, now, force_even_if_healthy)
        if blocked:
            status, message, details = blocked
            return self._update_and_track(
                execution_id,
                status=status,
                approved_by=approved_by,
                approved_at=now_iso,
                message=message,
                details=details,
            )

        status, message, details = self._perform_operation(op)
        return self._update_and_track(
            execution_id,
            status=status,
            approved_by=approved_by,
            approved_at=now_iso,
            message=message,
            details=details,
        )

    def reject_action(
        self, execution_id: int, rejected_by: str = "human_operator"
    ) -> dict | None:
        """Reject a pending sensitive action without executing it."""
        existing = self.storage.get_action(execution_id)
        if not existing:
            return None
        if existing["status"] != "pending_approval":
            return existing

        return self._update_and_track(
            execution_id,
            status="rejected_by_human",
            approved_by=rejected_by,
            approved_at=datetime.now(timezone.utc).isoformat(),
            message=f"Sensitive action '{existing['action_id']}' was rejected by {rejected_by}.",
            details={"rejected": True},
        )


recovery_executor = RecoveryExecutor()
