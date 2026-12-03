"""SQLite + TTL in-memory Session Store and Ephemeral Audio Cache."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any


class SessionStore:
    """Pattern-agnostic conversation history and request/idempotency store backed by SQLite."""

    def __init__(self, db_path: Path, max_history_turns: int = 10, ttl_seconds: int = 3600):
        self.db_path = db_path
        self.max_history_turns = max_history_turns
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    selected_pattern TEXT,
                    pending_confirmation_json TEXT,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    pattern TEXT,
                    route TEXT,
                    metadata_json TEXT,
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
                CREATE TABLE IF NOT EXISTS requests (
                    request_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    idempotency_key TEXT,
                    pattern TEXT,
                    status TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_idempotency_key
                    ON requests(idempotency_key) WHERE idempotency_key IS NOT NULL;
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def get_history(self, session_id: str) -> list[dict[str, str]]:
        cutoff = time.time() - self.ttl_seconds if self.ttl_seconds > 0 else 0.0
        limit_msgs = max(0, self.max_history_turns * 2)
        if limit_msgs == 0:
            return []
        with self._lock:
            sess = self._conn.execute(
                "SELECT updated_at FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            if sess is None or (cutoff and sess["updated_at"] < cutoff):
                return []
            rows = self._conn.execute(
                """
                SELECT role, content FROM messages
                WHERE session_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (session_id, limit_msgs),
            ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def append_turn(
        self,
        *,
        session_id: str,
        request_id: str,
        user_text: str,
        assistant_text: str,
        pattern: str,
        route: str | None = None,
        metadata: dict[str, Any] | None = None,
        pending_confirmation: dict[str, Any] | None = None,
    ) -> None:
        now = time.time()
        meta_json = json.dumps(metadata or {}, ensure_ascii=False)
        pending_json = json.dumps(pending_confirmation, ensure_ascii=False) if pending_confirmation else None
        keep_rows = max(2, self.max_history_turns * 2)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO sessions(session_id, selected_pattern, pending_confirmation_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    selected_pattern = excluded.selected_pattern,
                    pending_confirmation_json = excluded.pending_confirmation_json,
                    updated_at = excluded.updated_at
                """,
                (session_id, pattern, pending_json, now),
            )
            self._conn.execute(
                """
                INSERT INTO messages(session_id, request_id, role, content, pattern, route, metadata_json, created_at)
                VALUES (?, ?, 'user', ?, ?, ?, ?, ?)
                """,
                (session_id, request_id, user_text, pattern, route, meta_json, now),
            )
            self._conn.execute(
                """
                INSERT INTO messages(session_id, request_id, role, content, pattern, route, metadata_json, created_at)
                VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?)
                """,
                (session_id, request_id, assistant_text, pattern, route, meta_json, now),
            )
            self._conn.execute(
                """
                DELETE FROM messages
                WHERE session_id = ? AND id NOT IN (
                    SELECT id FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?
                )
                """,
                (session_id, session_id, keep_rows),
            )
            self._conn.commit()

    def get_session_summary(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            sess = self._conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            msgs = self._conn.execute(
                "SELECT request_id, role, content, pattern, route, created_at FROM messages WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        return {
            "session_id": session_id,
            "exists": sess is not None,
            "selected_pattern": sess["selected_pattern"] if sess else None,
            "pending_confirmation": json.loads(sess["pending_confirmation_json"]) if (sess and sess["pending_confirmation_json"]) else None,
            "messages": [dict(m) for m in msgs],
        }

    def get_idempotent_response(self, idempotency_key: str) -> dict[str, Any] | None:
        if not idempotency_key:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT response_json FROM requests WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
        if not row:
            return None
        return json.loads(row["response_json"])

    def save_request(
        self,
        *,
        request_id: str,
        session_id: str,
        idempotency_key: str | None,
        pattern: str,
        status: str,
        response_data: dict[str, Any],
    ) -> None:
        now = time.time()
        payload_json = json.dumps(response_data, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO requests(request_id, session_id, idempotency_key, pattern, status, response_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (request_id, session_id, idempotency_key or None, pattern, status, payload_json, now),
            )
            self._conn.commit()


class AudioCache:
    """TTL-bounded in-memory cache so Orchestrator proxies remote or local TTS WAV bytes."""

    def __init__(self, ttl_seconds: int = 300, max_items: int = 100):
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._lock = threading.Lock()
        self._items: dict[str, tuple[float, bytes]] = {}

    def put(self, audio_id: str, wav_bytes: bytes) -> None:
        now = time.monotonic()
        with self._lock:
            self._evict_locked(now)
            if len(self._items) >= self.max_items:
                oldest_key = min(self._items, key=lambda k: self._items[k][0])
                self._items.pop(oldest_key, None)
            self._items[audio_id] = (now + self.ttl_seconds, wav_bytes)

    def get(self, audio_id: str) -> bytes | None:
        now = time.monotonic()
        with self._lock:
            self._evict_locked(now)
            entry = self._items.get(audio_id)
            return entry[1] if entry else None

    def _evict_locked(self, now: float) -> None:
        expired = [k for k, (exp, _) in self._items.items() if exp <= now]
        for k in expired:
            self._items.pop(k, None)


class TraceStore:
    """In-memory ring buffer of recent pipeline executions for the /admin diagnostics view."""

    def __init__(self, max_items: int = 50):
        self._lock = threading.Lock()
        self._items: deque[tuple[str, dict[str, Any]]] = deque(maxlen=max_items)

    def record(self, trace: dict[str, Any], *, scope: str) -> None:
        entry = {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            **trace,
        }
        with self._lock:
            self._items.appendleft((scope, entry))

    def list_recent(self, *, scope: str, limit: int = 25) -> list[dict[str, Any]]:
        with self._lock:
            return [entry for owner, entry in self._items if owner == scope][:limit]

