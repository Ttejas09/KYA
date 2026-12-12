"""The analyst console (PLAN 5.1, console/AGENTS.md, brief p.12): a read-only page that shows
every decision the scorer makes during the demo, and offline replays of the golden sessions.

How it works:
- **Live:** the scorer, started in demo mode, appends one line per decision to the console feed
  (KYA_CONSOLE_FEED, written by service/console_feed.py): the whole decision and its trust line.
  The console only reads that file, like the audit log; it never imports the engine and never
  scores anything itself, so it can't change a decision.
- **Replays:** `kya.py demo replays` writes the goldens in the same format to
  results/demo/replays/, the backup when the venue's network or the LLM API fails.
- The page (console/static/index.html) polls `/api/sessions` and draws the selected decision.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

ROOT = Path(__file__).resolve().parents[1]
FEED = ROOT / "data" / "state" / "console_feed.jsonl"
REPLAYS = ROOT / "results" / "demo" / "replays"
PAGE = Path(__file__).with_name("static") / "index.html"


def read_feed(feed: Path) -> list[dict[str, Any]]:
    """Every decision in the feed, oldest first; a line being written right now is skipped."""
    if not feed.is_file():
        return []
    records = []
    for line in feed.read_text("utf-8").split("\n"):
        try:
            records.append(json.loads(line))
        except ValueError:
            continue
    return records


def summary(key: str, kind: str, record: dict[str, Any]) -> dict[str, Any]:
    d = record["decision"]
    return {
        "key": key,
        "kind": kind,
        "session_id": record.get("session_id"),
        "title": record.get("title") or record.get("session_id"),
        "decided_at_ms": record.get("decided_at_ms"),
        "agent_class": d["agent_class"],
        "agent_trust_score": d["agent_trust_score"],
        "action": d["action"],
    }


def create_app(feed: Path | None = None, replays: Path = REPLAYS) -> FastAPI:
    feed = feed or Path(os.environ.get("KYA_CONSOLE_FEED", FEED))
    app = FastAPI(title="KYA analyst console", docs_url=None, redoc_url=None, openapi_url=None)

    def records() -> dict[str, tuple[str, dict[str, Any]]]:
        out: dict[str, tuple[str, dict[str, Any]]] = {}
        for i, record in enumerate(read_feed(feed)):
            out[f"live-{i}"] = ("live", record)
        for path in sorted(replays.glob("*.json")):
            out[f"replay-{path.stem}"] = ("replay", json.loads(path.read_text("utf-8")))
        return out

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(PAGE, media_type="text/html; charset=utf-8")

    @app.get("/api/sessions")
    def sessions() -> list[dict[str, Any]]:
        listed = [summary(key, kind, r) for key, (kind, r) in records().items()]
        live = [s for s in listed if s["kind"] == "live"][::-1]  # newest first
        return live + [s for s in listed if s["kind"] == "replay"]

    @app.get("/api/session/{key}")
    def session(key: str):
        found = records().get(key)
        if found is None:
            return JSONResponse({"error": "no such session"}, status_code=404)
        kind, record = found
        return {"key": key, "kind": kind, **record}

    return app


app = create_app()
