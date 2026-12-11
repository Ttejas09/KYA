"""The KYA scorer service: POST /score and POST /observe (service/AGENTS.md, design p.9, p.21-22).

How it works: at start-up `world_state()` reads, once, what the scorer may know about every
synthetic customer *as of the world's profile date* (1 Nov 2026): device keys, saved payees,
payees already paid, registered billers, usual amounts per kind, and when each account opened.
`POST /score` then hands each bank visit to `engine.score()` with that state. Nothing is read
from disk per request, and nothing goes over the network.

This is the interim state until the point-in-time store of PLAN 2.6 replays the world and the
runs in time order. Two rules keep it honest meanwhile:
- a session with any event at or before the snapshot's date is refused (409), because the snapshot
  would show it its own future (invariant 8); the bank then fails safe to step-up;
- facts the snapshot can't know (device hashes, cross-session memory, agent incidents) are left
  out, so they count as unavailable, never as safe (invariant 3).
Any error is an HTTP error, never a decision: the bank's client turns it into step-up.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from common.agent_registry import read_registry
from engine import score

ROOT = Path(__file__).resolve().parents[1]
MAX_BODY_BYTES = 2 * 1024 * 1024  # a visit log is a few hundred KB at most (invariant 11)


def world_state(state_dir: Path) -> tuple[dict, int]:
    """The engine's state (engine/lanes.py) from the world files, and the moment it describes."""
    world = state_dir / "world"
    profiles = json.loads((world / "profiles.json").read_text("utf-8"))
    as_of = max(p["as_of_ms"] for p in profiles.values())

    def before(ms) -> bool:
        return ms is not None and ms < as_of

    paid: dict[str, set] = {}
    with open(world / "history.jsonl", encoding="utf-8") as history:
        for line in history:
            visit = json.loads(line)
            if before(visit["end_ms"]):
                paid.setdefault(visit["principal_id"], set()).update(
                    p["payee_id"] for p in visit["payments"]
                )
    customers, opened = {}, {}
    for c in json.loads((world / "customers.json").read_text("utf-8")):
        profile = profiles[c["principal_id"]]
        customers[c["principal_id"]] = {
            "device_keys": [
                d["key"]["x"]
                for d in c["devices"]
                if before(d["added_at"]) and not before(d["revoked_at"])
            ],
            "saved_payees": {p["payee_id"] for p in c["payees"] if before(p["added_at"])},
            "paid_payees": paid.get(c["principal_id"], set()),
            "billers": {b["payee_id"] for b in c["billers"] if before(b["added_at"])},
            "median_inr": {k: v["median"] for k, v in profile["spend_by_category"].items()},
        }
        opened[c["upi_id"]] = opened[c["account"]] = c["account_opened_at"]
    for person in json.loads((world / "payees.json").read_text("utf-8"))["people"]:
        opened[person["payee_id"]] = person["account_opened_at"]
    payees = {pid: {"account_opened_ms": ms} for pid, ms in opened.items() if before(ms)}
    registry = read_registry(state_dir / "agent_registry.json")
    return {"registry": registry, "customers": customers, "payees": payees}, as_of


def create_app(state_dir: Path | None = None) -> FastAPI:
    state, as_of = world_state(
        state_dir or Path(os.environ.get("KYA_STATE_DIR", ROOT / "data" / "state"))
    )
    app = FastAPI(title="KYA scorer", docs_url=None, redoc_url=None, openapi_url=None)

    @app.post("/score")
    async def score_visit(request: Request):
        body = await request.body()
        started = time.perf_counter()  # design p.22: from "request body received"
        if len(body) > MAX_BODY_BYTES:
            return JSONResponse({"error": "log too large"}, status_code=413)
        try:
            events = json.loads(body)["events"]
            # every event, not just the last: a late event must not lift an older payment
            # past the snapshot's moment
            earliest = min(e["timestamp_ms"] for e in events)
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"error": 'body must be {"events": [...]}'}, status_code=400)
        if earliest <= as_of:
            return JSONResponse({"error": "session is older than the scorer's state"}, 409)
        try:
            decision = score(events, state)
        except Exception as exc:  # fail safe: an error is never a decision (invariant 4)
            return JSONResponse({"error": f"scoring failed: {type(exc).__name__}"}, 503)
        decision["scoring_latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
        return decision

    @app.post("/observe")
    async def observe_visit():
        # The after-session updaters and the store they write are PLAN 2.6: not built yet.
        return JSONResponse({"observed": False, "reason": "state store not built"}, 202)

    return app
