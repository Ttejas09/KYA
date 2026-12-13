"""The KYA scorer service: POST /score and POST /observe (service/AGENTS.md, design p.5, p.9, p.21).

How it works:
1. **Start-up** (`build_store`): the seed writes of the whole timeline are made once, from the
   world, the registry and the runs' edits (jobs/state_seed), and queued in a state store
   (common/state_store.py). Then the journal of earlier `/observe` writes is replayed, so a
   restart is back exactly where it stopped, and the seed is let in up to the earliest moment
   the service will be asked about: the runs' first day, or KYA_STATE_AS_OF (a date, a time in
   ms, or "now" for a demo on the real clock). Nothing is read from disk after this, and no
   request pays for loading the seed.
2. **POST /score**: the moment being decided, T, is the visit's last payment
   (`engine.decision_time`). The store lets in every seed write from before T and hands out a
   read-only view as of T. If the store already holds anything from T on (a later visit has been
   observed, say), the view is refused and the answer is 409: the scorer can't decide for a
   moment it has moved past without seeing that moment's future (invariant 8). The bank then
   fails safe to step-up.
   Each decision then gets one line in the audit log (data/state/audit.jsonl): the input's
   hash, the versions, each lane's time and any overrun, and the answer, so it can be replayed
   (`engine.score.replay_problems`), written before the answer leaves, so a crash can't lose it.
   A payment the scorer didn't block is then counted on its mandate at once, at the decision
   moment (store item 6, jobs/mandate_counters `decided_writes`; contract 1.14.0): the next
   decision sees it even if this visit is never observed.
3. **POST /observe**: the bank sends each finished visit. The profile updater
   (jobs/profile_update, once for each customer signed in during the visit) and the mandate
   counter updater (which corrects each count to the payment's outcome, and counts nothing
   twice) turn it into writes at the visit's end, which are journalled and then
   applied, so the next decision knows about it. A visit that finished after later payments
   were decided takes effect from the latest decided moment instead (the store's rule), so
   those decisions replay as they were made. Not in the scoring path.

Any error is an HTTP error, never a decision: the bank's client turns it into step-up
(invariant 4). Handlers are `async` and never wait between taking a view and scoring, so on the
one event loop no write can land in the middle of a decision.
"""

from __future__ import annotations

import gc
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from common.state_store import FutureWriteError, StateStore, Write, rebuild
from engine import decision_time
from engine.continuity import fingerprint
from engine.runtime import audit_record, log_problem
from engine.score import score_with_timings
from jobs.mandate_counters import counter_writes, decided_writes
from jobs.memory_update import MemoryUpdater, account_owners, decided_part
from jobs.payee_history import payee_history_writes
from jobs.profile_update import profile_writes, visits_of_bank_log
from jobs.reputation_update import reputation_writes
from jobs.state_seed import runs_start_ms, world_writes
from service.console_feed import append_feed, trust_line

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "contracts" / "golden"


def warm_up() -> None:
    """Score each golden once on an empty, throwaway store before serving. The first decision
    down each code path (lazy imports, first model and sketch calls) took 40-115 ms live, past
    the 100 ms limit; warmed, the same decisions take about 8 ms. The live store is never
    touched, and a golden that fails here only means a cold first call, never a wrong one."""
    for log_file in sorted(GOLDEN.glob("*/log.json")):
        try:
            log = json.loads(log_file.read_text("utf-8"))
            score_with_timings(log, StateStore().view(decision_time(log)))
        except Exception:  # warming is best effort; the request path keeps its own fail-safe
            continue


IST = timezone(timedelta(hours=5, minutes=30))
MAX_BODY_BYTES = 2 * 1024 * 1024  # a visit log is a few hundred KB at most (invariant 11)


def build_store(
    state_dir: Path,
    journal: Path | None,
    seed: list[Write] | None = None,
    as_of_ms: int | None = None,
) -> StateStore:
    """The store as of start-up: the whole timeline's seed queued, the journal replayed, the seed
    let in up to `as_of_ms`. `seed` lets tests make the half-million seed writes once and start
    many stores from them."""
    if seed is None:
        # KYA_SEED_LATER: folders whose state/run_world.json adds edits on top of the runs' (the
        # live demo's attack-card set-ups), so the scorer knows the world the demo's banks show.
        later = os.environ.get("KYA_SEED_LATER", "")
        seed = world_writes(state_dir, later=tuple(Path(p) for p in later.split(os.pathsep) if p))
    return rebuild(seed, journal, as_of_ms)


def start_moment(state_dir: Path, seed: list[Write] | None) -> int | None:
    """The earliest moment the service will be asked about: KYA_STATE_AS_OF if set (an ISO date
    or time in India time, whole ms, or "now"), else the runs' first day. A store a test seeded
    itself starts at the beginning."""
    wanted = os.environ.get("KYA_STATE_AS_OF", "").strip()
    if wanted == "now":
        return int(time.time() * 1000)
    if wanted.isdigit():
        return int(wanted)
    if wanted:
        moment = datetime.fromisoformat(wanted)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=IST)
        return int(moment.timestamp() * 1000)
    return runs_start_ms(state_dir / "world") if seed is None else None


