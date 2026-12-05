"""API routes for SENTINEL."""
import os
from contextlib import closing

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
import requests

from ai_recovery_engine.actions import list_authorized_actions
from ai_recovery_engine.planner import recovery_engine
from backend.security import is_auth_enabled, require_operator_key
from incident_history.database import incident_db
from monitoring_engine.monitor import monitoring_engine
from recovery_executor.allowlist import (
    get_allowed_containers,
    list_permitted_operations,
)
from recovery_executor.executor import recovery_executor
from verification_engine.verifier import verification_engine

router = APIRouter(prefix="/api", tags=["SENTINEL"])

CHAOS_FAILURE_KEYS = {
    "app_unavailable",
    "high_response_time",
    "db_failure",
    "increased_error_rate",
}


class InvestigateRequest(BaseModel):
    """Optional context supplied when triggering an incident investigation."""

    symptom: str | None = None
    notes: str | None = None


class ExecuteRequest(BaseModel):
    """Strict request schema forbidding arbitrary extra command fields."""

    model_config = ConfigDict(extra="forbid")

    action_id: str
    incident_id: int | None = None
    force_even_if_healthy: bool = False


class ApprovalRequest(BaseModel):
    """Human reviewer details when approving or rejecting a sensitive action."""

    reviewer: str = "human_operator"


class VerifyRequest(BaseModel):
    """Parameters for triggering post-recovery verification."""

    incident_id: int | None = None
    execution_id: int | None = None
    allow_retry: bool = True


@router.get("/health")
def health_check() -> JSONResponse:
    """Verify SENTINEL API, SQLite database, and background monitoring health."""
    db_ok = False
    try:
        with closing(monitoring_engine.storage._connect()) as conn:
            conn.execute("SELECT 1").fetchone()
        db_ok = True
    except Exception:
        db_ok = False

    status_code = 200 if db_ok else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ok" if db_ok else "unhealthy",
            "service": "SENTINEL",
            "database": "connected" if db_ok else "disconnected",
            "monitoring_running": monitoring_engine.is_running,
            "auth_enabled": is_auth_enabled(),
        },
    )


@router.get("/monitoring/status")
def get_monitoring_status() -> dict[str, object]:
    """Return monitoring configuration and the latest ShopEase check."""
    return {
        "service": monitoring_engine.service_name,
        "target_url": monitoring_engine.target_url,
        "monitoring_running": monitoring_engine.is_running,
        "interval_seconds": monitoring_engine.interval_seconds,
        "checks_completed": monitoring_engine.checks_completed,
        "last_check_at": monitoring_engine.last_check_at,
        "latest_check": monitoring_engine.storage.get_latest_check(),
    }


@router.get("/monitoring/history")
def get_monitoring_history(
    limit: int = Query(default=20, ge=1, le=200),
) -> dict[str, object]:
    """Return historical monitoring snapshots stored in SQLite."""
    checks = monitoring_engine.storage.get_checks(limit=limit)
    return {
        "count": len(checks),
        "checks": checks,
    }


@router.get("/monitoring/logs")
def get_monitoring_logs(
    limit: int = Query(default=50, ge=1, le=200),
    level: str | None = Query(default=None, description="Optional level filter such as ERROR"),
) -> dict[str, object]:
    """Return application error logs collected from ShopEase and stored in SQLite."""
    logs = monitoring_engine.storage.get_error_logs(limit=limit, level=level)
    return {
        "count": len(logs),
        "logs": logs,
    }


@router.get("/monitoring/events")
def get_abnormal_events(
    limit: int = Query(default=20, ge=1, le=200),
) -> dict[str, object]:
    """Return abnormal events sent to the Anomaly Detection Engine."""
    events = monitoring_engine.storage.get_abnormal_events(limit=limit)
    return {
        "count": len(events),
        "events": events,
    }


