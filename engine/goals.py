"""Goal drift: which task does the navigation look like, and is it the mandate's? (design p.17,
PLAN 3.7).

How it works:
1. **States.** A visit becomes a short list of states: the section of each page viewed
   (`/bills/confirm` -> `/bills`), plus `+payee` when a payee is added (a POST to a payees
   path). Repeats in a row collapse into one, so an agent re-reading a page doesn't count twice.
   The payment itself is not a state: the goal must come from how the visit got there.
2. **One first-order Markov model per goal** (pay a bill, buy from a merchant, pay a saved
   payee, add a payee then transfer, check the balance, and pay a payment request, which the
   mandate's `payment_request` purpose needs). Each holds P(next state | state), learned from
   legitimate train sessions only (training/goals.py), with add-half smoothing so an unseen
   move is unlikely, never impossible.
3. **The estimate.** The goal whose model makes the visit's states most likely (equal priors).
4. **Against the mandate.** Each purpose allows some goals (`transfer`: a saved payee or a new
   one). If a goal the purpose doesn't allow beats every allowed one by the margin chosen on
   validation: `GOAL_DRIFT`; if an allowed goal beats every other one by that margin:
   `GOAL_CONSISTENT`. Between the two, nothing: a route that fits several goals about equally
   (a visit that starts mid-way, an unseen page) is not evidence either way.
5. **Loaded once, hash-checked.** models/goals/model.json is read at import. No file: no goal
   evidence at all (never "consistent", invariant 3). A file whose hash doesn't match: every
   use raises, so the allegiance lane is marked degraded rather than trusting it.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "goals" / "model.json"
START, OTHER = "<start>", "<other>"
GOALS = {  # goal -> how a reason says it
    "pay_bill": "pay a bill",
    "merchant_purchase": "buy from a merchant",
    "pay_saved_payee": "pay a saved payee",
    "add_payee_transfer": "add a payee, then transfer",
    "check_balance": "check the balance",
    "pay_request": "pay a payment request",
}
PURPOSE_GOALS = {  # the mandate's purpose_code (MANDATE.md) -> the goals it authorises
    "utility_bill": {"pay_bill"},
    "merchant_purchase": {"merchant_purchase"},
    "transfer": {"pay_saved_payee", "add_payee_transfer"},
    "payment_request": {"pay_request"},
}
MIN_STATES = 2  # one page says nothing about a route
FAR_MORE = math.log(10)  # "far more consistent": ten times as likely, or more


class GoalModelBroken(RuntimeError):
    """models/goals/ exists but can't be trusted: the allegiance lane is degraded."""


@dataclass(frozen=True)
class GoalModel:
    states: tuple[str, ...]  # every known state, START and OTHER included
    log_p: dict[str, dict[str, dict[str, float]]]  # goal -> from -> to -> log P
    drift_margin: float  # log-likelihood margin for GOAL_DRIFT, chosen on validation
    version: str
    fingerprint: str


def page_section(page: object) -> str | None:
    if not isinstance(page, str) or not page.startswith("/"):
        return None
    head = page.split("?", 1)[0].strip("/").split("/", 1)[0]
    return "/" + head


def goal_states(events: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """(state, event_id) in order, repeats collapsed; the first event of a run is kept."""
    out: list[tuple[str, str]] = []
    for e in events:
        state = None
        if e.get("event_type") == "page_view":
            state = page_section(e.get("page"))
        elif e.get("event_type") == "api_call":
            call = e.get("api_call") or {}
            path = str(call.get("path") or "")
            if call.get("method") == "POST" and "payees" in path.strip("/").split("/"):
                state = "+payee"
        if state is not None and (not out or out[-1][0] != state):
            out.append((state, e["event_id"]))
    return out


def content_hash(meta: dict[str, Any]) -> str:
    body = {k: v for k, v in meta.items() if k != "sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()


def model_from(meta: dict[str, Any]) -> GoalModel:
    if meta.get("sha256") != content_hash(meta):
        raise GoalModelBroken("models/goals/model.json doesn't match its hash")
    states = tuple(meta["states"])
    log_p = meta["log_p"]
    if set(log_p) != set(GOALS) or START not in states or OTHER not in states:
        raise GoalModelBroken("models/goals/model.json names other goals or states")
    for rows in log_p.values():
        for row in rows.values():
            if not all(isinstance(v, float) and math.isfinite(v) and v <= 0 for v in row.values()):
                raise GoalModelBroken("a transition log-probability is not a finite log P")
    margin = float(meta["drift_margin"])
    if not (math.isfinite(margin) and margin >= 0):
        raise GoalModelBroken("drift_margin must be a finite, non-negative number")
    return GoalModel(states, log_p, margin, meta["model_version"], meta["sha256"][:12])


def _load_once() -> tuple[GoalModel | None, str | None]:
    if not MODEL_PATH.is_file():
        return None, None
    try:
        return model_from(json.loads(MODEL_PATH.read_text(encoding="utf-8"))), None
    except (GoalModelBroken, OSError, ValueError, KeyError, TypeError) as error:
        return None, str(error)


GOAL_MODEL, _LOAD_ERROR = _load_once()


def current_model() -> GoalModel | None:
    """The loaded model, None if none was trained; raises if the file on disk is broken."""
    if _LOAD_ERROR is not None:
        raise GoalModelBroken(_LOAD_ERROR)
    return GOAL_MODEL


def log_likelihoods(model: GoalModel, states: list[str]) -> dict[str, float]:
    """log P(states | goal) for every goal, from the start state."""
    known = set(model.states)
    out = {}
    for goal, rows in model.log_p.items():
        total, prev = 0.0, START
        for state in states:
            state = state if state in known else OTHER
            total += rows[prev][state]
            prev = state
        out[goal] = total
    return out


def running_goals(model: GoalModel, states: list[str]) -> list[str]:
    """The best goal after each state: the goal estimate as the visit unfolds (for 3.8)."""
    known = set(model.states)
    totals = dict.fromkeys(model.log_p, 0.0)
    prev, out = START, []
    for state in states:
        state = state if state in known else OTHER
        for goal in totals:
            totals[goal] += model.log_p[goal][prev][state]
        prev = state
        out.append(max(totals, key=lambda g: (totals[g], g)))
    return out


@dataclass(frozen=True)
class GoalReading:
    goal: str  # the most likely goal
    verdict: str  # "consistent", "drift" or "unclear"
    margin: float  # the best other goal's log-likelihood minus the best allowed goal's


def read_goal(model: GoalModel, states: list[str], purpose: str) -> GoalReading | None:
    """The goal estimate against one purpose; None when there's nothing to compare."""
    allowed = PURPOSE_GOALS.get(purpose)
    if allowed is None or len(states) < MIN_STATES:
        return None
    ll = log_likelihoods(model, states)
    best = max(ll, key=lambda g: (ll[g], g))
    margin = max(ll[g] for g in GOALS if g not in allowed) - max(ll[g] for g in allowed)
    if -margin >= model.drift_margin:  # an allowed goal is clearly likelier than any other
        return GoalReading(best, "consistent", margin)
    if margin >= model.drift_margin:
        return GoalReading(best, "drift", margin)
    return GoalReading(best, "unclear", margin)
