"""Session event logger writing schema-compliant .jsonl files to data/raw/ (B1, B3, B11)."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from common.contracts import event_problems

logger = logging.getLogger(__name__)

DEFAULT_LOG_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"
# Tests set this so their sessions never land in data/raw/, which holds the real dataset.
LOG_DIR_ENV = "KYA_LOG_DIR"
IDLE_TIMEOUT_MS = 30 * 60 * 1000
_DEFAULT_SALT = "kya-dev-salt-change-me"


def now_ms() -> int:
    """Current server wall-clock time in milliseconds since Unix epoch."""
    return int(time.time() * 1000)


def _salt_bytes() -> bytes:
    salt = os.environ.get("KYA_HASH_SALT", "").strip() or _DEFAULT_SALT
    return salt.encode("utf-8")


def hash_with_salt(prefix: str, value: str | None) -> str:
    """HMAC-SHA256 hash using KYA_HASH_SALT; never store raw device or network ids."""
    digest = hmac.new(
        _salt_bytes(), (value or "unknown").encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{prefix}_{digest[:12]}"


def hash_network(host: str | None) -> str:
    return hash_with_salt("nh", host)


def hash_device(raw_device: str | None) -> str:
    return hash_with_salt("dh", raw_device)


def new_session_id() -> str:
    """Generate a contract-valid session_id."""
    return f"S-{secrets.token_hex(6)}"


class SessionLogger:
    """Thread-safe append-only per-visit logger; sorts and finalises on visit end."""

    def __init__(self, log_dir: Path | None = None) -> None:
        if log_dir is None:
            log_dir = (
                Path(os.environ[LOG_DIR_ENV]) if os.environ.get(LOG_DIR_ENV) else DEFAULT_LOG_DIR
            )
        self.log_dir = log_dir
        self._lock = threading.Lock()
        self._counters: dict[str, int] = {}
        self._visit_start_ms: dict[str, int] = {}
        self._last_activity_ms: dict[str, int] = {}
        self._last_written_ts: dict[str, int] = {}
        self._finalized: set[str] = set()
        self.dropped_count: int = 0

    def log_path(self, session_id: str) -> Path:
        return self.log_dir / f"{session_id}.jsonl"

    def _next_event_id(self, session_id: str) -> str:
        seq = self._counters.get(session_id, 0) + 1
        self._counters[session_id] = seq
        return f"e{seq:04d}"

    def visit_bounds(self, session_id: str) -> tuple[int, int]:
        """Return (visit_start_ms, now_ms) for timestamp validation (B3)."""
        current = now_ms()
        with self._lock:
            start = self._visit_start_ms.setdefault(session_id, current)
            return start, current

    def is_expired(self, session_id: str) -> bool:
        """True if session_id was finalized or idle for >30 minutes (B1)."""
        current = now_ms()
        with self._lock:
            if session_id in self._finalized:
                return True
            last = self._last_activity_ms.get(session_id)
            if last is None:
                return False
            return (current - last) > IDLE_TIMEOUT_MS

    def active_sessions(self) -> list[str]:
        with self._lock:
            return [
                sid
                for sid in self._counters
                if sid not in self._finalized and self.log_path(sid).exists()
            ]

    def _validate_and_prepare(
        self, session_id: str, event: dict[str, Any]
    ) -> dict[str, Any] | None:
        record = dict(event)
        record["session_id"] = session_id
        record.setdefault("event_id", self._next_event_id(session_id))
        record.setdefault("timestamp_ms", now_ms())
        problems = event_problems(record, "extended")
        if problems:
            self.dropped_count += 1
            logger.warning("Dropped invalid event (%s): %s", record.get("event_type"), problems[0])
            return None
        return record

    def append(self, session_id: str, event: dict[str, Any]) -> dict[str, Any] | None:
        """Validate one event with event_problems and append a single line to .jsonl."""
        with self._lock:
            ts = now_ms()
            self._visit_start_ms.setdefault(session_id, ts)
            self._last_activity_ms[session_id] = ts
            record = self._validate_and_prepare(session_id, event)
            if record is None:
                return None
            self.log_dir.mkdir(parents=True, exist_ok=True)
            with self.log_path(session_id).open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, separators=(",", ":")) + "\n")
            prev = self._last_written_ts.get(session_id, 0)
            self._last_written_ts[session_id] = max(prev, record["timestamp_ms"])
            return record

    def append_many(self, session_id: str, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Validate and append a batch of events to .jsonl."""
        if not events:
            return []
        with self._lock:
            ts = now_ms()
            self._visit_start_ms.setdefault(session_id, ts)
            self._last_activity_ms[session_id] = ts
            written: list[dict[str, Any]] = []
            for event in events:
                record = self._validate_and_prepare(session_id, event)
                if record is not None:
                    written.append(record)
            if written:
                self.log_dir.mkdir(parents=True, exist_ok=True)
                path = self.log_path(session_id)
                prev = self._last_written_ts.get(session_id, 0)
                cur = prev
                needs_sort = False
                for r in written:
                    if r["timestamp_ms"] < cur:
                        needs_sort = True
                        break
                    cur = r["timestamp_ms"]
                with path.open("a", encoding="utf-8") as fh:
                    for record in written:
                        fh.write(json.dumps(record, separators=(",", ":")) + "\n")
                max_ts = max(r["timestamp_ms"] for r in written)
                self._last_written_ts[session_id] = max(prev, max_ts)
                if needs_sort:
                    all_events = [
                        json.loads(line)
                        for line in path.read_text(encoding="utf-8").splitlines()
                        if line.strip()
                    ]
                    all_events.sort(key=lambda item: item["timestamp_ms"])
                    lines = [json.dumps(item, separators=(",", ":")) for item in all_events]
                    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return written

    def events_for(self, session_id: str) -> list[dict[str, Any]]:
        """Read current visit events from disk, sorted by timestamp_ms."""
        with self._lock:
            path = self.log_path(session_id)
            if not path.exists():
                return []
            events = [
                json.loads(line)
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            events.sort(key=lambda item: item["timestamp_ms"])
            return events

    def finalize(self, session_id: str) -> list[dict[str, Any]]:
        """Sort the visit log by timestamp_ms, rewrite once, and mark finalized (B1, B11)."""
        with self._lock:
            self._finalized.add(session_id)
            path = self.log_path(session_id)
            if not path.exists():
                return []
            events = [
                json.loads(line)
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            events.sort(key=lambda item: item["timestamp_ms"])
            lines = [json.dumps(item, separators=(",", ":")) for item in events]
            path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            return events
