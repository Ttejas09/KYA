"""Mixed sessions (design p.13, p.6; PLAN 3.4): did control change hands part-way through?

A session can start with a person (logging in) and end with an agent (paying), or the other
way round. How it works:
1. **A timing series.** Each browser or request event's gap to the one before it, as
   log10(gap ms + 1): people's gaps are long and uneven, scripts' short and even, agents' long
   but regular. Server-written events (the payment itself, signature checks) aren't behaviour
   and are skipped.
2. **Change points by binary segmentation** (the CUSUM statistic for a shift in the mean,
   computed in one vectorised pass with running sums, so it stays well under the lane's 10 ms
   budget): the split that most reduces the squared error is kept if the reduction beats a
   BIC-style penalty (PENALTY x variance x ln n), both sides hold at least MIN_EVENTS events
   and MIN_MS of time; then each side is tried again, at most MAX_CHANGES splits in all.
3. **Each segment is classed by the actor model on its own events.** A segment the model isn't
   confident about (top class below MIN_CONFIDENCE) joins the one before it, and neighbours of
   the same class merge: a change in rhythm alone (a person pausing to read) is not a change of
   driver. Only when segments still disagree is the session mixed.
4. **The session's class follows the labelling rule** (contracts/LABELS.md, design p.6): any
   non-human segment makes the session non-human; if a bot and an agent both appear, whoever
   holds the payment (the last segment, since the log is cut at the payment) wins.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

BEHAVIOUR_TYPES = frozenset(
    {"page_view", "api_call", "click", "keystroke", "form_submit", "mouse_move", "scroll"}
    | {"input_change"}
)
MIN_EVENTS = 10  # each side of a change needs enough events for the actor model to read
MIN_MS = 2_000  # and some time: a single burst of typing is not a new driver
MAX_CHANGES = 2
PENALTY = 1.0  # times variance x ln n (BIC-style); the class gate below does the rest
MIN_CONFIDENCE = 0.98  # a segment must be this sure of its class to count as a new driver
# Above this, one feature pass over the whole visit already overruns the actor lane's 10 ms
# budget, so the lane is degraded (at least a step-up) and a segment answer would be discarded:
# re-reading each part again would only push the decision towards the 100 ms hard limit.
MAX_EVENTS = 1_000


@dataclass(frozen=True)
class Segment:
    from_ms: int
    actor_class: str
    confidence: float


Classify = Callable[[list[dict[str, Any]]], tuple[str, float]]


def change_points(events: list[dict[str, Any]]) -> list[int]:
    """Indexes into `events` where a new segment starts (empty: one driver throughout)."""
    picked = [n for n, e in enumerate(events) if e.get("event_type") in BEHAVIOUR_TYPES]
    if len(picked) < 2 * MIN_EVENTS + 1:
        return []
    times = np.array([events[n]["timestamp_ms"] for n in picked], dtype=float)
    gaps = np.log10(np.maximum(np.diff(times), 0.0) + 1.0)  # gaps[i] ends at picked[i + 1]
    noise = float(gaps.var())
    if noise <= 0:
        return []
    threshold = PENALTY * noise * math.log(len(gaps))
    splits: list[int] = []
    pending = [(0, len(gaps))]
    while pending and len(splits) < MAX_CHANGES:
        lo, hi = pending.pop(0)
        cut = best_split(gaps, times, lo, hi, threshold)
        if cut is not None:
            splits.append(cut)
            pending += [(lo, cut), (cut, hi)]
    return sorted(picked[cut + 1] for cut in splits)


def best_split(
    gaps: np.ndarray, times: np.ndarray, lo: int, hi: int, threshold: float
) -> int | None:
    """The split of gaps[lo:hi] with the largest drop in squared error, if it beats the
    threshold and leaves MIN_EVENTS and MIN_MS on both sides."""
    n = hi - lo
    if n < 2 * MIN_EVENTS:
        return None
    sums = np.cumsum(gaps[lo:hi])
    k = np.arange(MIN_EVENTS, n - MIN_EVENTS + 1)
    left, right = sums[k - 1] / k, (sums[-1] - sums[k - 1]) / (n - k)
    gain = k * (n - k) / n * (left - right) ** 2  # the CUSUM statistic, squared
    # gaps[i] spans times[i]..times[i+1]: a cut at lo+k starts the new segment at times[lo+k].
    long_enough = (times[lo + k] - times[lo] >= MIN_MS) & (times[hi] - times[lo + k] >= MIN_MS)
    gain = np.where(long_enough, gain, 0.0)
    best = int(np.argmax(gain))
    return lo + int(k[best]) if gain[best] > threshold else None


def segments_of(events: list[dict[str, Any]], classify: Classify) -> list[Segment] | None:
    """The session's segments, or None if it had one driver throughout (or too few events, or
    too many to re-read within the budget: MAX_EVENTS)."""
    if len(events) > MAX_EVENTS:
        return None
    cuts = change_points(events)
    if not cuts:
        return None
    bounds = [0, *cuts, len(events)]
    merged: list[Segment] = []
    for start, end in zip(bounds[:-1], bounds[1:], strict=True):
        actor_class, confidence = classify(events[start:end])
        if merged and (confidence < MIN_CONFIDENCE or merged[-1].actor_class == actor_class):
            continue  # unsure, or the same driver: the earlier segment carries on
        merged.append(Segment(events[start]["timestamp_ms"], actor_class, confidence))
    if len(merged) < 2:
        return None
    if merged[0].confidence < MIN_CONFIDENCE:
        return None  # the first driver is unknown, so no change can be claimed
    return merged


def session_class(segments: list[Segment]) -> str:
    """The labelling rule (design p.6): any non-human segment makes the session non-human; with
    a bot and an agent both present, the payment's segment (the last non-human one) wins."""
    non_human = [s.actor_class for s in segments if s.actor_class != "human"]
    return non_human[-1] if non_human else "human"
