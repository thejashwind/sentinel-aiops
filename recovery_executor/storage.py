"""SQLite storage for SENTINEL recovery action audit logs and approvals."""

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


class RecoveryStorage:
    """Persists every recovery attempt, block, approval, and outcome in SQLite."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _decode_row(self, row: sqlite3.Row) -> dict:
        item = dict(row)
        item["requires_approval"] = bool(item["requires_approval"])
        item["details"] = json.loads(item.pop("details_json"))
        return item

    def init_db(self) -> None:
        """Create the recovery_actions table if it does not already exist."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS recovery_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    incident_id INTEGER,
                    action_id TEXT NOT NULL,
                    target TEXT NOT NULL,
                    status TEXT NOT NULL,
                    requires_approval INTEGER NOT NULL,
                    approved_by TEXT,
                    approved_at TEXT,
                    triggered_by TEXT NOT NULL,
                    message TEXT NOT NULL,
                    details_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def record_action(self, record: dict) -> int:
        """Insert a recovery action record and return its execution ID."""
        self.init_db()
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                INSERT INTO recovery_actions (
                    timestamp, incident_id, action_id, target, status,
                    requires_approval, approved_by, approved_at,
                    triggered_by, message, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["timestamp"],
                    record.get("incident_id"),
                    record["action_id"],
                    record["target"],
                    record["status"],
                    1 if record.get("requires_approval") else 0,
                    record.get("approved_by"),
                    record.get("approved_at"),
                    record.get("triggered_by", "automatic"),
                    record["message"],
                    json.dumps(record.get("details", {})),
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def update_action(
        self,
        execution_id: int,
        status: str,
        approved_by: str | None,
        approved_at: str | None,
        message: str,
        details: dict,
    ) -> dict | None:
        """Update an existing recovery record (for example after human approval)."""
        self.init_db()
        with closing(self._connect()) as conn:
            conn.execute(
                """
                UPDATE recovery_actions
                SET status = ?, approved_by = ?, approved_at = ?,
                    message = ?, details_json = ?
                WHERE id = ?
                """,
                (
                    status,
                    approved_by,
                    approved_at,
                    message,
                    json.dumps(details),
                    execution_id,
                ),
            )
            conn.commit()
        return self.get_action(execution_id)

    def get_action(self, execution_id: int) -> dict | None:
        """Fetch one recovery record by ID."""
        if not self.db_path.exists():
            return None
        self.init_db()
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM recovery_actions WHERE id = ?",
                (execution_id,),
            ).fetchone()
        return self._decode_row(row) if row else None

    def get_actions(
        self, limit: int = 50, status: str | None = None
    ) -> list[dict]:
        """Fetch recovery records ordered newest-first."""
        if not self.db_path.exists():
            return []
        self.init_db()
        with closing(self._connect()) as conn:
            if status:
                rows = conn.execute(
                    """
                    SELECT * FROM recovery_actions
                    WHERE status = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM recovery_actions ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._decode_row(row) for row in rows]

    def get_latest_execution(self, action_id: str, target: str) -> dict | None:
        """Return the latest actual execution attempt (executed/failed) for cooldown checks."""
        if not self.db_path.exists():
            return None
        self.init_db()
        with closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT * FROM recovery_actions
                WHERE action_id = ? AND target = ?
                  AND status IN ('executed', 'failed')
                ORDER BY id DESC LIMIT 1
                """,
                (action_id, target),
            ).fetchone()
        return self._decode_row(row) if row else None

    def count_recent_executions(
        self, action_id: str, target: str, since_iso: str
    ) -> int:
        """Count actual execution attempts since since_iso for max retry enforcement."""
        if not self.db_path.exists():
            return 0
        self.init_db()
        with closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) FROM recovery_actions
                WHERE action_id = ? AND target = ?
                  AND status IN ('executed', 'failed')
                  AND timestamp >= ?
                """,
                (action_id, target, since_iso),
            ).fetchone()
        return int(row[0]) if row else 0
