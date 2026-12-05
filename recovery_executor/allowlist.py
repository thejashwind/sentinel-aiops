"""Allowlist of permitted recovery operations and Docker targets for SENTINEL.

Only operations explicitly registered here can ever be executed by the
Recovery Executor. Arbitrary shell commands or unknown operations are blocked.
"""

import os
import re

CONTAINER_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")

PERMITTED_OPERATIONS: dict[str, dict[str, object]] = {
    "restart_application": {
        "action_id": "restart_application",
        "title": "Restart Unhealthy Application Container",
        "operation_type": "docker_restart",
        "requires_approval": False,
        "is_restart": True,
        "risk_level": "medium",
        "description": "Restarts the allowlisted ShopEase Docker container when unhealthy (or restores local ShopEase availability).",
    },
    "restore_database_connection": {
        "action_id": "restore_database_connection",
        "title": "Restore Database Connection",
        "operation_type": "shopease_deactivate_failure",
        "failure_key": "db_failure",
        "requires_approval": False,
        "is_restart": False,
        "risk_level": "low",
        "description": "Deactivates database failure simulation and restores ShopEase SQLite connectivity.",
    },
    "clear_latency_bottleneck": {
        "action_id": "clear_latency_bottleneck",
        "title": "Mitigate High Response Latency",
        "operation_type": "shopease_deactivate_failure",
        "failure_key": "high_response_time",
        "requires_approval": False,
        "is_restart": False,
        "risk_level": "low",
        "description": "Deactivates high response latency simulation in ShopEase.",
    },
    "reset_error_state": {
        "action_id": "reset_error_state",
        "title": "Stabilize Application Error State",
        "operation_type": "shopease_deactivate_failure",
        "failure_key": "increased_error_rate",
        "requires_approval": False,
        "is_restart": False,
        "risk_level": "low",
        "description": "Deactivates elevated HTTP 500 error-rate simulation in ShopEase.",
    },
    "free_resources": {
        "action_id": "free_resources",
        "title": "Free System Resources",
        "operation_type": "system_cleanup",
        "requires_approval": False,
        "is_restart": False,
        "risk_level": "low",
        "description": "Runs non-destructive in-process memory garbage collection.",
    },
    "recreate_container": {
        "action_id": "recreate_container",
        "title": "Force Restart Target Container (Sensitive)",
        "operation_type": "docker_restart_sensitive",
        "requires_approval": True,
        "is_restart": True,
        "risk_level": "high",
        "description": "Sensitive operation: forcefully restarts the target Docker container after human approval.",
    },
    "reset_database_state": {
        "action_id": "reset_database_state",
        "title": "Reset Application & Database State (Sensitive)",
        "operation_type": "shopease_reset_all_sensitive",
        "requires_approval": True,
        "is_restart": False,
        "risk_level": "high",
        "description": "Sensitive operation: resets all ShopEase failure states after human approval.",
    },
    "manual_investigation": {
        "action_id": "manual_investigation",
        "title": "Escalate for Manual Investigation",
        "operation_type": "no_op",
        "requires_approval": False,
        "is_restart": False,
        "risk_level": "none",
        "description": "Takes no automated recovery action and records an escalation for a human operator.",
    },
}


def get_allowed_containers() -> set[str]:
    """Return the set of Docker container names SENTINEL is allowed to manage."""
    configured = os.getenv("SHOPEASE_CONTAINER_NAME", "shopease-app").strip()
    allowed = {"shopease-app", "shopease"}
    if configured and CONTAINER_NAME_PATTERN.match(configured):
        allowed.add(configured)
    return allowed


def is_permitted_operation(action_id: str | None) -> bool:
    """Return True only if action_id is present in PERMITTED_OPERATIONS."""
    return bool(action_id and action_id in PERMITTED_OPERATIONS)


def get_permitted_operation(action_id: str) -> dict[str, object] | None:
    """Return operation metadata for an allowlisted action, or None."""
    op = PERMITTED_OPERATIONS.get(action_id)
    return dict(op) if op else None


def list_permitted_operations() -> list[dict[str, object]]:
    """Return all allowlisted recovery operations."""
    return [dict(op) for op in PERMITTED_OPERATIONS.values()]
