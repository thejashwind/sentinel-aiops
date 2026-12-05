"""Predefined, authorized recovery actions for SENTINEL.

The AI Recovery Engine is strictly restricted to selecting from this
whitelist. Arbitrary shell commands or custom actions are never permitted.
"""

AUTHORIZED_RECOVERY_ACTIONS: dict[str, dict[str, object]] = {
    "restart_application": {
        "action_id": "restart_application",
        "title": "Restart / Restore Target Application",
        "description": "Safely restarts the unhealthy ShopEase Docker container or restores availability.",
        "risk_level": "medium",
        "requires_approval": False,
    },
    "restore_database_connection": {
        "action_id": "restore_database_connection",
        "title": "Restore Database Connection",
        "description": "Resets and restores the application's database connection pool.",
        "risk_level": "low",
        "requires_approval": False,
    },
    "clear_latency_bottleneck": {
        "action_id": "clear_latency_bottleneck",
        "title": "Mitigate High Response Latency",
        "description": "Clears active latency bottlenecks and restores normal response times.",
        "risk_level": "low",
        "requires_approval": False,
    },
    "reset_error_state": {
        "action_id": "reset_error_state",
        "title": "Stabilize Application Error State",
        "description": "Resets failing application state to reduce elevated HTTP 500 error rates.",
        "risk_level": "low",
        "requires_approval": False,
    },
    "free_resources": {
        "action_id": "free_resources",
        "title": "Free System CPU / Memory Resources",
        "description": "Clears caches or recycles worker resources to relieve CPU/memory pressure.",
        "risk_level": "low",
        "requires_approval": False,
    },
    "recreate_container": {
        "action_id": "recreate_container",
        "title": "Force Restart Target Container (Sensitive)",
        "description": "Sensitive action: forcefully restarts the target container; requires human approval.",
        "risk_level": "high",
        "requires_approval": True,
    },
    "reset_database_state": {
        "action_id": "reset_database_state",
        "title": "Reset Application & Database State (Sensitive)",
        "description": "Sensitive action: resets all application fault states; requires human approval.",
        "risk_level": "high",
        "requires_approval": True,
    },
    "manual_investigation": {
        "action_id": "manual_investigation",
        "title": "Escalate for Manual Investigation",
        "description": "Takes no automated action when evidence is insufficient or root cause is uncertain.",
        "risk_level": "none",
        "requires_approval": False,
    },
}


def is_authorized_action(action_id: str | None) -> bool:
    """Return True only if action_id exists in the predefined whitelist."""
    return bool(action_id and action_id in AUTHORIZED_RECOVERY_ACTIONS)


def get_authorized_action(action_id: str) -> dict[str, object]:
    """Return metadata for an authorized action, raising ValueError if invalid."""
    if not is_authorized_action(action_id):
        raise ValueError(f"Unauthorized recovery action requested: {action_id!r}")
    return {**AUTHORIZED_RECOVERY_ACTIONS[action_id], "authorized": True}


def list_authorized_actions() -> list[dict[str, object]]:
    """Return all predefined authorized recovery actions."""
    return [
        {**action, "authorized": True}
        for action in AUTHORIZED_RECOVERY_ACTIONS.values()
    ]