@router.get("/anomalies")
def get_anomalies() -> dict[str, object]:
    """Return latest anomaly detection results and analyzed abnormal events."""
    return monitoring_engine.anomaly_detector.get_status()


@router.get("/recovery/actions")
def get_authorized_actions() -> dict[str, object]:
    """List predefined, authorized recovery actions allowed for the AI engine."""
    actions = list_authorized_actions()
    return {"count": len(actions), "actions": actions}


@router.post("/recovery/investigate", dependencies=[Depends(require_operator_key)])
def investigate_incident(
    payload: InvestigateRequest | None = Body(default=None),
) -> dict[str, object]:
    """Run AI + deterministic root cause investigation on current monitoring data."""
    context = payload.model_dump(exclude_none=True) if payload else None
    return recovery_engine.investigate(incident_context=context)


@router.get("/recovery/investigations")
def list_investigations(
    limit: int = Query(default=20, ge=1, le=200),
) -> dict[str, object]:
    """Return saved incident investigation reports from SQLite."""
    investigations = recovery_engine.incident_storage.get_investigations(limit=limit)
    return {"count": len(investigations), "investigations": investigations}


@router.get("/recovery/investigations/{incident_id}")
def get_investigation(incident_id: int) -> dict[str, object]:
    """Return a single saved incident investigation report by ID."""
    report = recovery_engine.incident_storage.get_investigation_by_id(incident_id)
    if not report:
        raise HTTPException(status_code=404, detail=f"Investigation {incident_id} not found")
    return report


@router.get("/executor/allowlist")
def get_executor_allowlist() -> dict[str, object]:
    """Return permitted recovery operations, allowed containers, and safety limits."""
    operations = list_permitted_operations()
    return {
        "count": len(operations),
        "allowed_containers": sorted(get_allowed_containers()),
        "restart_cooldown_seconds": recovery_executor.restart_cooldown_seconds,
        "max_retries": recovery_executor.max_retries,
        "retry_window_seconds": recovery_executor.retry_window_seconds,
        "operations": operations,
    }


@router.post("/executor/execute", dependencies=[Depends(require_operator_key)])
def execute_recovery_action(payload: ExecuteRequest) -> JSONResponse:
    """Execute a predefined, allowlisted recovery action safely."""
    result = recovery_executor.execute(
        action_id=payload.action_id,
        incident_id=payload.incident_id,
        triggered_by="api",
        force_even_if_healthy=payload.force_even_if_healthy,
    )
    status_code = 403 if result["status"] == "blocked_unauthorized" else 200
    return JSONResponse(status_code=status_code, content=result)


@router.post(
    "/executor/execute-from-investigation/{incident_id}",
    dependencies=[Depends(require_operator_key)],
)
def execute_from_investigation(incident_id: int) -> JSONResponse:
    """Execute the authorized action recommended by a saved incident investigation."""
    report = recovery_engine.incident_storage.get_investigation_by_id(incident_id)
    if not report:
        raise HTTPException(status_code=404, detail=f"Investigation {incident_id} not found")
    result = recovery_executor.execute_plan(report)
    status_code = 403 if result["status"] == "blocked_unauthorized" else 200
    return JSONResponse(status_code=status_code, content=result)


@router.get("/executor/history")
def get_executor_history(
    limit: int = Query(default=50, ge=1, le=200),
    status: str | None = Query(default=None, description="Optional status filter"),
) -> dict[str, object]:
    """Return recorded recovery actions from SQLite."""
    actions = recovery_executor.storage.get_actions(limit=limit, status=status)
    return {"count": len(actions), "actions": actions}


@router.get("/executor/approvals/pending")
def get_pending_approvals() -> dict[str, object]:
    """Return sensitive recovery actions awaiting human approval."""
    pending = recovery_executor.storage.get_actions(limit=50, status="pending_approval")
    return {"count": len(pending), "pending": pending}


