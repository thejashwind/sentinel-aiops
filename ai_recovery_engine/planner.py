"""AI Recovery Engine for SENTINEL.

Investigates incidents using application logs, health-check results, response
time, CPU/memory metrics, and previous incident records. Combines deterministic
rules with an external AI API and restricts recommendations strictly to
predefined, authorized recovery actions.
"""

from datetime import datetime, timezone
import logging

from ai_recovery_engine.actions import (
    get_authorized_action,
    is_authorized_action,
    list_authorized_actions,
)
from ai_recovery_engine.ai_client import AIInvestigationClient
from ai_recovery_engine.storage import IncidentInvestigationStorage
from incident_history.database import IncidentDatabase
from monitoring_engine.storage import MonitoringStorage

logger = logging.getLogger("sentinel.ai_recovery")

HIGH_LATENCY_MS = 1000.0
HIGH_ERROR_RATE_PERCENT = 20.0
HIGH_CPU_PERCENT = 90.0
HIGH_MEMORY_PERCENT = 90.0
RECENT_LOG_WINDOW_SECONDS = 90.0

ACTION_TO_SYMPTOM: dict[str, str] = {
    "restart_application": "app_unavailable",
    "recreate_container": "app_unavailable",
    "restore_database_connection": "database_failure",
    "clear_latency_bottleneck": "high_response_time",
    "reset_error_state": "high_error_rate",
    "free_resources": "resource_exhaustion",
    "manual_investigation": "uncertain",
}


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _is_recent(log_ts: str | None, reference_ts: datetime | None, window_sec: float) -> bool:
    if reference_ts is None:
        return False
    dt = _parse_iso(log_ts)
    if dt is None:
        return False
    return abs((reference_ts - dt).total_seconds()) <= window_sec


def _infer_symptom_and_query(
    latest_check: dict | None,
    recent_logs: list[dict],
    incident_context: dict | None,
) -> tuple[str | None, str]:
    parts: list[str] = []
    if incident_context:
        parts.append(str(incident_context.get("symptom") or ""))
        parts.append(str(incident_context.get("notes") or ""))
    for log in recent_logs[:5]:
        parts.append(str(log.get("message") or ""))

    symptom_category = None
    if latest_check:
        parts.append(str(latest_check.get("error_message") or ""))
        if (not latest_check["is_available"]) or latest_check["status"] == "unavailable":
            symptom_category = "app_unavailable"
        elif latest_check["database_status"] == "disconnected" or latest_check["status"] == "unhealthy":
            symptom_category = "database_failure"
        elif latest_check["error_rate_percent"] >= HIGH_ERROR_RATE_PERCENT:
            symptom_category = "high_error_rate"
        elif latest_check["response_time_ms"] > HIGH_LATENCY_MS:
            symptom_category = "high_response_time"
        elif (
            latest_check["cpu_percent"] >= HIGH_CPU_PERCENT
            or latest_check["memory_percent"] >= HIGH_MEMORY_PERCENT
        ):
            symptom_category = "resource_exhaustion"

    return symptom_category, " ".join(p for p in parts if p).strip()


