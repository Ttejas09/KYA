"""Session event logger writing schema-compliant .jsonl files to data/raw/ (PLAN 1.5–1.6)."""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from pathlib import Path
from typing import Any

DEFAULT_LOG_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"
_NETWORK_SALT = "kya-synthetic-net-v1"


def now_ms() -> int:
    """Current server wall-clock time in milliseconds since Unix epoch."""
    return int(time.time() * 1000)


def hash_network(host: str | None) -> str:
    """Return a salted hash of the client host/IP; never store raw IPs."""
    raw = f"{_NETWORK_SALT}:{host or 'unknown'}".encode()
    return "nh_" + hashlib.sha256(raw).hexdigest()[:12]


def new_session_id() -> str:
    """Generate a contract-valid session_id (^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$)."""
    return f"S-{secrets.token_hex(6)}"


class SessionLogger:
    """Thread-safe per-session event writer outputting time-sorted .jsonl logs."""

    def __init__(self, log_dir: Path | None = None) -> None:
        self.log_dir = log_dir if log_dir is not None else DEFAULT_LOG_DIR
        self._lock = threading.Lock()
        self._counters: dict[str, int] = {}
        self._events: dict[str, list[dict[str, Any]]] = {}

    def log_path(self, session_id: str) -> Path:
        return self.log_dir / f"{session_id}.jsonl"

    def _next_event_id(self, session_id: str) -> str:
        seq = self._counters.get(session_id, 0) + 1
        self._counters[session_id] = seq
        return f"e{seq:04d}"

    def append(self, session_id: str, event: dict[str, Any]) -> dict[str, Any]:
        """Assign session_id/event_id, keep events sorted by timestamp_ms, and flush .jsonl."""
        with self._lock:
            record = dict(event)
            record["session_id"] = session_id
            record.setdefault("event_id", self._next_event_id(session_id))
            record.setdefault("timestamp_ms", now_ms())

            buf = self._events.setdefault(session_id, [])
            buf.append(record)
            buf.sort(key=lambda item: item["timestamp_ms"])

            self.log_dir.mkdir(parents=True, exist_ok=True)
            lines = [json.dumps(item, separators=(",", ":")) for item in buf]
            self.log_path(session_id).write_text("\n".join(lines) + "\n", encoding="utf-8")
            return record

    def append_many(self, session_id: str, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Append a batch of events atomically and flush once."""
        if not events:
            return []
        with self._lock:
            buf = self._events.setdefault(session_id, [])
            written: list[dict[str, Any]] = []
            for event in events:
                record = dict(event)
                record["session_id"] = session_id
                record.setdefault("event_id", self._next_event_id(session_id))
                record.setdefault("timestamp_ms", now_ms())
                buf.append(record)
                written.append(record)

            buf.sort(key=lambda item: item["timestamp_ms"])
            self.log_dir.mkdir(parents=True, exist_ok=True)
            lines = [json.dumps(item, separators=(",", ":")) for item in buf]
            self.log_path(session_id).write_text("\n".join(lines) + "\n", encoding="utf-8")
            return written

    def events_for(self, session_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._events.get(session_id, []))