@router.post(
    "/executor/approvals/{execution_id}/approve",
    dependencies=[Depends(require_operator_key)],
)
def approve_recovery_action(
    execution_id: int,
    payload: ApprovalRequest | None = Body(default=None),
) -> dict[str, object]:
    """Approve and execute a pending sensitive recovery action."""
    reviewer = payload.reviewer if payload else "human_operator"
    result = recovery_executor.approve_action(execution_id, approved_by=reviewer)
    if not result:
        raise HTTPException(status_code=404, detail=f"Execution {execution_id} not found")
    return result


@router.post(
    "/executor/approvals/{execution_id}/reject",
    dependencies=[Depends(require_operator_key)],
)
def reject_recovery_action(
    execution_id: int,
    payload: ApprovalRequest | None = Body(default=None),
) -> dict[str, object]:
    """Reject a pending sensitive recovery action without executing it."""
    reviewer = payload.reviewer if payload else "human_operator"
    result = recovery_executor.reject_action(execution_id, rejected_by=reviewer)
    if not result:
        raise HTTPException(status_code=404, detail=f"Execution {execution_id} not found")
    return result


@router.post("/verification/verify", dependencies=[Depends(require_operator_key)])
def verify_recovery(
    payload: VerifyRequest | None = Body(default=None),
) -> dict[str, object]:
    """Verify ShopEase health, latency, and functionality after recovery; retry once or escalate."""
    req = payload or VerifyRequest()
    return verification_engine.verify_and_recover(
        incident_id=req.incident_id,
        execution_id=req.execution_id,
        allow_retry=req.allow_retry,
    )


@router.get("/verification/history")
def get_verification_history(
    limit: int = Query(default=20, ge=1, le=200),
) -> dict[str, object]:
    """Return post-recovery verification records stored in SQLite."""
    results = incident_db.get_verification_results(limit=limit)
    return {"count": len(results), "verifications": results}


@router.get("/incidents")
def list_incidents(
    limit: int = Query(default=20, ge=1, le=200),
    status: str | None = Query(default=None),
    symptom_category: str | None = Query(default=None),
) -> dict[str, object]:
    """Return incidents stored in SQLite Incident Memory."""
    incidents = incident_db.list_incidents(
        limit=limit,
        status=status,
        symptom_category=symptom_category,
    )
    return {"count": len(incidents), "incidents": incidents}


@router.get("/incidents/similar")
def find_similar_incidents(
    symptom_category: str | None = Query(default=None),
    query: str = Query(default=""),
    action_id: str | None = Query(default=None),
    limit: int = Query(default=5, ge=1, le=50),
) -> dict[str, object]:
    """Retrieve similar previous incidents and their recovery outcomes."""
    similar = incident_db.find_similar_incidents(
        symptom_category=symptom_category,
        query_text=query,
        action_id=action_id,
        limit=limit,
    )
    return {"count": len(similar), "similar_incidents": similar}


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: int) -> dict[str, object]:
    """Return a single incident summary from Incident Memory."""
    incident = incident_db.get_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
    return incident


@router.get("/incidents/{incident_id}/timeline")
def get_incident_timeline(incident_id: int) -> dict[str, object]:
    """Return the complete chronological timeline, investigation, actions, and verification outcomes."""
    timeline = incident_db.get_incident_timeline(incident_id)
    if not timeline:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
    return timeline


def _toggle_chaos_failure(failure_name: str, action: str) -> dict[str, object]:
    if failure_name not in CHAOS_FAILURE_KEYS:
        raise HTTPException(status_code=400, detail=f"Unsupported failure type: {failure_name}")
    url = f"{monitoring_engine.target_url}/api/failures/{failure_name}/{action}"
    try:
        control_key = os.getenv("SHOPEASE_CONTROL_KEY", "").strip()

        if not control_key:
            raise HTTPException(
                status_code=503,
                detail="ShopEase control key is not configured.",
            )

        resp = requests.post(
            url,
            headers={"X-ShopEase-Key": control_key},
            timeout=3.0,
        )
        resp.raise_for_status()
        return {"reachable": True, **resp.json()}

    except requests.RequestException as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Unable to reach ShopEase failure control API: {exc}",
        ) from exc


