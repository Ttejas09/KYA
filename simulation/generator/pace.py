"""A copy's new pace (PLAN 3.20): how much faster or slower it runs than its parent.

How it works:
1. **The actor's share of a gap.** Every gap between two events holds a little of the bank and
   the browser reacting (a page arriving after its request, an input event right after its key)
   and, beyond that, the actor's own time: reading, thinking, typing, waiting for a model. The
   first FLOOR_MS of each gap is taken as the machinery's and never changes; only the rest is
   the actor's and is rescaled. So a server's 3 ms reply stays 3 ms, and a person's 2 s pause
   before a click becomes 1.6 s or 2.6 s.
2. **A unit's pace** is the median actor share of its gaps (gaps of at most FLOOR_MS have none).
3. **The new pace leans toward a real actor like it:** a pace picked at random from the real
   train units of the same kind (people; a bot framework doing the same task; an agent framework
   on the same model). A copy is the same actor at another moment, not a different actor, so it
   moves only PACE_SHARE of the way there, in log terms: factor = (drawn / parent) ** 0.25, so a
   sibling twice as slow makes the copy 19% slower. Kept within FACTOR_RANGE. Each gap then gets
   its own small wobble (lognormal, NOISE_SIGMA), so a copy is never a stretched replay.
   Moving all the way (factor = drawn / parent) failed the realism check (AUC about 0.60 against
   a limit of 0.60): real actors' other habits go with their pace, and a transplanted pace
   breaks that link (docs/decisions/dataset-v1.md §6 lists every variant tried). A scripted
   bot's copy leans only BOT_PACE_SHARE (a tenth) of the way: a script's waits are fixed, so its
   real runs differ far less than people's or agents' do, and a quarter made bot copies
   recognisable (bots' own AUC 0.61).
4. Key and pointer durations (how long a key was held, the gap since the last key, the times
   inside a batch of mouse samples) are rescaled the same way, so they stay in step with the
   event times around them.

The event order never changes: every new gap is at least its machinery share, never negative.
"""

from __future__ import annotations

import math
import random
import statistics

FLOOR_MS = 30  # of every gap: the bank and the browser reacting, not the actor
NOISE_SIGMA = 0.05  # each gap's own wobble around the new pace (lognormal)
PACE_SHARE = 0.25  # how far, in log terms, a copy's pace moves toward the drawn real pace
BOT_PACE_SHARE = 0.1  # the same for a scripted bot's copy: a script's waits are fixed
FACTOR_RANGE = (0.5, 2.0)  # no copy runs more than twice as fast or twice as slow as its parent
MIN_GAPS = 3  # a pace needs at least this many gaps with an actor share


def actor_share(gap_ms: float) -> float:
    return max(0.0, gap_ms - FLOOR_MS)


def unit_pace(times: list[int]) -> float | None:
    """The median actor share of the gaps between these (sorted) moments, or None if too few."""
    shares = [
        actor_share(b - a) for a, b in zip(times, times[1:], strict=False) if b - a > FLOOR_MS
    ]
    return statistics.median(shares) if len(shares) >= MIN_GAPS else None


def pace_factor(
    parent_pace: float | None, pool: list[float], rng: random.Random, share: float = PACE_SHARE
) -> float:
    """How much to stretch the parent's actor time: `share` of the way (in log terms) toward a
    real pace from the pool."""
    if parent_pace is None or parent_pace <= 0 or not pool:
        return 1.0  # nothing to scale by: the copy keeps the parent's pace, with its wobble
    low, high = FACTOR_RANGE
    return min(high, max(low, (rng.choice(pool) / parent_pace) ** share))


def rescale(ms: float, factor: float, wobble: float = 1.0) -> float:
    """One gap or duration with its actor share stretched: machinery first, then the actor."""
    return min(ms, FLOOR_MS) + actor_share(ms) * factor * wobble


def wobble(rng: random.Random) -> float:
    return math.exp(rng.gauss(0.0, NOISE_SIGMA))


def retime(times: list[int], factor: float, rng: random.Random) -> list[int]:
    """New moments for sorted `times`, as offsets from the first (which becomes 0)."""
    out = [0]
    for before, after in zip(times, times[1:], strict=False):
        out.append(out[-1] + round(rescale(after - before, factor, wobble(rng))))
    return out
