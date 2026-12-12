"""The latency harness (PLAN 2.14; design p.21-22): how long the scorer takes, step by step.

How it works:
1. **A warm process, built once.** The state store is seeded from the world exactly as the
   service does at start-up (jobs/state_seed), and the reason-code catalogue and schemas are
   already loaded on import. Nothing here is timed.
2. **Each visit is scored as the service scores it.** The visit becomes the request body the bank
   would send (`scorer_input`: the events that had arrived by the payment, bounded), and the clock
   runs from "the handler has the body" to "the answer is ready" (p.22): reading the JSON and
   checking the log, a view of the store as of the decision moment, then the engine. Visits are
   scored in time order, because the store only moves forward, and each is scored `repeat` times
   so the percentiles are stable. Letting in the seed writes between one visit's moment and the
   next is done before the clock starts: live, that happens a few seconds at a time, not the
   days that separate two recorded visits.
3. **Each step against its row in the p.21 table.** The engine reports each lane's own time; the
   harness also times the parts around them (reading the log, the store view, the features
   model A will read). A step that isn't built yet is reported as "not built", never as zero.
4. **Latency against log length.** Recorded visits are grouped by their number of events, and
   G04 is padded with telemetry to 1,000 ... 30,000 events, to show the input bound holds the
   time flat (p.21: bounded input).

The report names the CPU, Python and the code's versions, so a number is never quoted without
the machine it came from.
"""

from __future__ import annotations

import gc
import hashlib
import json
import platform
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from common.contracts import read_log
from common.scoring_input import scorer_input
from common.state_store import StateStore, rebuild
from engine import decision_time, goals
from engine.actor_features import base_features
from engine.hijack import hijack_moment
from engine.lanes import customer_facts
from engine.runtime import bounded, log_problem
from engine.score import decision_point, score_with_timings, session_of
from jobs.mandate_counters import decided_writes
from jobs.state_seed import world_writes

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "contracts" / "golden"
TARGET_P95_MS = 30.0  # design p.21: p95 at or under 30 ms
LIMIT_MS = 100.0  # the brief's budget
LENGTH_BINS = (50, 100, 200, 400, 1_000, 3_000, 10_000)
PARTLY_BUILT = {
    "models": "actor lane less features: model A or B, novelty, segments (fusion: decision row)",
    "goal": "goal estimate and hijack change points, timed apart from the allegiance lane",
}
PADDED_LENGTHS = (1_000, 3_000, 10_000, 30_000)

# The p.21 table: each step, the ms its p95 must stay within, the target as the design writes it,
# and the timing key that measures it (None = not built yet, listed so the table is complete).
# A row only partly built says what it measures in PARTLY_BUILT.
STEPS = (
    ("Parse and validate the JSON log", 5.0, "a few ms", "parse"),
    ("One feature pass over events", 5.0, "a few ms", "features"),
    ("Mandate rules and signature check (Ed25519 verify)", 1.0, "under 1 ms", "rules"),
    ("State-store and counter lookups (in memory)", 1.0, "under 1 ms", "store"),
    ("Goal estimate and change-point pass", 1.0, "about 1 ms", "goal"),
    ("Two gradient-boosted models plus the fusion model", 3.0, "1-3 ms", "models"),
    ("Decision and reason-code text", 1.0, "under 1 ms", "decision"),
)


@dataclass
class Visit:
    name: str
    events: list[dict[str, Any]]  # what the bank sends for this decision
    raw_events: int  # the visit's length before bounding
    at_ms: int = 0
    timings: list[dict[str, float]] = field(default_factory=list)


def cpu_name() -> str:
    """The processor's marketing name, so a result names its machine."""
    if sys.platform == "win32":
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            )
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text("utf-8", "replace").split("\n"):
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or platform.machine() or "unknown CPU"


def name_of(path: Path) -> str:
    """A golden is named by its folder (each golden file is log.json), a recording by its file."""
    return path.parent.name if path.name == "log.json" else path.name


def visit_of(name: str, log: list[dict[str, Any]]) -> Visit | None:
    """The request the bank would send for this log's decision; None if it has no event left."""
    log = [e for e in log if e["event_type"] != "payment_outcome"]
    if not log:
        return None
    payments = [e for e in log if e["event_type"] == "transaction"]
    try:
        events = scorer_input(log, payments[-1]["event_id"]) if payments else log
    except ValueError:  # an id with no arrival number (a hand-written log): send it whole
        events = log
    return Visit(name=name, events=events, raw_events=len(log), at_ms=decision_time(events))


