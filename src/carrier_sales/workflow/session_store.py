"""SQLite unit of work for a single-deployment sandbox.

A write transaction serializes state transitions and simulated reservations.
No network writes are allowed through this sandbox API.
"""
from contextvars import ContextVar
from functools import wraps
import os
from pathlib import Path
import sqlite3

from fastapi import HTTPException
from carrier_sales.domain.session import CallSession

_current = ContextVar("unit_of_work", default=None)


def transactional(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        request = kwargs.get("request")
        conversation = kwargs.get("_")
        if conversation is not None and request.call_id != conversation:
            raise HTTPException(403, "CONVERSATION_MISMATCH")
        path = Path(os.getenv("CARRIER_DB_PATH", "data/carrier.sqlite3"))
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10)
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS reservations (load_id TEXT PRIMARY KEY, call_id TEXT NOT NULL)")
            conn.commit()
            conn.execute("BEGIN IMMEDIATE")
            sessions = {}
            token = _current.set((conn, sessions))
            try:
                result = fn(*args, **kwargs)
                for session in sessions.values():
                    conn.execute(
                        "INSERT INTO sessions VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                        (session.call_id, session.model_dump_json()),
                    )
                conn.commit()
                return result
            except BaseException:
                conn.rollback()
                raise
            finally:
                _current.reset(token)
        finally:
            conn.close()
    return wrapped


def get_session(call_id: str) -> CallSession | None:
    conn, sessions = _current.get()
    if call_id not in sessions:
        row = conn.execute("SELECT payload FROM sessions WHERE id=?", (call_id,)).fetchone()
        if row is not None:
            sessions[call_id] = CallSession.model_validate_json(row[0])
    return sessions.get(call_id)


def get_or_create_session(call_id: str) -> CallSession:
    session = get_session(call_id)
    if session is None:
        session = CallSession(call_id=call_id)
        _current.get()[1][call_id] = session
    return session


def delete_session(call_id: str) -> None:
    conn, sessions = _current.get()
    sessions.pop(call_id, None)
    conn.execute("DELETE FROM sessions WHERE id=?", (call_id,))


def is_reserved(load_id: str) -> bool:
    conn, _ = _current.get()
    return conn.execute("SELECT 1 FROM reservations WHERE load_id=?", (load_id,)).fetchone() is not None


def reserve(load_id: str, call_id: str) -> None:
    conn, _ = _current.get()
    conn.execute("INSERT INTO reservations VALUES (?, ?)", (load_id, call_id))
