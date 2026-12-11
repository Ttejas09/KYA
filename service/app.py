"""The KYA scorer service: POST /score and POST /observe (service/AGENTS.md, design p.5, p.9, p.21).

How it works:
1. **Start-up** (`build_store`): the seed writes of the whole timeline are made once, from the
   world, the registry and the runs' edits (jobs/state_seed), and queued in a state store
   (common/state_store.py). Then the journal of earlier `/observe` writes is replayed, so a
   restart is back exactly where it stopped. Nothing is read from disk after this.
2. **POST /score**: the moment being decided, T, is the visit's last payment
   (`engine.decision_time`). The store lets in every seed write from before T and hands out a
   read-only view as of T. If the store already holds anything from T on (a later visit has been
   observed, say), the view is refused and the answer is 409: the scorer can't decide for a
   moment it has moved past without seeing that moment's future (invariant 8). The bank then
   fails safe to step-up.
   Each decision then gets one line in the audit log (data/state/audit.jsonl): the input's
   hash, the versions, each lane's time and any overrun, and the answer, so it can be replayed
   (`engine.score.replay_problems`). The line is written after the response is sent.
3. **POST /observe**: the bank sends each finished visit. The profile updater
   (jobs/profile_update) turns it into writes at the visit's end, which are journalled and then
   applied, so the next decision knows about it. Not in the scoring path.

Any error is an HTTP error, never a decision: the bank's client turns it into step-up
(invariant 4). Handlers are `async` and never wait between taking a view and scoring, so on the
one event loop no write can land in the middle of a decision.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import JSONResponse

from common.state_store import FutureWriteError, StateStore, Write, rebuild
from engine import decision_time
from engine.runtime import audit_record, log_problem
from engine.score import score_with_timings
from jobs.profile_update import profile_writes, visit_of_bank_log
from jobs.state_seed import world_writes

ROOT = Path(__file__).resolve().parents[1]
MAX_BODY_BYTES = 2 * 1024 * 1024  # a visit log is a few hundred KB at most (invariant 11)


def build_store(
    state_dir: Path, journal: Path | None, seed: list[Write] | None = None
) -> StateStore:
    """The store as of start-up: the whole timeline's seed queued, the journal replayed.
    `seed` lets tests make the half-million seed writes once and start many stores from them."""
    return rebuild(world_writes(state_dir) if seed is None else seed, journal)


def read_events(body: bytes) -> list[dict]:
    """The request body `{"events": [...]}`; ValueError if it isn't one."""
    try:
        events = json.loads(body)["events"]
    except (ValueError, KeyError, TypeError):
        raise ValueError('body must be {"events": [...]}') from None
    if not isinstance(events, list) or not events or not all(isinstance(e, dict) for e in events):
        raise ValueError('body must be {"events": [...]}, with at least one event')
    return events


def append_audit(audit: Path, record: dict) -> None:
    """One line per decision (design p.21). Runs after the response is sent, off the timed path."""
    with open(audit, "a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(record, sort_keys=True) + "\n")


def create_app(
    state_dir: Path | None = None,
    journal: Path | None = None,
    seed: list[Write] | None = None,
    audit: Path | None = None,
) -> FastAPI:
    state_dir = state_dir or Path(os.environ.get("KYA_STATE_DIR", ROOT / "data" / "state"))
    if journal is None:
        journal = Path(os.environ.get("KYA_JOURNAL", state_dir / "journal.jsonl"))
    if audit is None:
        audit = Path(os.environ.get("KYA_AUDIT", state_dir / "audit.jsonl"))
    store = build_store(state_dir, journal, seed)
    app = FastAPI(title="KYA scorer", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.store = store

    @app.post("/score")
    async def score_visit(request: Request, background: BackgroundTasks):
        body = await request.body()
        started = time.perf_counter()  # design p.22: from "request body received"
        if len(body) > MAX_BODY_BYTES:
            return JSONResponse({"error": "log too large"}, status_code=413)
        try:
            events = read_events(body)
            if (problem := log_problem(events)) is not None:
                raise ValueError(f"unreadable log: {problem}")
            at_ms = decision_time(events)
        except (ValueError, KeyError, TypeError) as exc:
            return JSONResponse({"error": str(exc) or "unreadable log"}, status_code=400)
        try:
            view = store.view(at_ms)
        except FutureWriteError:
            return JSONResponse({"error": "the scorer's state has moved past this moment"}, 409)
        except ValueError:  # a moment that isn't whole milliseconds
            return JSONResponse({"error": "timestamp_ms must be whole milliseconds"}, 400)
        try:
            decision, lane_ms, overruns = score_with_timings(events, view)
        except Exception as exc:  # fail safe: an error is never a decision (invariant 4)
            return JSONResponse({"error": f"scoring failed: {type(exc).__name__}"}, 503)
        decision["scoring_latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
        record = {"session_id": events[0].get("session_id"), "decided_at_ms": at_ms}
        background.add_task(
            append_audit, audit, {**record, **audit_record(decision, lane_ms, overruns)}
        )
        return decision

    @app.post("/observe")
    async def observe_visit(request: Request):
        body = await request.body()
        if len(body) > MAX_BODY_BYTES:
            return JSONResponse({"error": "log too large"}, status_code=413)
        try:
            visit = visit_of_bank_log(read_events(body))
            writes = profile_writes(visit) if visit is not None else []
        except (ValueError, KeyError, TypeError) as exc:
            return JSONResponse({"error": f"unreadable visit: {type(exc).__name__}"}, 400)
        store.apply(writes)
        return {"observed": True, "writes": len(writes)}

    return app
