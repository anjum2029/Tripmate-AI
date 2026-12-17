"""Database and LangGraph checkpointer management (PostgreSQL with SQLite fallback)."""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional

from langgraph.checkpoint.memory import MemorySaver

from app.config import get_settings

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages trip storage, chat history, and LangGraph checkpointing."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.backend: str = "sqlite"
        self.checkpointer_type: str = "MemorySaver"
        self.pg_pool: Any = None
        self.checkpointer: Any = MemorySaver()
        self._sqlite_path: str = self.settings.SQLITE_DB_PATH

    def initialize(self) -> None:
        """Initialize PostgreSQL if reachable, otherwise fall back to SQLite."""
        if self._try_init_postgres():
            return
        self._init_sqlite()

    def _try_init_postgres(self) -> bool:
        try:
            from psycopg_pool import ConnectionPool
            from langgraph.checkpoint.postgres import PostgresSaver

            pool = ConnectionPool(
                conninfo=self.settings.DATABASE_URL,
                min_size=1,
                max_size=5,
                kwargs={"autocommit": True, "prepare_threshold": 0},
                open=False,
            )
            pool.open(wait=True, timeout=3.0)
            with pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS trips (
                            thread_id TEXT PRIMARY KEY,
                            request_json TEXT NOT NULL,
                            plan_json TEXT NOT NULL,
                            status TEXT NOT NULL DEFAULT 'completed',
                            created_at TEXT NOT NULL,
                            updated_at TEXT NOT NULL
                        );
                        """
                    )
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS chat_messages (
                            id SERIAL PRIMARY KEY,
                            thread_id TEXT NOT NULL,
                            role TEXT NOT NULL,
                            content TEXT NOT NULL,
                            created_at TEXT NOT NULL
                        );
                        """
                    )
            checkpointer = PostgresSaver(pool)
            checkpointer.setup()
            self.pg_pool = pool
            self.checkpointer = checkpointer
            self.backend = "postgresql"
            self.checkpointer_type = "PostgresSaver"
            logger.info("Connected to PostgreSQL and initialized PostgresSaver.")
            return True
        except Exception as exc:
            logger.warning(
                "PostgreSQL unavailable (%s). Falling back to local SQLite + MemorySaver.",
                exc,
            )
            return False

    def _init_sqlite(self) -> None:
        with sqlite3.connect(self._sqlite_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trips (
                    thread_id TEXT PRIMARY KEY,
                    request_json TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'completed',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thread_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()
        self.backend = "sqlite"
        self.checkpointer = MemorySaver()
        self.checkpointer_type = "MemorySaver (SQLite session store)"
        logger.info("Initialized SQLite database at %s.", self._sqlite_path)

    def close(self) -> None:
        if self.pg_pool is not None:
            try:
                self.pg_pool.close()
            except Exception:
                pass
            self.pg_pool = None

    def save_trip(
        self,
        thread_id: str,
        request_data: dict[str, Any],
        plan_data: dict[str, Any],
        status: str = "completed",
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        req_json = json.dumps(request_data)
        plan_json = json.dumps(plan_data)

        if self.backend == "postgresql" and self.pg_pool is not None:
            with self.pg_pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO trips (thread_id, request_json, plan_json, status, created_at, updated_at)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (thread_id) DO UPDATE SET
                            request_json = EXCLUDED.request_json,
                            plan_json = EXCLUDED.plan_json,
                            status = EXCLUDED.status,
                            updated_at = EXCLUDED.updated_at;
                        """,
                        (thread_id, req_json, plan_json, status, now, now),
                    )
            return

        with sqlite3.connect(self._sqlite_path) as conn:
            conn.execute(
                """
                INSERT INTO trips (thread_id, request_json, plan_json, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    request_json = excluded.request_json,
                    plan_json = excluded.plan_json,
                    status = excluded.status,
                    updated_at = excluded.updated_at;
                """,
                (thread_id, req_json, plan_json, status, now, now),
            )
            conn.commit()

    def get_trip(self, thread_id: str) -> Optional[dict[str, Any]]:
        if self.backend == "postgresql" and self.pg_pool is not None:
            with self.pg_pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT thread_id, request_json, plan_json, status, created_at, updated_at "
                        "FROM trips WHERE thread_id = %s;",
                        (thread_id,),
                    )
                    row = cur.fetchone()
        else:
            with sqlite3.connect(self._sqlite_path) as conn:
                cur = conn.execute(
                    "SELECT thread_id, request_json, plan_json, status, created_at, updated_at "
                    "FROM trips WHERE thread_id = ?;",
                    (thread_id,),
                )
                row = cur.fetchone()

        if not row:
            return None
        return {
            "thread_id": row[0],
            "request": json.loads(row[1]),
            "plan": json.loads(row[2]),
            "status": row[3],
            "created_at": row[4],
            "updated_at": row[5],
        }

    def list_trips(self, limit: int = 20) -> list[dict[str, Any]]:
        if self.backend == "postgresql" and self.pg_pool is not None:
            with self.pg_pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT thread_id, request_json, created_at FROM trips "
                        "ORDER BY created_at DESC LIMIT %s;",
                        (limit,),
                    )
                    rows = cur.fetchall()
        else:
            with sqlite3.connect(self._sqlite_path) as conn:
                cur = conn.execute(
                    "SELECT thread_id, request_json, created_at FROM trips "
                    "ORDER BY created_at DESC LIMIT ?;",
                    (limit,),
                )
                rows = cur.fetchall()

        items: list[dict[str, Any]] = []
        for thread_id, req_json, created_at in rows:
            req = json.loads(req_json)
            items.append(
                {
                    "thread_id": thread_id,
                    "origin": req.get("origin", ""),
                    "destination": req.get("destination", ""),
                    "departure_date": req.get("departure_date", ""),
                    "return_date": req.get("return_date", ""),
                    "travelers": req.get("travelers", 1),
                    "budget": req.get("budget", 0),
                    "currency": req.get("currency", "USD"),
                    "created_at": created_at,
                }
            )
        return items

    def append_chat_message(self, thread_id: str, role: str, content: str) -> str:
        now = datetime.now(timezone.utc).isoformat()
        if self.backend == "postgresql" and self.pg_pool is not None:
            with self.pg_pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO chat_messages (thread_id, role, content, created_at) "
                        "VALUES (%s, %s, %s, %s);",
                        (thread_id, role, content, now),
                    )
            return now

        with sqlite3.connect(self._sqlite_path) as conn:
            conn.execute(
                "INSERT INTO chat_messages (thread_id, role, content, created_at) "
                "VALUES (?, ?, ?, ?);",
                (thread_id, role, content, now),
            )
            conn.commit()
        return now

    def get_chat_history(self, thread_id: str, limit: int = 50) -> list[dict[str, str]]:
        if self.backend == "postgresql" and self.pg_pool is not None:
            with self.pg_pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT role, content, created_at FROM chat_messages "
                        "WHERE thread_id = %s ORDER BY id ASC LIMIT %s;",
                        (thread_id, limit),
                    )
                    rows = cur.fetchall()
        else:
            with sqlite3.connect(self._sqlite_path) as conn:
                cur = conn.execute(
                    "SELECT role, content, created_at FROM chat_messages "
                    "WHERE thread_id = ? ORDER BY id ASC LIMIT ?;",
                    (thread_id, limit),
                )
                rows = cur.fetchall()

        return [{"role": r[0], "content": r[1], "timestamp": r[2]} for r in rows]


db_manager = DatabaseManager()
