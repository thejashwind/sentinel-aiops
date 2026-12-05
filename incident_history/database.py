"""Incident Memory SQLite database for SENTINEL.

Stores incidents, root cause investigations, recovery actions, verification
outcomes, and full chronological incident timelines. Retrieves similar past
incidents to inform future AI investigations.
"""

from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3

DEFAULT_DB_PATH = Path(
    os.getenv(
        "SENTINEL_DB_PATH",
        str(Path(__file__).resolve().parent.parent / "sentinel.db"),
    )
)

SEARCH_KEYWORDS = (
    "database",
    "sqlite",
    "disconnected",
    "unavailable",
    "503",
    "500",
    "latency",
    "response",
    "timeout",
    "cpu",
    "memory",
    "error",
)


class IncidentDatabase:
    """SQLite-backed Incident Memory and Timeline store for SENTINEL."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _table_exists(self, conn: sqlite3.Connection, table_name: str) -> bool:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,),
        ).fetchone()
        return row is not None

    def init_db(self) -> None:
        """Initialize Incident Memory, verification results, and timeline tables."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    service TEXT NOT NULL,
                    symptom_category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    investigation_id INTEGER,
                    root_cause TEXT,
                    recommended_action_id TEXT,
                    latest_execution_id INTEGER,
                    recovery_outcome TEXT NOT NULL,
                    resolution_summary TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS verification_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    incident_id INTEGER,
                    execution_id INTEGER,
                    service TEXT NOT NULL,
                    health_ok INTEGER NOT NULL,
                    app_working INTEGER NOT NULL,
                    http_status INTEGER,
                    response_time_ms REAL NOT NULL,
                    outcome TEXT NOT NULL,
                    retry_performed INTEGER NOT NULL,
                    retry_action_id TEXT,
                    escalated INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    details_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS incident_timeline (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id INTEGER NOT NULL,
                    timestamp TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    metadata_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def add_timeline_event(
        self,
        incident_id: int,
        stage: str,
        actor: str,
        summary: str,
        metadata: dict | None = None,
        timestamp: str | None = None,
    ) -> int:
        """Append a chronological step to an incident's timeline."""
        self.init_db()
        ts = timestamp or datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                INSERT INTO incident_timeline (
                    incident_id, timestamp, stage, actor, summary, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (incident_id, ts, stage, actor, summary, json.dumps(metadata or {})),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def record_incident_from_investigation(
        self,
        report: dict,
        symptom_category: str,
    ) -> int:
        """Create or update an Incident Memory record from an investigation report."""
        self.init_db()
        inv_id = report.get("incident_id")
        now = report["timestamp"]
        action_id = report["recommended_recovery_action"]["action_id"]
        status = "uncertain" if report.get("is_uncertain") else "investigated"
        outcome = "manual_review" if report.get("is_uncertain") else "pending"

        with closing(self._connect()) as conn:
            existing = None
            if inv_id is not None:
                existing = conn.execute(
                    "SELECT id FROM incidents WHERE id = ? OR investigation_id = ?",
                    (inv_id, inv_id),
                ).fetchone()

            if existing:
                incident_id = int(existing["id"])
                conn.execute(
                    """
                    UPDATE incidents
                    SET updated_at = ?, symptom_category = ?, title = ?,
                        description = ?, status = ?, investigation_id = ?,
                        root_cause = ?, recommended_action_id = ?, recovery_outcome = ?
                    WHERE id = ?
                    """,
                    (
                        now,
                        symptom_category,
                        report["incident_description"],
                        report["incident_description"],
                        status,
                        inv_id,
                        report["likely_root_cause"],
                        action_id,
                        outcome,
                        incident_id,
                    ),
                )
            else:
                if inv_id is not None:
                    cursor = conn.execute(
                        """
                        INSERT INTO incidents (
                            id, created_at, updated_at, service, symptom_category,
                            title, description, status, investigation_id,
                            root_cause, recommended_action_id, recovery_outcome
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            inv_id,
                            now,
                            now,
                            report.get("service", "ShopEase"),
                            symptom_category,
                            report["incident_description"],
                            report["incident_description"],
                            status,
                            inv_id,
                            report["likely_root_cause"],
                            action_id,
                            outcome,
                        ),
                    )
                else:
                    cursor = conn.execute(
                        """
                        INSERT INTO incidents (
                            created_at, updated_at, service, symptom_category,
                            title, description, status, investigation_id,
                            root_cause, recommended_action_id, recovery_outcome
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            now,
                            now,
                            report.get("service", "ShopEase"),
                            symptom_category,
                            report["incident_description"],
                            report["incident_description"],
                            status,
                            inv_id,
                            report["likely_root_cause"],
                            action_id,
                            outcome,
                        ),
                    )
                incident_id = int(cursor.lastrowid)

            conn.commit()

        health_check = (report.get("evidence_collected") or {}).get("health_check")
        if health_check and not report.get("is_uncertain"):
            self.add_timeline_event(
                incident_id=incident_id,
                stage="detected",
                actor="monitoring_engine",
                summary=(
                    f"Monitoring detected status={health_check.get('status')}, "
                    f"db={health_check.get('database_status')}, "
                    f"latency={health_check.get('response_time_ms')} ms."
                ),
                metadata={
                    "http_status": health_check.get("http_status"),
                    "error_rate_percent": health_check.get("error_rate_percent"),
                },
                timestamp=health_check.get("timestamp") or now,
            )

        self.add_timeline_event(
            incident_id=incident_id,
            stage="investigated",
            actor="ai_recovery_engine",
            summary=(
                f"Root cause: {report['likely_root_cause']} | "
                f"Recommended action: {action_id}"
            ),
            metadata={
                "analysis_source": report.get("analysis_source"),
                "is_uncertain": report.get("is_uncertain"),
                "recommended_action_id": action_id,
            },
            timestamp=now,
        )
        return incident_id

    def record_recovery_step(self, execution_record: dict) -> None:
        """Update Incident Memory and timeline when a recovery action is processed."""
        incident_id = execution_record.get("incident_id")
        if incident_id is None:
            return

        self.init_db()
        status = execution_record["status"]
        action_id = execution_record["action_id"]
        exec_id = execution_record.get("id")
        ts = execution_record["timestamp"]

        if status == "executed":
            inc_status = "manual_review" if action_id == "manual_investigation" else "recovering"
            stage = "action_executed"
        elif status == "pending_approval":
            inc_status = "awaiting_approval"
            stage = "action_pending_approval"
        elif status == "rejected_by_human":
            inc_status = "escalated"
            stage = "action_rejected"
        elif status.startswith("blocked_") or status == "failed":
            inc_status = "recovery_blocked" if status.startswith("blocked_") else "recovery_failed"
            stage = "action_blocked" if status.startswith("blocked_") else "action_failed"
        else:
            inc_status = "recovering"
            stage = "action_recorded"

        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT id FROM incidents WHERE id = ? OR investigation_id = ?",
                (incident_id, incident_id),
            ).fetchone()
            if not row:
                return
            conn.execute(
                """
                UPDATE incidents
                SET updated_at = ?, status = ?, latest_execution_id = ?
                WHERE id = ? OR investigation_id = ?
                """,
                (ts, inc_status, exec_id, incident_id, incident_id),
            )
            conn.commit()

        self.add_timeline_event(
            incident_id=int(incident_id),
            stage=stage,
            actor="recovery_executor",
            summary=f"[{status}] Action '{action_id}': {execution_record['message']}",
            metadata={
                "execution_id": exec_id,
                "action_id": action_id,
                "status": status,
                "approved_by": execution_record.get("approved_by"),
            },
            timestamp=ts,
        )

    def save_verification_result(self, result: dict) -> int:
        """Persist a verification check and update the linked incident's outcome."""
        self.init_db()
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                INSERT INTO verification_results (
                    timestamp, incident_id, execution_id, service,
                    health_ok, app_working, http_status, response_time_ms,
                    outcome, retry_performed, retry_action_id, escalated,
                    message, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result["timestamp"],
                    result.get("incident_id"),
                    result.get("execution_id"),
                    result.get("service", "ShopEase"),
                    1 if result["health_ok"] else 0,
                    1 if result["app_working"] else 0,
                    result.get("http_status"),
                    result["response_time_ms"],
                    result["outcome"],
                    1 if result.get("retry_performed") else 0,
                    result.get("retry_action_id"),
                    1 if result.get("escalated") else 0,
                    result["message"],
                    json.dumps(result.get("details", {})),
                ),
            )
            verification_id = int(cursor.lastrowid)

            incident_id = result.get("incident_id")
            if incident_id is not None:
                if result["outcome"] == "verified_recovered":
                    new_status = "resolved"
                    new_outcome = "recovered"
                elif result.get("escalated"):
                    new_status = "escalated"
                    new_outcome = "recovery_failed"
                else:
                    new_status = "recovering"
                    new_outcome = "pending"

                conn.execute(
                    """
                    UPDATE incidents
                    SET updated_at = ?, status = ?, recovery_outcome = ?, resolution_summary = ?
                    WHERE id = ? OR investigation_id = ?
                    """,
                    (
                        result["timestamp"],
                        new_status,
                        new_outcome,
                        result["message"],
                        incident_id,
                        incident_id,
                    ),
                )
            conn.commit()
            return verification_id

    def get_verification_results(self, limit: int = 20) -> list[dict]:
        """Return recent verification checks ordered newest-first."""
        if not self.db_path.exists():
            return []
        self.init_db()
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM verification_results ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["health_ok"] = bool(item["health_ok"])
            item["app_working"] = bool(item["app_working"])
            item["retry_performed"] = bool(item["retry_performed"])
            item["escalated"] = bool(item["escalated"])
            item["details"] = json.loads(item.pop("details_json"))
            item["before_recovery"] = item["details"].get("before_recovery")
            item["after_recovery"] = item["details"].get("after_recovery") or {
                "status": "healthy" if item["app_working"] else "unhealthy",
                "http_status": item["http_status"],
                "response_time_ms": item["response_time_ms"],
                "health_ok": item["health_ok"],
                "app_working": item["app_working"],
            }
            items.append(item)
        return items

    def _compute_recovery_time_seconds(
        self, conn: sqlite3.Connection, incident: dict
    ) -> float | None:
        if incident.get("status") != "resolved":
            return None

        start_ts = incident.get("created_at")
        end_ts = incident.get("updated_at")
        if self._table_exists(conn, "incident_timeline"):
            rows = conn.execute(
                """
                SELECT stage, timestamp FROM incident_timeline
                WHERE incident_id = ?
                ORDER BY id ASC
                """,
                (incident["id"],),
            ).fetchall()
            for r in rows:
                if r["stage"] == "detected":
                    start_ts = r["timestamp"]
                    break
            for r in reversed(rows):
                if r["stage"] in ("resolved", "verified"):
                    end_ts = r["timestamp"]
                    break

        try:
            start_dt = datetime.fromisoformat(str(start_ts))
            end_dt = datetime.fromisoformat(str(end_ts))
            return max(0.0, round((end_dt - start_dt).total_seconds(), 2))
        except ValueError:
            return None

    def get_before_recovery_snapshot(
        self, incident_id: int | None = None, execution_id: int | None = None
    ) -> dict | None:
        """Retrieve real pre-recovery status from investigation or monitoring history."""
        if not self.db_path.exists():
            return None
        self.init_db()

        with closing(self._connect()) as conn:
            if incident_id is not None and self._table_exists(conn, "incident_investigations"):
                row = conn.execute(
                    "SELECT report_json FROM incident_investigations WHERE id = ?",
                    (incident_id,),
                ).fetchone()
                if row:
                    report = json.loads(row["report_json"])
                    hc = (report.get("evidence_collected") or {}).get("health_check")
                    if hc:
                        return {
                            "status": hc.get("status"),
                            "http_status": hc.get("http_status"),
                            "response_time_ms": hc.get("response_time_ms"),
                            "database_status": hc.get("database_status"),
                            "error_rate_percent": hc.get("error_rate_percent"),
                            "timestamp": hc.get("timestamp"),
                        }

            cutoff_ts = None
            if execution_id is not None and self._table_exists(conn, "recovery_actions"):
                exec_row = conn.execute(
                    "SELECT timestamp FROM recovery_actions WHERE id = ?",
                    (execution_id,),
                ).fetchone()
                if exec_row:
                    cutoff_ts = exec_row["timestamp"]

            if self._table_exists(conn, "monitoring_checks"):
                if cutoff_ts:
                    mc = conn.execute(
                        """
                        SELECT * FROM monitoring_checks
                        WHERE timestamp <= ?
                        ORDER BY id DESC LIMIT 1
                        """,
                        (cutoff_ts,),
                    ).fetchone()
                else:
                    mc = conn.execute(
                        """
                        SELECT * FROM monitoring_checks
                        WHERE status != 'healthy'
                        ORDER BY id DESC LIMIT 1
                        """
                    ).fetchone()
                    if not mc:
                        mc = conn.execute(
                            "SELECT * FROM monitoring_checks ORDER BY id DESC LIMIT 1"
                        ).fetchone()
                if mc:
                    return {
                        "status": mc["status"],
                        "http_status": mc["http_status"],
                        "response_time_ms": mc["response_time_ms"],
                        "database_status": mc["database_status"],
                        "error_rate_percent": mc["error_rate_percent"],
                        "timestamp": mc["timestamp"],
                    }
        return None

    def list_incidents(
        self,
        limit: int = 20,
        status: str | None = None,
        symptom_category: str | None = None,
    ) -> list[dict]:
        """Return stored incidents ordered newest-first with actions & recovery time."""
        if not self.db_path.exists():
            return []
        self.init_db()

        clauses = []
        params: list[object] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if symptom_category:
            clauses.append("symptom_category = ?")
            params.append(symptom_category)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)

        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT * FROM incidents {where_sql} ORDER BY id DESC LIMIT ?",
                tuple(params),
            ).fetchall()

            has_actions_table = self._table_exists(conn, "recovery_actions")
            incidents = []
            for row in rows:
                inc = dict(row)
                actions_performed = []
                if has_actions_table:
                    inv_id = inc.get("investigation_id")
                    act_rows = conn.execute(
                        """
                        SELECT id, action_id, status, timestamp
                        FROM recovery_actions
                        WHERE incident_id = ? OR incident_id = ?
                        ORDER BY id ASC
                        """,
                        (inc["id"], inv_id if inv_id is not None else -1),
                    ).fetchall()
                    actions_performed = [dict(a) for a in act_rows]

                inc["actions_performed"] = actions_performed
                inc["recovery_time_seconds"] = self._compute_recovery_time_seconds(
                    conn, inc
                )
                incidents.append(inc)
        return incidents

    def get_incident(self, incident_id: int) -> dict | None:
        """Fetch a single incident by ID or investigation ID."""
        if not self.db_path.exists():
            return None
        self.init_db()
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM incidents WHERE id = ? OR investigation_id = ? LIMIT 1",
                (incident_id, incident_id),
            ).fetchone()
        return dict(row) if row else None

    def find_similar_incidents(
        self,
        symptom_category: str | None = None,
        query_text: str = "",
        action_id: str | None = None,
        exclude_incident_id: int | None = None,
        limit: int = 5,
    ) -> list[dict]:
        """Retrieve similar previous incidents along with their recovery outcomes."""
        if not self.db_path.exists():
            return []
        self.init_db()

        candidates = self.list_incidents(limit=100)
        query_lower = query_text.lower()
        query_keywords = {kw for kw in SEARCH_KEYWORDS if kw in query_lower}

        scored: list[tuple[int, dict]] = []
        for inc in candidates:
            if exclude_incident_id is not None and inc["id"] == exclude_incident_id:
                continue

            score = 0
            reasons: list[str] = []

            if symptom_category and inc["symptom_category"] == symptom_category:
                score += 3
                reasons.append(f"same symptom_category ({symptom_category})")

            if action_id and inc.get("recommended_action_id") == action_id:
                score += 2
                reasons.append(f"same action ({action_id})")

            past_text = " ".join(
                [
                    str(inc.get("title") or ""),
                    str(inc.get("description") or ""),
                    str(inc.get("root_cause") or ""),
                ]
            ).lower()
            matched_kw = sorted(kw for kw in query_keywords if kw in past_text)
            if matched_kw:
                score += len(matched_kw)
                reasons.append(f"matching keywords: {', '.join(matched_kw)}")

            if score > 0:
                scored.append(
                    (
                        score,
                        {
                            "incident_id": inc["id"],
                            "timestamp": inc["created_at"],
                            "symptom_category": inc["symptom_category"],
                            "incident_description": inc["description"],
                            "likely_root_cause": inc["root_cause"],
                            "recommended_action_id": inc["recommended_action_id"],
                            "status": inc["status"],
                            "recovery_outcome": inc["recovery_outcome"],
                            "resolution_summary": inc["resolution_summary"],
                            "similarity_score": score,
                            "similarity_reason": "; ".join(reasons),
                        },
                    )
                )

        scored.sort(key=lambda item: (item[0], item[1]["incident_id"]), reverse=True)
        return [item[1] for item in scored[:limit]]

    def get_incident_timeline(self, incident_id: int) -> dict | None:
        """Assemble the complete chronological timeline and linked records for an incident."""
        incident = self.get_incident(incident_id)
        if not incident:
            return None

        target_id = incident["id"]
        inv_id = incident.get("investigation_id")

        with closing(self._connect()) as conn:
            investigation = None
            if inv_id is not None and self._table_exists(conn, "incident_investigations"):
                inv_row = conn.execute(
                    "SELECT id, report_json FROM incident_investigations WHERE id = ?",
                    (inv_id,),
                ).fetchone()
                if inv_row:
                    investigation = json.loads(inv_row["report_json"])
                    investigation["incident_id"] = inv_row["id"]

            actions: list[dict] = []
            if self._table_exists(conn, "recovery_actions"):
                action_rows = conn.execute(
                    """
                    SELECT * FROM recovery_actions
                    WHERE incident_id = ? OR incident_id = ?
                    ORDER BY id ASC
                    """,
                    (target_id, inv_id if inv_id is not None else -1),
                ).fetchall()
                for row in action_rows:
                    item = dict(row)
                    item["requires_approval"] = bool(item["requires_approval"])
                    item["details"] = json.loads(item.pop("details_json"))
                    actions.append(item)

            verifications = [
                v
                for v in self.get_verification_results(limit=50)
                if v.get("incident_id") in (target_id, inv_id)
            ]
            verifications.reverse()

            timeline_rows = conn.execute(
                """
                SELECT * FROM incident_timeline
                WHERE incident_id = ? OR incident_id = ?
                ORDER BY id ASC
                """,
                (target_id, inv_id if inv_id is not None else -1),
            ).fetchall()

        timeline = []
        for row in timeline_rows:
            entry = dict(row)
            entry["metadata"] = json.loads(entry.pop("metadata_json"))
            timeline.append(entry)

        return {
            "incident": incident,
            "investigation": investigation,
            "recovery_actions": actions,
            "verification_results": verifications,
            "timeline": timeline,
        }


incident_db = IncidentDatabase()
