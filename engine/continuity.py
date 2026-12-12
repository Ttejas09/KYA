"""Behavioural continuity: does this agent behave like its own past? (design p.15, PLAN 3.16)

A stolen key signs exactly like the real agent, so the signature can't tell them apart. The way
the software *moves* can: its rhythm between events, how it reaches pages, whether it runs a
headless browser. Store item 10 keeps, per agent, each past visit's value of a few such features
(written by jobs/reputation_update when a visit ends, from `fingerprint` below, which the service
and the replays call so both sides measure the same way). At a decision the authenticity lane
compares this visit with that past: a feature is "out" when it falls well outside the range the
agent's past visits spanned (beyond the 10th-90th percentile band by one band-width, with a
floor so a perfectly regular agent isn't flagged for a tiny wobble). Three or more features out,
with at least five past visits to compare against, is `AGENT_BEHAVIOUR_CHANGED`.

Only behaviour is read (engine/actor_features.py base features, never identity fields: invariant
7), and only the agent's own earlier visits (the store holds nothing from this moment on).
"""

from __future__ import annotations

import math
from typing import Any

from engine.actor_features import base_events, environment, navigation, timing

MIN_PAST = 5  # fewer past visits than this can't say what "usual" is
FEATURES_OUT = 3  # how many features must move before the behaviour counts as changed
# The narrowest band each feature is given: below this, a difference is noise, not a new driver.
MIN_SPREAD = {
    "log_gap_median_ms": 0.3,  # about a factor of two in the typical gap
    "gap_cv": 0.5,
    "short_gap_share": 0.15,
    "long_pause_share": 0.15,
    "direct_jump_share": 0.25,
    "log_api_calls_per_min": 0.3,
    "automation_flag": 0.5,  # 0 or 1: any change is out
    "headless_user_agent": 0.5,
}
FEATURES = tuple(MIN_SPREAD)


def fingerprint(events: list[dict[str, Any]]) -> dict[str, float]:
    """This visit's continuity features (only those the log can support), rounded so a replay
    writes the same numbers on any machine."""
    base = base_events(events)
    if len(base) < 2:
        return {}
    raw = {**timing(base), **navigation(base), **environment(base)}
    gap, rate = raw["gap_median_ms"], raw["api_calls_per_min"]
    values = {
        "log_gap_median_ms": math.log10(1 + gap) if gap is not None else None,
        "log_api_calls_per_min": math.log10(1 + rate) if rate is not None else None,
        **{name: raw[name] for name in FEATURES if name in raw},
    }
    return {
        name: round(float(v), 4) for name, v in values.items() if v is not None and math.isfinite(v)
    }


def features_out(now: dict[str, float], past: dict[str, Any]) -> list[str]:
    """The features of this visit outside the band of the agent's past visits."""
    out = []
    for name in FEATURES:
        values = past.get(name)
        if name not in now or not values or len(values) < MIN_PAST:
            continue
        ordered = sorted(values)
        low = ordered[int(0.1 * (len(ordered) - 1))]
        high = ordered[math.ceil(0.9 * (len(ordered) - 1))]
        spread = max(high - low, MIN_SPREAD[name])
        if now[name] < low - spread or now[name] > high + spread:
            out.append(name)
    return out


def behaviour_changed(sessions: int, past: dict[str, Any], now: dict[str, float]) -> bool:
    return sessions >= MIN_PAST and len(features_out(now, past)) >= FEATURES_OUT