@router.get("/chaos/failures")
def get_chaos_failures() -> dict[str, object]:
    """Proxy current ShopEase failure simulation states for the Chaos Lab."""
    url = f"{monitoring_engine.target_url}/api/failures"
    try:
        resp = requests.get(url, timeout=2.0)
        resp.raise_for_status()
        return {
            "reachable": True,
            "target_url": monitoring_engine.target_url,
            "states": resp.json(),
        }
    except requests.RequestException as exc:
        return {
            "reachable": False,
            "target_url": monitoring_engine.target_url,
            "states": {},
            "error": str(exc),
        }


@router.post(
    "/chaos/failures/{failure_name}/activate",
    dependencies=[Depends(require_operator_key)],
)
def activate_chaos_failure(failure_name: str) -> dict[str, object]:
    """Activate a controlled failure on ShopEase via SENTINEL Chaos Lab."""
    return _toggle_chaos_failure(failure_name, "activate")


@router.post(
    "/chaos/failures/{failure_name}/deactivate",
    dependencies=[Depends(require_operator_key)],
)
def deactivate_chaos_failure(failure_name: str) -> dict[str, object]:
    """Deactivate a controlled failure on ShopEase via SENTINEL Chaos Lab."""
    return _toggle_chaos_failure(failure_name, "deactivate")


@router.get("/dashboard/summary")
def get_dashboard_summary() -> dict[str, object]:
    """Return real-time aggregated telemetry, AI, recovery, verification, and history data."""
    latest_check = monitoring_engine.storage.get_latest_check()
    all_incidents = incident_db.list_incidents(limit=50)
    active_incidents = sum(1 for inc in all_incidents if inc.get("status") != "resolved")

    if latest_check is None:
        healthy_services = 0
        unhealthy_services = 0
    elif latest_check["is_available"] and latest_check["status"] == "healthy":
        healthy_services = 1
        unhealthy_services = 0
    else:
        healthy_services = 0
        unhealthy_services = 1

    investigations = recovery_engine.incident_storage.get_investigations(limit=1)
    actions = recovery_executor.storage.get_actions(limit=10)
    pending_approvals = recovery_executor.storage.get_actions(
        limit=10, status="pending_approval"
    )
    verifications = incident_db.get_verification_results(limit=1)

    return {
        "auth_enabled": is_auth_enabled(),
        "overview": {
            "total_services": 1,
            "healthy_services": healthy_services,
            "unhealthy_services": unhealthy_services,
            "active_incidents": active_incidents,
        },
        "monitoring": {
            "service": monitoring_engine.service_name,
            "target_url": monitoring_engine.target_url,
            "public_url": os.getenv("SHOPEASE_PUBLIC_URL", "").strip(),
            "monitoring_running": monitoring_engine.is_running,
            "interval_seconds": monitoring_engine.interval_seconds,
            "checks_completed": monitoring_engine.checks_completed,
            "last_check_at": monitoring_engine.last_check_at,
            "latest_check": latest_check,
            "history": monitoring_engine.storage.get_checks(limit=20),
            "error_logs": monitoring_engine.storage.get_error_logs(limit=15, level="ERROR"),
        },
        "ai_investigation": {
            "latest": investigations[0] if investigations else None,
        },
        "autonomous_recovery": {
            "latest": actions[0] if actions else None,
            "pending_approvals": pending_approvals,
            "recent_actions": actions,
            "authorized_actions": list_authorized_actions(),
        },
        "verification": {
            "latest": verifications[0] if verifications else None,
        },
        "incident_history": {
            "count": len(all_incidents),
            "incidents": all_incidents[:20],
        },
    }
