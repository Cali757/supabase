import json
import sqlite3
from typing import Any, Dict, List, Optional

from agent.utils import now_iso


class MemoryStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    instruction TEXT NOT NULL,
                    plan_json TEXT,
                    status TEXT NOT NULL,
                    summary TEXT,
                    error TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER,
                    created_at TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    details_json TEXT,
                    status TEXT NOT NULL,
                    error TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL,
                    meta_json TEXT
                )
                """
            )

    def create_task(self, instruction: str, status: str = "started") -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO tasks (created_at, instruction, status)
                VALUES (?, ?, ?)
                """,
                (now_iso(), instruction, status),
            )
            return int(cursor.lastrowid)

    def update_task(
        self,
        task_id: int,
        status: Optional[str] = None,
        plan: Optional[Dict[str, Any]] = None,
        summary: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        fields = []
        values: List[Any] = []
        if status is not None:
            fields.append("status = ?")
            values.append(status)
        if plan is not None:
            fields.append("plan_json = ?")
            values.append(json.dumps(plan))
        if summary is not None:
            fields.append("summary = ?")
            values.append(summary)
        if error is not None:
            fields.append("error = ?")
            values.append(error)

        if not fields:
            return

        values.append(task_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE tasks SET {', '.join(fields)} WHERE id = ?",
                values,
            )

    def log_action(
        self,
        task_id: Optional[int],
        action_type: str,
        details: Optional[Dict[str, Any]] = None,
        status: str = "planned",
        error: Optional[str] = None,
    ) -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO actions (task_id, created_at, action_type, details_json, status, error)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    now_iso(),
                    action_type,
                    json.dumps(details or {}),
                    status,
                    error,
                ),
            )
            return int(cursor.lastrowid)

    def log_event(self, level: str, message: str, meta: Optional[Dict[str, Any]] = None) -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO events (created_at, level, message, meta_json)
                VALUES (?, ?, ?, ?)
                """,
                (now_iso(), level, message, json.dumps(meta or {})),
            )
            return int(cursor.lastrowid)

    def list_actions(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM actions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_tasks(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_events(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]