class AIRecoveryEngine:
    """Investigates incidents and selects an authorized recovery action."""

    def __init__(
        self,
        monitoring_storage: MonitoringStorage | None = None,
        incident_storage: IncidentInvestigationStorage | None = None,
        ai_client: AIInvestigationClient | None = None,
        incident_memory: IncidentDatabase | None = None,
    ) -> None:
        self.monitoring_storage = monitoring_storage or MonitoringStorage()
        self.incident_storage = incident_storage or IncidentInvestigationStorage()
        self.ai_client = ai_client or AIInvestigationClient()
        self.incident_memory = incident_memory or IncidentDatabase(
            db_path=self.incident_storage.db_path
        )

    def collect_evidence(self, incident_context: dict | None = None) -> dict:
        """Gather all 5 evidence sources plus similar past incidents from SQLite."""
        checks = self.monitoring_storage.get_checks(limit=5)
        latest_check = checks[0] if checks else None
        reference_dt = _parse_iso(latest_check["timestamp"]) if latest_check else None

        all_logs = self.monitoring_storage.get_error_logs(limit=20)
        recent_logs = [
            log
            for log in all_logs
            if _is_recent(log.get("log_timestamp"), reference_dt, RECENT_LOG_WINDOW_SECONDS)
        ]

        abnormal_events = self.monitoring_storage.get_abnormal_events(limit=10)
        recent_events = [
            evt
            for evt in abnormal_events
            if _is_recent(evt.get("timestamp"), reference_dt, 30.0)
        ]

        symptom_category, query_text = _infer_symptom_and_query(
            latest_check, recent_logs, incident_context
        )
        similar_incidents = self.incident_memory.find_similar_incidents(
            symptom_category=symptom_category,
            query_text=query_text,
            limit=5,
        )
        previous_incidents = (
            similar_incidents
            if similar_incidents
            else self.incident_storage.get_previous_incidents(limit=5)
        )

        response_times = [c["response_time_ms"] for c in checks]
        cpu_values = [c["cpu_percent"] for c in checks]
        mem_values = [c["memory_percent"] for c in checks]

        summary_points: list[str] = []
        if latest_check:
            summary_points.append(
                f"Health check: status={latest_check['status']}, available={latest_check['is_available']}, "
                f"http_status={latest_check['http_status']}, database={latest_check['database_status']}."
            )
            summary_points.append(
                f"Response time: latest={latest_check['response_time_ms']} ms, "
                f"recent_avg={round(sum(response_times) / len(response_times), 2)} ms."
            )
            summary_points.append(
                f"System resources: CPU={latest_check['cpu_percent']}%, "
                f"Memory={latest_check['memory_percent']}% ({latest_check['memory_used_mb']} MB)."
            )
            if latest_check["error_rate_percent"] > 0:
                summary_points.append(
                    f"Application error rate: {latest_check['error_rate_percent']}%."
                )
        else:
            summary_points.append("No health-check records are available in SQLite yet.")

        if recent_logs:
            summary_points.append(
                f"Collected {len(recent_logs)} recent application error log(s); "
                f"latest: '{recent_logs[0]['message']}'."
            )
        else:
            summary_points.append("No recent application error logs found around the latest check.")

        if similar_incidents:
            top = similar_incidents[0]
            summary_points.append(
                f"Found {len(similar_incidents)} similar previous incident(s) in Incident Memory; "
                f"most similar (#{top['incident_id']}, {top['similarity_reason']}) used action "
                f"'{top['recommended_action_id']}' with outcome '{top['recovery_outcome']}'."
            )
        elif previous_incidents:
            summary_points.append(
                f"Found {len(previous_incidents)} previous incident record(s) in history; "
                f"most recent action was '{previous_incidents[0]['recommended_action_id']}'."
            )
        else:
            summary_points.append("No previous incident records found in history.")

        return {
            "health_check": latest_check,
            "response_time": {
                "latest_ms": latest_check["response_time_ms"] if latest_check else None,
                "recent_avg_ms": round(sum(response_times) / len(response_times), 2) if response_times else None,
                "recent_max_ms": max(response_times) if response_times else None,
            },
            "cpu_and_memory": {
                "latest_cpu_percent": latest_check["cpu_percent"] if latest_check else None,
                "avg_cpu_percent": round(sum(cpu_values) / len(cpu_values), 2) if cpu_values else None,
                "latest_memory_percent": latest_check["memory_percent"] if latest_check else None,
                "avg_memory_percent": round(sum(mem_values) / len(mem_values), 2) if mem_values else None,
                "latest_memory_used_mb": latest_check["memory_used_mb"] if latest_check else None,
            },
            "application_logs": recent_logs[:10],
            "abnormal_events": recent_events,
            "previous_incidents": previous_incidents,
            "similar_previous_incidents": similar_incidents,
            "summary_points": summary_points,
        }

    def _run_deterministic_rules(
        self, evidence: dict, incident_context: dict | None = None
    ) -> dict:
        """Evaluate evidence with explicit deterministic rules before/alongside AI."""
        latest = evidence["health_check"]
        recent_logs = evidence["application_logs"]
        prev_incidents = evidence["previous_incidents"]
        symptom_hint = (incident_context or {}).get("symptom")

        if latest is None:
            return {
                "sufficient_evidence": False,
                "is_uncertain": True,
                "findings": ["No monitoring checks recorded yet."],
                "incident_description": (
                    f"Investigation requested ({symptom_hint})"
                    if symptom_hint
                    else "Investigation requested with no monitoring checks available."
                ),
                "likely_root_cause": (
                    "Uncertain — insufficient evidence. No health-check results, metrics, "
                    "or recent logs exist yet to determine why the service may be affected."
                ),
                "impact_on_application": "Unknown impact because baseline telemetry has not been collected.",
                "recommended_action_id": "manual_investigation",
                "reason_for_selecting_action": (
                    "Selected manual investigation because monitoring evidence is missing, "
                    "and automated changes without evidence are unsafe."
                ),
            }

        findings: list[str] = []
        log_text = " ".join(log.get("message", "").lower() for log in recent_logs)
        recurring_note = ""

        # Check ordered failure rules based on real monitoring signals
        is_unavailable = (not latest["is_available"]) or latest["status"] == "unavailable"
        db_down = (
            latest["database_status"] == "disconnected"
            or latest["status"] == "unhealthy"
            or (
                latest["database_status"] != "connected"
                and ("database" in log_text or "sqlite" in log_text)
            )
        )
        high_errors = latest["error_rate_percent"] >= HIGH_ERROR_RATE_PERCENT
        high_latency = latest["response_time_ms"] > HIGH_LATENCY_MS
        high_cpu = latest["cpu_percent"] >= HIGH_CPU_PERCENT
        high_memory = latest["memory_percent"] >= HIGH_MEMORY_PERCENT

        if is_unavailable:
            findings.append(
                f"Application unreachable or returning 503 unavailable (http_status={latest['http_status']})."
            )
        if db_down:
            findings.append(
                f"Database reported disconnected/unhealthy (database_status={latest['database_status']})."
            )
        if high_errors:
            findings.append(
                f"Elevated error rate observed ({latest['error_rate_percent']}%)."
            )
        if high_latency:
            findings.append(
                f"Response time ({latest['response_time_ms']} ms) exceeded {HIGH_LATENCY_MS} ms threshold."
            )
        if high_cpu:
            findings.append(f"CPU usage ({latest['cpu_percent']}%) reached critical level.")
        if high_memory:
            findings.append(f"Memory usage ({latest['memory_percent']}%) reached critical level.")

        if not findings:
            return {
                "sufficient_evidence": False,
                "is_uncertain": True,
                "findings": ["Health check is healthy and metrics are within normal thresholds."],
                "incident_description": (
                    f"Incident investigation triggered for '{symptom_hint}', but all current metrics are healthy."
                    if symptom_hint
                    else "Investigation ran while health checks, latency, error rate, and resources appear healthy."
                ),
                "likely_root_cause": (
                    "Uncertain — insufficient evidence of an active fault. Current health checks, "
                    "response times, CPU/memory metrics, and recent error logs show no clear anomaly."
                ),
                "impact_on_application": "No measurable degradation observed in current monitoring telemetry.",
                "recommended_action_id": "manual_investigation",
                "reason_for_selecting_action": (
                    "Evidence is insufficient to confirm a specific fault, so manual investigation "
                    "is selected instead of performing an unnecessary recovery action."
                ),
            }

        # Prioritize highest-severity fault into an authorized action
        if is_unavailable:
            action_id = "restart_application"
            desc = "ShopEase became unavailable and failed health checks."
            cause = (
                "The ShopEase process stopped responding or is actively rejecting requests with HTTP 503 "
                f"({latest['error_message'] or 'connection refused/unavailable'})."
            )
            impact = "Users cannot access ShopEase pages, products, or login."
            reason = (
                "Application unavailability confirmed by failed health check; restarting/restoring the "
                "application is the safest authorized action to restore availability."
            )
        elif db_down:
            action_id = "restore_database_connection"
            desc = "ShopEase database connectivity failed."
            cause = (
                "ShopEase cannot connect to its SQLite database, causing /health to report "
                f"'disconnected' and database-backed requests to fail ({latest['error_message'] or 'DB error in logs'})."
            )
            impact = "Product catalog (/products) and user login (/login) fail for shoppers."
            reason = (
                "Health check reports database='disconnected' and logs show database connection errors; "
                "restoring the database connection directly addresses the root cause."
            )
        elif high_errors:
            action_id = "reset_error_state"
            desc = f"ShopEase is experiencing an elevated HTTP 500 error rate ({latest['error_rate_percent']}%)."
            cause = (
                "Application request handlers are throwing internal server errors, driving up the "
                "failure rate and generating ERROR logs."
            )
            impact = "A high percentage of customer requests fail with HTTP 500 errors."
            reason = (
                "Metrics confirm an elevated error rate alongside recent ERROR logs; resetting the "
                "failing error state stabilizes request processing."
            )
        elif high_latency:
            action_id = "clear_latency_bottleneck"
            desc = f"ShopEase response time spiked to {latest['response_time_ms']} ms."
            cause = (
                "Request processing latency exceeds the 1000 ms threshold without database disconnection "
                "or full outage, indicating a slow request/latency bottleneck."
            )
            impact = "Pages and APIs respond sluggishly, degrading shopper experience."
            reason = (
                "Response time telemetry clearly exceeds threshold while DB and availability remain intact; "
                "clearing the latency bottleneck directly targets the slowdown."
            )
        else:
            action_id = "free_resources"
            desc = (
                f"Host resource pressure detected (CPU={latest['cpu_percent']}%, "
                f"Memory={latest['memory_percent']}%)."
            )
            cause = "High CPU or memory utilization on the host machine is straining the service."
            impact = "Risk of slow responses, request timeouts, or service instability."
            reason = (
                "CPU/memory metrics crossed critical thresholds; freeing host resources reduces "
                "pressure safely."
            )

        matching_prev = [
            inc for inc in prev_incidents if inc.get("recommended_action_id") == action_id
        ]
        if matching_prev:
            latest_outcome = matching_prev[0].get("recovery_outcome", "recorded")
            recurring_note = (
                f" Note: {len(matching_prev)} similar previous incident(s) shared this pattern "
                f"(latest outcome: {latest_outcome})."
            )

        return {
            "sufficient_evidence": True,
            "is_uncertain": False,
            "findings": findings,
            "incident_description": desc,
            "likely_root_cause": cause + recurring_note,
            "impact_on_application": impact,
            "recommended_action_id": action_id,
            "reason_for_selecting_action": reason,
        }

    def investigate(
        self, incident_context: dict | None = None, save: bool = True
    ) -> dict:
        """Investigate an incident using evidence, rules, and AI API reasoning."""
        evidence = self.collect_evidence(incident_context=incident_context)
        deterministic = self._run_deterministic_rules(evidence, incident_context)
        authorized_catalog = list_authorized_actions()

        if not deterministic["sufficient_evidence"]:
            # Safety rule: when monitoring evidence is insufficient, do not let
            # an LLM hallucinate a confident cause or trigger an automated action.
            selected_action_id = "manual_investigation"
            ai_result = None
            analysis_source = "deterministic_rules (insufficient_evidence_guard)"
        else:
            ai_result, analysis_source = self.ai_client.analyze(
                evidence, deterministic, authorized_catalog
            )
            selected_action_id = deterministic["recommended_action_id"]
            ai_action_accepted = False

            if ai_result:
                ai_action_id = ai_result.get("recommended_action_id")
                if is_authorized_action(ai_action_id):
                    selected_action_id = str(ai_action_id)
                    ai_action_accepted = True
                else:
                    logger.warning(
                        "Rejected unauthorized AI action %r; falling back to %s",
                        ai_action_id,
                        selected_action_id,
                    )
                    analysis_source += " [unauthorized AI action blocked]"

        is_uncertain = bool(deterministic["is_uncertain"])
        if ai_result and not deterministic["sufficient_evidence"]:
            is_uncertain = True
        elif ai_result and ai_result.get("is_uncertain"):
            is_uncertain = True
            selected_action_id = "manual_investigation"

        chosen = ai_result if (ai_result and deterministic["sufficient_evidence"]) else deterministic
        authorized_action = get_authorized_action(selected_action_id)
        reason_text = (
            (chosen.get("reason_for_selecting_action") or deterministic["reason_for_selecting_action"])
            if (ai_result and deterministic["sufficient_evidence"] and ai_action_accepted)
            else deterministic["reason_for_selecting_action"]
        )

        report = {
            "incident_id": None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service": "ShopEase",
            "incident_description": (
                chosen.get("incident_description") or deterministic["incident_description"]
            ),
            "evidence_collected": evidence,
            "likely_root_cause": (
                chosen.get("likely_root_cause") or deterministic["likely_root_cause"]
            ),
            "is_uncertain": is_uncertain,
            "impact_on_application": (
                chosen.get("impact_on_application") or deterministic["impact_on_application"]
            ),
            "recommended_recovery_action": authorized_action,
            "reason_for_selecting_action": reason_text,
            "analysis_source": analysis_source,
            "deterministic_assessment": deterministic,
        }

        if save:
            report["incident_id"] = self.incident_storage.save_investigation(report)
            symptom_category = ACTION_TO_SYMPTOM.get(selected_action_id, "uncertain")
            self.incident_memory.record_incident_from_investigation(
                report, symptom_category=symptom_category
            )

        return report

    def plan_recovery(self, anomaly: dict) -> dict:
        """Backwards-compatible entry point delegating to investigate()."""
        return self.investigate(incident_context=anomaly)


recovery_engine = AIRecoveryEngine()