def served_before(audit: Path) -> int | None:
    """The latest moment decided before a restart, from the audit log, so an observation that
    arrives late after the restart still can't reach back before those decisions."""
    if not audit.is_file():
        return None
    latest = None
    for line in audit.read_text("utf-8").split("\n"):
        if line.strip():
            try:
                moment = json.loads(line)["decided_at_ms"]
            except (ValueError, KeyError, TypeError):
                continue  # a line cut short by a crash
            latest = moment if latest is None else max(latest, moment)
    return latest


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
    """One line per decision (design p.21), after the latency is measured, before the answer."""
    with open(audit, "a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(record, sort_keys=True) + "\n")


def create_app(
    state_dir: Path | None = None,
    journal: Path | None = None,
    seed: list[Write] | None = None,
    audit: Path | None = None,
    as_of_ms: int | None = None,
    console_feed: Path | None = None,
) -> FastAPI:
    state_dir = state_dir or Path(os.environ.get("KYA_STATE_DIR", ROOT / "data" / "state"))
    if journal is None:
        journal = Path(os.environ.get("KYA_JOURNAL", state_dir / "journal.jsonl"))
    if audit is None:
        audit = Path(os.environ.get("KYA_AUDIT", state_dir / "audit.jsonl"))
    if as_of_ms is None:
        as_of_ms = start_moment(state_dir, seed)
    if console_feed is None and os.environ.get("KYA_CONSOLE_FEED"):  # demo mode only (5.1)
        console_feed = Path(os.environ["KYA_CONSOLE_FEED"])
    store = build_store(state_dir, journal, seed, as_of_ms)
    store.served_ms = served_before(audit)
    # The seeded store is millions of long-lived objects; a full collection walking them all
    # took a decision past the 100 ms limit about once in 5,000. Freezing them leaves later
    # collections only what requests create.
    gc.collect()
    gc.freeze()
    warm_up()
    app = FastAPI(title="KYA scorer", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.store = store
    # Cross-session memory's in-process sketches (3.15) and each open visit's decisions, which its
    # agent's reputation learns from when the visit ends (3.16). Both live in this one process.
    memory = MemoryUpdater(account_owners(state_dir) if seed is None else {})
    decided: dict[str, list[list[str]]] = {}

    def operator_of(agent_id: str) -> str | None:
        card = store.written("agent_registry", agent_id, "card")
        return card.get("operator_id") if card else None

    def counted(key: str, session_id: str) -> frozenset:
        """The payments of this visit already counted on this mandate, whatever their moment:
        the updaters' own bookkeeping, never handed to the engine."""
        return store.written("mandate_counters", key, f"counted/{session_id}", frozenset())

    @app.post("/score")
    async def score_visit(request: Request):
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
        # Demo mode: the console's trust line, built before the decision because each point
        # needs a view as of its own, earlier moment (service/console_feed.py). Display work,
        # so the scorer's clock starts after it.
        line = trust_line(events, store) if console_feed is not None else None
        started = time.perf_counter() if line is not None else started
        try:
            view = store.view(at_ms)
        except FutureWriteError:
            return JSONResponse({"error": "the scorer's state has moved past this moment"}, 409)
        except ValueError:  # a moment that isn't whole milliseconds
            return JSONResponse({"error": "timestamp_ms must be whole milliseconds"}, 400)
        try:
            decision, lane_ms, overruns = score_with_timings(events, view)
            # Item 6, at the decision moment: a payment not blocked counts on its mandate now,
            # so the next decision sees it even if this visit is never observed (1.14.0).
            counts = decided_writes(events, decision["action"], at_ms, counted)
        except Exception as exc:  # fail safe: an error is never a decision (invariant 4)
            return JSONResponse({"error": f"scoring failed: {type(exc).__name__}"}, 503)
        decision["scoring_latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
        record = {"session_id": events[0].get("session_id"), "decided_at_ms": at_ms}
        append_audit(audit, {**record, **audit_record(decision, lane_ms, overruns)})
        if console_feed is not None:
            append_feed(console_feed, {**record, "decision": decision, "trust_line": line})
        store.apply(counts)  # journalled first, like every write
        codes = [i["code"] for i in decision["details"]["evidence"]]
        decided.setdefault(str(events[0].get("session_id")), []).append(codes)
        return decision

    @app.post("/observe")
    async def observe_visit(request: Request):
        body = await request.body()
        if len(body) > MAX_BODY_BYTES:
            return JSONResponse({"error": "log too large"}, status_code=413)
        try:
            events = read_events(body)
            if (problem := log_problem(events)) is not None:  # e.g. a far-future time
                raise ValueError(problem)
            writes = [w for visit in visits_of_bank_log(events) for w in profile_writes(visit)]
            writes += [
                w for visit in visits_of_bank_log(events) for w in payee_history_writes(visit)
            ]
            writes += counter_writes(events, counted)  # item 6, corrected to each outcome
            visit = str(events[0].get("session_id"))
            writes += reputation_writes(  # items 9 and 10
                events, decided.pop(visit, []), fingerprint(decided_part(events)), operator_of
            )
            writes += memory.writes(events, store.written)  # item 8; last: it keeps state
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:  # 1e307 overflows
            return JSONResponse({"error": f"unreadable visit: {type(exc).__name__}"}, 400)
        applied = store.apply(writes)
        return {"observed": True, "writes": len(applied)}

    return app
