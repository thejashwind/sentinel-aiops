"""SQLite storage for incident investigation records.

Stores generated incident reports in sentinel.db so future investigations can
reference previous incident records during root cause analysis.
"""

from contextlib import closing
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


class IncidentInvestigationStorage:
    """Persists and retrieves past incident investigations in SQLite."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def init_db(self) -> None:
        """Create the incident_investigations table if it does not exist."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS incident_investigations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    service TEXT NOT NULL,
                    incident_description TEXT NOT NULL,
                    likely_root_cause TEXT NOT NULL,
                    is_uncertain INTEGER NOT NULL,
                    impact_on_application TEXT NOT NULL,
                    recommended_action_id TEXT NOT NULL,
                    reason_for_selecting_action TEXT NOT NULL,
                    analysis_source TEXT NOT NULL,
                    report_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_investigation(self, report: dict) -> int:
        """Save a completed investigation report and return its generated ID."""
        self.init_db()
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                INSERT INTO incident_investigations (
                    timestamp, service, incident_description, likely_root_cause,
                    is_uncertain, impact_on_application, recommended_action_id,
                    reason_for_selecting_action, analysis_source, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report["timestamp"],
                    report["service"],
                    report["incident_description"],
                    report["likely_root_cause"],
                    1 if report["is_uncertain"] else 0,
                    report["impact_on_application"],
                    report["recommended_recovery_action"]["action_id"],
                    report["reason_for_selecting_action"],
                    report["analysis_source"],
                    json.dumps(report),
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def get_previous_incidents(self, limit: int = 5) -> list[dict]:
        """Return compact summaries of previous investigations for AI context."""
        if not self.db_path.exists():
            return []
        self.init_db()
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT id, timestamp, service, incident_description,
                       likely_root_cause, is_uncertain, recommended_action_id
                FROM incident_investigations
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["is_uncertain"] = bool(item["is_uncertain"])
            results.append(item)
        return results

    def get_investigations(self, limit: int = 20) -> list[dict]:
        """Return full past investigation reports ordered newest-first."""
        if not self.db_path.exists():
            return []
        self.init_db()
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT id, report_json
                FROM incident_investigations
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        reports = []
        for row in rows:
            report = json.loads(row["report_json"])
            report["incident_id"] = row["id"]
            reports.append(report)
        return reports

    def get_investigation_by_id(self, incident_id: int) -> dict | None:
        """Return a single investigation report by ID, or None if not found."""
        if not self.db_path.exists():
            return None
        self.init_db()
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT id, report_json FROM incident_investigations WHERE id = ?",
                (incident_id,),
            ).fetchone()
        if not row:
            return None
        report = json.loads(row["report_json"])
        report["incident_id"] = row["id"]
        return report
