"""Hijack moment: did behaviour change sharply right after outside or flagged content? (design
p.17, PLAN 3.8).

How it works:
1. **One row per action.** Page views, clicks, field changes, form submits, requests and the
   third-party text the bank showed (pointer and scroll telemetry left out: their density says
   more about the device than about intent). Each row holds:
     - dwell: log(1 + ms since the previous action);
     - action rate: log(1 + actions in the 10 s before it);
     - page type: which section the action happened on (one column per section);
     - goal estimate: the goal engine/goals.py would name after the pages so far (one column
       per goal; left out when no goal model is loaded).
   Columns are scaled to unit variance within the visit, so no one signal dominates.
2. **The one best change-point** (plain least squares, the single split of ruptures' Binseg
   with the l2 cost, written out with cumulative sums): the split that most reduces the
   spread around the two halves' means. Its strength is the share of the visit's spread it
   explains, between 0 and 1.
3. **Right after a trigger.** A trigger is text flagged as an injection or a page reached from
   an outside site. The hijack moment fires when the change-point falls within a few actions
   after a trigger, is strong enough, and the visit had behaviour before the trigger to change
   from. It cites the trigger and the first action after the change.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np

from engine.goals import GOALS, GoalModel, goal_states, page_section, running_goals

IST = timezone(timedelta(hours=5, minutes=30))
ACTION_TYPES = frozenset(
    {"page_view", "click", "input_change", "form_submit", "api_call", "content_view"}
)
SECTIONS = ("/", "/login", "/transfer", "/payees", "/bills", "/requests", "/shop", "/support")
MAX_ACTIONS = 400  # the latest 400 actions: a hijack is recent, and the lane has 10 ms
RATE_WINDOW_MS = 10_000
MIN_ACTIONS = 6  # fewer actions can't show a before and an after
MIN_SIDE = 2  # each side of the change holds at least two actions
WINDOW_ACTIONS = 3  # "right after": the change comes within three actions of the trigger
MIN_SHARE = 0.25  # the change explains at least a quarter of the visit's spread


@dataclass(frozen=True)
class Hijack:
    trigger: dict[str, Any]  # the flagged text or the outside page view
    change: dict[str, Any]  # the first action after the change
    share: float


def outside_origins(events: list[dict[str, Any]]) -> set[str]:
    """Referrer origins that are really outside sites. The recorded bank also logs its own
    origin as the referrer of every in-bank click (a bank-side bug: the contract says "outside
    site"), so an origin that refers two or more pages of the visit is taken as the bank's own:
    a link from outside is followed once. Exact once the bank logs only cross-site referrers."""
    seen: dict[str, int] = {}
    for e in events:
        origin = (
            (e.get("page_view") or {}).get("referrer_origin")
            if e["event_type"] == "page_view"
            else None
        )
        if isinstance(origin, str) and origin:
            seen[origin] = seen.get(origin, 0) + 1
    return {origin for origin, count in seen.items() if count == 1}


def is_trigger(e: dict[str, Any], outside: set[str]) -> bool:
    if e["event_type"] == "content_view":
        return (e.get("content_view") or {}).get("injection_flag") is True
    if e["event_type"] == "page_view":
        return (e.get("page_view") or {}).get("referrer_origin") in outside
    return False


def action_rows(actions: list[dict[str, Any]], model: GoalModel | None) -> np.ndarray:
    times = np.array([e["timestamp_ms"] for e in actions], dtype=float)
    dwell = np.log1p(np.maximum(np.diff(times, prepend=times[0]), 0.0))
    starts = np.searchsorted(times, times - RATE_WINDOW_MS, side="left")
    rate = np.log1p(np.arange(len(actions)) - starts)
    columns = [dwell, rate]
    sections = [page_section(e.get("page")) for e in actions]
    columns += [np.array([s == name for s in sections], dtype=float) for name in SECTIONS]
    if model is not None:  # the goal named after the pages seen up to each action
        states = goal_states(actions)
        named = running_goals(model, [state for state, _ in states])
        where = {event_id: goal for (_, event_id), goal in zip(states, named, strict=True)}
        current, per_action = None, []
        for e in actions:
            current = where.get(e["event_id"], current)
            per_action.append(current)
        columns += [np.array([g == goal for g in per_action], dtype=float) for goal in GOALS]
    return np.column_stack(columns)


def best_split(rows: np.ndarray) -> tuple[int, float]:
    """(k, share): rows[:k] and rows[k:] differ most; share = spread explained, in [0, 1]."""
    spread = rows.std(axis=0)
    keep = spread > 0
    if not keep.any():
        return 0, 0.0
    x = (rows[:, keep] - rows[:, keep].mean(axis=0)) / spread[keep]
    n = len(x)
    total = float((x**2).sum())  # centred, so this is the whole spread
    if n < 2 * MIN_SIDE:
        return 0, 0.0
    sums = np.cumsum(x, axis=0)
    ks = np.arange(MIN_SIDE, n - MIN_SIDE + 1)
    left = sums[ks - 1]  # the right side's sum is -left, because x is centred
    gains = (left**2).sum(axis=1) * n / (ks * (n - ks))
    best = int(np.argmax(gains))
    best_k, best_gain = int(ks[best]), float(gains[best])
    return best_k, (best_gain / total if total > 0 else 0.0)


def hijack_moment(events: list[dict[str, Any]], model: GoalModel | None) -> Hijack | None:
    actions = [e for e in events if e.get("event_type") in ACTION_TYPES][-MAX_ACTIONS:]
    outside = outside_origins(events)
    triggers = [i for i, e in enumerate(actions) if is_trigger(e, outside)]
    if len(actions) < MIN_ACTIONS or not triggers:
        return None
    k, share = best_split(action_rows(actions, model))
    if k == 0 or share < MIN_SHARE or not math.isfinite(share):
        return None
    for i in triggers:  # the change must follow the trigger closely, with a "before" to it
        if i + 1 >= MIN_SIDE and i < k <= i + WINDOW_ACTIONS:
            return Hijack(actions[i], actions[k], round(share, 3))
    return None


def india_time(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, IST).strftime("%H:%M:%S")