def padded_g04(length: int) -> Visit:
    """G04 (a mandate breach) after `length` events of telemetry, as an agent could send: half
    mouse moves (thinned to POINTER_CAP) and half keystrokes (cut by the WINDOW_EVENTS window)."""
    folder = next(GOLDEN.glob("G04*"))
    log = [
        e
        for e in json.loads((folder / "log.json").read_text("utf-8"))
        if e["event_type"] != "payment_outcome"
    ]
    first = log[0]["timestamp_ms"]
    mouse = {"points": [{"dt_ms": 16, "x": 1.0, "y": 2.0}] * 20}
    key = {"dwell_ms": 80.0, "flight_ms": 120.0, "backspace": False}
    pad = []
    for n in range(length):
        event = {
            "session_id": log[0]["session_id"],
            "event_id": "x",
            "timestamp_ms": first - length + n,
            "page": "/dashboard",
        }
        if n % 2:
            event.update(event_type="keystroke", element_id="search", keystroke=key)
        else:
            event.update(event_type="mouse_move", mouse_move=mouse)
        pad.append(event)
    numbered = [{**e, "event_id": f"e{n:06d}"} for n, e in enumerate(pad + log, start=1)]
    visit = visit_of(f"G04 padded to {length:,} events", numbered)
    assert visit is not None
    return visit


