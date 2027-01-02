"""AutoCA v8 Durable SQLite-Backed Background Job Queue (idempotent dedup, retries, backoff, restart recovery)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import secrets
import sqlite3
import threading
import time
from typing import Any, Callable

JOBS_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    dedup_key TEXT,
    payload_json TEXT NOT NULL,
    result_json TEXT,
    status TEXT NOT NULL CHECK (status IN ('PENDING','RUNNING','SUCCEEDED','FAILED','DEAD_LETTER')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    next_run_ms INTEGER NOT NULL,
    last_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_tenant_dedup ON jobs(tenant_id, dedup_key) WHERE dedup_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_jobs_tenant_created ON jobs(tenant_id, created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_ready ON jobs(status, next_run_ms);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now_ms() -> int:
    return int(time.time() * 1000)


class DurableJobQueue:
    """Thread-safe SQLite durable job runner with restart recovery & exponential retry backoff."""

    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock
        self._handlers: dict[str, Callable[[str, dict[str, Any]], dict[str, Any]]] = {}
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._worker: threading.Thread | None = None
        with self._lock:
            self._conn.executescript(JOBS_SCHEMA)
            self._recover_stale_locked()

    def _recover_stale_locked(self) -> None:
        # Restart safety: requeue any jobs left RUNNING during an abrupt crash/restart.
        self._conn.execute(
            "UPDATE jobs SET status = 'PENDING', next_run_ms = ?, updated_at = ? WHERE status = 'RUNNING'",
            (_now_ms(), _now_iso()),
        )

    def register(self, kind: str, handler: Callable[[str, dict[str, Any]], dict[str, Any]]) -> None:
        self._handlers[kind] = handler

    def enqueue(self, tenant_id: str, kind: str, payload: dict[str, Any], *, dedup_key: str | None = None, max_attempts: int = 3) -> dict[str, Any]:
        now = _now_iso()
        now_ms = _now_ms()
        with self._lock:
            if dedup_key:
                ex = self._conn.execute("SELECT id, status, result_json, attempts, created_at FROM jobs WHERE tenant_id = ? AND dedup_key = ?", (tenant_id, dedup_key)).fetchone()
                if ex is not None:
                    return {
                        "id": str(ex["id"]),
                        "kind": kind,
                        "status": str(ex["status"]),
                        "attempts": int(ex["attempts"]),
                        "deduplicated": True,
                        "created_at": str(ex["created_at"]),
                    }
            jid = f"job_{secrets.token_hex(6)}"
            try:
                self._conn.execute(
                    "INSERT INTO jobs (id, tenant_id, kind, dedup_key, payload_json, status, attempts, max_attempts, next_run_ms, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (jid, tenant_id, kind, dedup_key, json.dumps(payload, separators=(",", ":")), "PENDING", 0, max(1, min(10, int(max_attempts))), now_ms, now, now),
                )
            except sqlite3.IntegrityError:
                if dedup_key:
                    ex = self._conn.execute(
                        "SELECT id, status, result_json, attempts, created_at FROM jobs WHERE tenant_id = ? AND dedup_key = ?",
                        (tenant_id, dedup_key),
                    ).fetchone()
                    if ex is not None:
                        return {
                            "id": str(ex["id"]),
                            "kind": kind,
                            "status": str(ex["status"]),
                            "attempts": int(ex["attempts"]),
                            "deduplicated": True,
                            "created_at": str(ex["created_at"]),
                        }
                raise
        self._wake.set()
        return {"id": jid, "kind": kind, "status": "PENDING", "attempts": 0, "deduplicated": False, "created_at": now}

    def get(self, tenant_id: str, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM jobs WHERE tenant_id = ? AND id = ?", (tenant_id, job_id)).fetchone()
        if r is None:
            return None
        return {
            "id": str(r["id"]),
            "kind": str(r["kind"]),
            "status": str(r["status"]),
            "attempts": int(r["attempts"]),
            "max_attempts": int(r["max_attempts"]),
            "result": json.loads(r["result_json"]) if r["result_json"] else None,
            "last_error": r["last_error"],
            "created_at": str(r["created_at"]),
            "updated_at": str(r["updated_at"]),
        }

    def list_jobs(self, tenant_id: str, limit: int = 25) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, kind, status, attempts, max_attempts, last_error, result_json, created_at, updated_at FROM jobs WHERE tenant_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                (tenant_id, max(1, min(100, limit))),
            ).fetchall()
        return [
            {
                "id": str(r["id"]), "kind": str(r["kind"]), "status": str(r["status"]),
                "attempts": int(r["attempts"]), "max_attempts": int(r["max_attempts"]),
                "last_error": r["last_error"],
                "result": json.loads(r["result_json"]) if r["result_json"] else None,
                "created_at": str(r["created_at"]), "updated_at": str(r["updated_at"]),
            }
            for r in rows
        ]

    def process_one(self) -> bool:
        now_ms = _now_ms()
        with self._lock:
            r = self._conn.execute(
                "SELECT * FROM jobs WHERE status = 'PENDING' AND next_run_ms <= ? ORDER BY next_run_ms ASC LIMIT 1",
                (now_ms,),
            ).fetchone()
            if r is None:
                return False
            jid = str(r["id"])
            tid = str(r["tenant_id"])
            kind = str(r["kind"])
            payload = json.loads(str(r["payload_json"]))
            attempts = int(r["attempts"]) + 1
            max_att = int(r["max_attempts"])
            self._conn.execute(
                "UPDATE jobs SET status = 'RUNNING', attempts = ?, updated_at = ? WHERE id = ?",
                (attempts, _now_iso(), jid),
            )
        handler = self._handlers.get(kind)
        if handler is None:
            with self._lock:
                self._conn.execute(
                    "UPDATE jobs SET status = 'DEAD_LETTER', last_error = ?, updated_at = ? WHERE id = ?",
                    (f"Unknown handler: {kind}", _now_iso(), jid),
                )
            return True
        try:
            result = handler(tid, payload)
            with self._lock:
                self._conn.execute(
                    "UPDATE jobs SET status = 'SUCCEEDED', result_json = ?, last_error = NULL, updated_at = ? WHERE id = ? AND status = 'RUNNING'",
                    (json.dumps(result, separators=(",", ":")), _now_iso(), jid),
                )
        except Exception as exc:
            err = f"{type(exc).__name__}: {str(exc)[:200]}"
            new_st = "DEAD_LETTER" if attempts >= max_att else "PENDING"
            backoff_ms = min(60_000, 200 * (2 ** attempts))
            with self._lock:
                self._conn.execute(
                    "UPDATE jobs SET status = ?, last_error = ?, next_run_ms = ?, updated_at = ? WHERE id = ? AND status = 'RUNNING'",
                    (new_st, err, _now_ms() + backoff_ms, _now_iso(), jid),
                )
        return True

    def start(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        self._stop.clear()
        self._worker = threading.Thread(target=self._loop, daemon=True)
        self._worker.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                did = self.process_one()
            except Exception:
                # Never allow a single transient DB/JSON fault to kill the worker loop permanently
                did = False
                self._stop.wait(timeout=0.5)  # not money
            if not did:
                self._wake.wait(timeout=0.25)  # not money
                self._wake.clear()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._worker is not None:
            self._worker.join(timeout=2.0)  # not money
