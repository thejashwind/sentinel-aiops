"""SQLite storage layer for the SENTINEL Monitoring Engine.

Persists periodic monitoring checks, collected ShopEase error logs, and
abnormal events sent to the Anomaly Detection Engine.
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


class MonitoringStorage:
    """Manages SQLite persistence for monitoring checks, logs, and events."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _fetch_rows(self, query: str, params: tuple = ()) -> list[dict]:
        with closing(self._connect()) as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def init_db(self) -> None:
        """Create monitoring tables if they do not already exist."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS monitoring_checks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    service TEXT NOT NULL,
                    target_url TEXT NOT NULL,
                    status TEXT NOT NULL,
                    is_available INTEGER NOT NULL,
                    http_status INTEGER,
                    response_time_ms REAL NOT NULL,
                    database_status TEXT NOT NULL,
                    error_rate_percent REAL NOT NULL,
                    cpu_percent REAL NOT NULL,
                    memory_percent REAL NOT NULL,
                    memory_used_mb REAL NOT NULL,
                    error_message TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS collected_error_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    service TEXT NOT NULL,
                    log_timestamp TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL,
                    collected_at TEXT NOT NULL,
                    UNIQUE(service, log_timestamp, level, message)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS abnormal_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    service TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    message TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    sent_to_anomaly_engine INTEGER NOT NULL
                )
                """
            )
            conn.commit()

    def save_check(self, check: dict) -> int:
        """Store a periodic monitoring snapshot in SQLite."""
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                INSERT INTO monitoring_checks (
                    timestamp, service, target_url, status, is_available,
                    http_status, response_time_ms, database_status,
                    error_rate_percent, cpu_percent, memory_percent,
                    memory_used_mb, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    check["timestamp"],
                    check["service"],
                    check["target_url"],
                    check["status"],
                    1 if check["is_available"] else 0,
                    check["http_status"],
                    check["response_time_ms"],
                    check["database_status"],
                    check["error_rate_percent"],
                    check["cpu_percent"],
                    check["memory_percent"],
                    check["memory_used_mb"],
                    check["error_message"],
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def save_error_logs(
        self, service: str, logs: list[dict], collected_at: str
    ) -> int:
        """Store newly collected error logs without inserting duplicates."""
        if not logs:
            return 0

        inserted = 0
        with closing(self._connect()) as conn:
            for entry in logs:
                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO collected_error_logs (
                        service, log_timestamp, level, message, collected_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        service,
                        entry.get("timestamp", ""),
                        entry.get("level", "ERROR"),
                        entry.get("message", ""),
                        collected_at,
                    ),
                )
                inserted += cursor.rowcount
            conn.commit()
        return inserted

    def save_abnormal_event(self, event: dict, sent: bool) -> int:
        """Store an abnormal event and whether it was sent to Anomaly Detection."""
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                INSERT INTO abnormal_events (
                    timestamp, service, event_type, severity,
                    message, details_json, sent_to_anomaly_engine
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event["timestamp"],
                    event["service"],
                    event["event_type"],
                    event["severity"],
                    event["message"],
                    json.dumps(event.get("details", {})),
                    1 if sent else 0,
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def get_latest_check(self) -> dict | None:
        """Return the most recent monitoring check, or None if none recorded yet."""
        rows = self.get_checks(limit=1)
        return rows[0] if rows else None

    def get_checks(self, limit: int = 20) -> list[dict]:
        """Return recent monitoring checks ordered newest-first."""
        rows = self._fetch_rows(
            "SELECT * FROM monitoring_checks ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        for row in rows:
            row["is_available"] = bool(row["is_available"])
        return rows

    def get_error_logs(
        self, limit: int = 50, level: str | None = None
    ) -> list[dict]:
        """Return collected application logs ordered newest-first."""
        if level:
            return self._fetch_rows(
                """
                SELECT * FROM collected_error_logs
                WHERE level = ?
                ORDER BY id DESC LIMIT ?
                """,
                (level.upper(), limit),
            )
        return self._fetch_rows(
            "SELECT * FROM collected_error_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        )

    def get_abnormal_events(self, limit: int = 20) -> list[dict]:
        """Return recent abnormal events ordered newest-first."""
        rows = self._fetch_rows(
            "SELECT * FROM abnormal_events ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        for row in rows:
            row["details"] = json.loads(row.pop("details_json"))
            row["sent_to_anomaly_engine"] = bool(row["sent_to_anomaly_engine"])
        return rows