def time_one(store: StateStore, visit: Visit) -> dict[str, float]:
    """One decision, timed the way the service times it, with its steps."""
    body = json.dumps({"events": visit.events}).encode("utf-8")
    t0 = time.perf_counter()
    events = json.loads(body)["events"]
    if log_problem(events) is not None:
        raise ValueError(f"{visit.name}: unreadable log")
    at_ms = decision_time(events)
    t1 = time.perf_counter()
    view = store.view(at_ms)
    t2 = time.perf_counter()
    decision, lane_ms, _ = score_with_timings(events, view)
    decided_writes(events, decision["action"], at_ms)  # the service counts it before answering
    t3 = time.perf_counter()
    # Timed again on their own, outside the answer's time, so the engine's total can be split:
    # its own second check of the log, the bounding and session set-up, the customer's facts it
    # reads from the view before any lane runs, and the features model A reads (inside the
    # actor lane's time too, so the models' own share is that time less the features').
    log_problem(events)
    t4 = time.perf_counter()
    sent, _ = bounded(decision_point(events))
    session = session_of(sent, view)
    t5 = time.perf_counter()
    customer_facts(view, session.principal_id)
    t6 = time.perf_counter()
    base_features(decision_point(events))
    t7 = time.perf_counter()
    # The audit's input hash (invariant 9), exactly as engine/score.py writes it.
    hashlib.sha256(json.dumps(events, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    t8 = time.perf_counter()
    recheck_ms, setup_ms, facts_ms = (t4 - t3) * 1000, (t5 - t4) * 1000, (t6 - t5) * 1000
    hash_ms = (t8 - t7) * 1000
    # Goal estimate and hijack change points (p.21's own row), timed on their own; they also
    # run inside the allegiance lane, whose time is in "payee".
    t9 = time.perf_counter()
    model = goals.current_model()
    if model is not None:
        states = [state for state, _ in goals.goal_states(sent)]
        goals.read_goal(model, states, "utility_bill")
    hijack_moment(sent, model)
    goal_ms = (time.perf_counter() - t9) * 1000
    lanes = sum(lane_ms.values())
    return {
        "total": (t3 - t0) * 1000,  # body in -> answer ready (p.22)
        "parse": (t1 - t0) * 1000 + recheck_ms,  # the service's check and the engine's own
        "store": (t2 - t1) * 1000 + facts_ms,  # the view, and the customer's facts read from it
        "rules": lane_ms.get("authority", 0.0) + lane_ms.get("authenticity", 0.0),
        "payee": lane_ms.get("allegiance", 0.0) + lane_ms.get("context", 0.0),
        "setup": max(setup_ms - facts_ms, 0.0),  # bounding the input, finding the payment
        "input_hash": hash_ms,
        # What is left: the ledger, costs, floors and reason text, and the mandate count.
        "decision": max((t3 - t2) * 1000 - lanes - recheck_ms - setup_ms - hash_ms, 0.0),
        "features": (t7 - t6) * 1000,
        "goal": goal_ms,
        "models": max(lane_ms.get("actor", 0.0) - (t7 - t6) * 1000, 0.0),
        "action": decision["action"],
    }


def run(log_paths: list[Path], repeat: int = 20, state_dir: Path | None = None) -> dict[str, Any]:
    """Score every visit `repeat` times in one warm process; returns the report as data."""
    state_dir = state_dir or ROOT / "data" / "state"
    started = time.perf_counter()
    store = rebuild(world_writes(state_dir), None)
    seed_s = time.perf_counter() - started
    gc.collect()  # as the service does after loading its store (service/app.py)
    gc.freeze()
    visits = [visit_of(name_of(p), read_log(p)) for p in log_paths]
    visits = sorted((v for v in visits if v is not None), key=lambda v: v.at_ms)
    skipped = []
    for visit in visits:
        store.advance_to(visit.at_ms)  # untimed: live, this is seconds of writes, not days
        try:
            visit.timings = [time_one(store, visit) for _ in range(repeat)]
        except Exception as exc:  # a visit the scorer refuses (fewer than 3 reasons ...) or 409
            skipped.append({"visit": visit.name, "why": str(exc)[:100] or type(exc).__name__})
    scored = [v for v in visits if v.timings]
    padded = []
    for length in PADDED_LENGTHS:
        fresh = rebuild([], None)  # an empty store: G04's customer isn't in the world
        visit = padded_g04(length)
        visit.timings = [time_one(fresh, visit) for _ in range(max(3, repeat // 4))]
        padded.append(visit)
    return report(scored, padded, skipped, repeat, seed_s)


def percentiles(values: list[float]) -> dict[str, float]:
    if len(values) < 2:
        only = values[0] if values else float("nan")
        return {"p50": only, "p95": only, "p99": only, "max": only}
    cuts = statistics.quantiles(values, n=100, method="inclusive")
    return {
        "p50": round(statistics.median(values), 3),
        "p95": round(cuts[94], 3),
        "p99": round(cuts[98], 3),
        "max": round(max(values), 3),
    }


def report(
    scored: list[Visit], padded: list[Visit], skipped: list[dict], repeat: int, seed_s: float
) -> dict[str, Any]:
    every = [t for v in scored for t in v.timings]
    steps = []
    for name, target, written, key in STEPS:
        if key is None:
            steps.append({"step": name, "target": written, "measured": "not built"})
            continue
        p = percentiles([t[key] for t in every])
        row = {
            "step": name,
            "target": written,
            "p50_ms": p["p50"],
            "p95_ms": p["p95"],
            "within": p["p95"] <= target,
        }
        if key in PARTLY_BUILT:
            row["note"] = PARTLY_BUILT[key]
        steps.append(row)
    payee = percentiles([t["payee"] for t in every])
    setup = percentiles([t["setup"] for t in every])
    input_hash = percentiles([t["input_hash"] for t in every])
    by_length = []
    for low, high in zip((0, *LENGTH_BINS), (*LENGTH_BINS, None), strict=True):
        group = []
        for v in scored:
            if low <= v.raw_events and (high is None or v.raw_events < high):
                group.extend(v.timings)
        if group:
            row = {"events": f"{low}-{high - 1}" if high else f"{low}+", "decisions": len(group)}
            by_length.append({**row, **percentiles([t["total"] for t in group])})
    padded_rows = []
    for v in padded:
        row = {"visit": v.name, "events_sent": len(v.events)}
        padded_rows.append({**row, **percentiles([t["total"] for t in v.timings])})
    total = percentiles([t["total"] for t in every])
    return {
        "machine": {
            "cpu": cpu_name(),
            "python": platform.python_version(),
            "os": platform.platform(),
        },
        "visits": len(scored),
        "repeat": repeat,
        "decisions_timed": len(every),
        "seed_load_s": round(seed_s, 2),
        "skipped": skipped,
        "total_ms": total,
        "target_p95_ms": TARGET_P95_MS,
        "limit_ms": LIMIT_MS,
        "meets_target": total["p95"] <= TARGET_P95_MS and total["max"] < LIMIT_MS,
        "steps": steps,
        "allegiance_and_context_lanes": {
            "note": "payee origin, name check, purpose fit, memory reads; not a p.21 row",
            **payee,
        },
        "input_setup": {"note": "bounding the input, finding the payment; not a p.21 row", **setup},
        "input_hash": {
            "note": "the audit's SHA-256 of the log (invariant 9); not a p.21 row",
            **input_hash,
        },
        "by_length": by_length,
        "padded": padded_rows,
        # every decision's total, for the latency histogram (PLAN 4.9)
        "samples_total_ms": [round(t["total"], 3) for t in every],
    }
