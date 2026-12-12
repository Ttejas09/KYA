"""Near-identical sessions: a visit's shape, its MinHash, and the index of recent visits (p.19).

A script run a hundred times leaves a hundred visits of the same shape: the same pages in the same
order at the same rhythm. People doing the same task don't: their pauses differ. So each visit's
shape is cut into overlapping runs of three events ("shingles"), each event written as its type,
its page and a coarse gap since the one before (a run of keystrokes is one step: how many, and how
fast). Two visits share most shingles only if they nearly copy each other; MinHash (datasketch)
estimates that share (Jaccard) from 64 numbers per visit, and banding (16 bands of 4 numbers)
finds the candidates without comparing every pair.

Store item 8 layout (contracts/STATE_STORE.md), written by jobs/memory_update when a visit ends:
- key "visit:<session id>", field "minhash": set, the visit's 64 MinHash values;
- key "band:<n>:<hash of band n>", field "visits": include "<end ms>|<session id>".
The engine computes the visit it is deciding the same way and counts, as of its own moment, the
visits that ended in the last day with an estimated Jaccard of 0.8 or more
(`NEAR_DUPLICATE_SESSIONS`: "This session is nearly identical to N other recent sessions").
"""

from __future__ import annotations

import hashlib
import statistics
from typing import Any

from datasketch import MinHash

from common.contracts import event_types
from common.state_store import StateView, Write

BASE_TYPES = event_types("base")
NUM_PERM, BANDS, ROWS = 64, 16, 4  # a pair at Jaccard 0.8 is a candidate 99.98% of the time
SHINGLE = 3
MAX_SHINGLES = 1_000  # the opening thousand: enough to tell a copy, bounded cost (p.21)
NEAR_COPY_JACCARD = 0.8
WINDOW_MS = 24 * 3_600_000  # "other recent sessions": the last day
GAP_BINS_MS = (100, 400, 1_500, 6_000, 30_000)  # coarse: a script's rhythm, not its noise
MINHASH = "minhash"
VISITS = "visits"
_TEMPLATE = MinHash(num_perm=NUM_PERM, seed=1)  # its permutations, made once (not per request)


def _bin(gap_ms: float) -> int:
    return sum(gap_ms >= b for b in GAP_BINS_MS)


def visit_shingles(events: list[dict[str, Any]]) -> list[str]:
    """The visit's shape as shingles, in order (base events only, so base logs work too)."""
    base = sorted(
        (e for e in events if e.get("event_type") in BASE_TYPES), key=lambda e: e["timestamp_ms"]
    )
    tokens, last, i = [], None, 0
    while i < len(base):
        e, page = base[i], base[i].get("page")
        gap = _bin(e["timestamp_ms"] - last) if last is not None else 0
        j = i + 1
        if e["event_type"] == "keystroke":
            while (
                j < len(base)
                and base[j]["event_type"] == "keystroke"
                and base[j].get("page") == page
            ):
                j += 1
            times = [k["timestamp_ms"] for k in base[i:j]]
            pace = (
                statistics.median([b - a for a, b in zip(times, times[1:], strict=False)])
                if j - i > 1
                else 0
            )
            tokens.append(f"keys|{page}|{gap}|{(j - i).bit_length()}|{_bin(pace)}")
        else:
            tokens.append(f"{e['event_type']}|{page}|{gap}")
        last, i = base[j - 1]["timestamp_ms"], j
    runs = ["/".join(tokens[n : n + SHINGLE]) for n in range(len(tokens) - SHINGLE + 1)]
    return list(dict.fromkeys(runs))[:MAX_SHINGLES]


def visit_minhash(events: list[dict[str, Any]]) -> tuple[int, ...] | None:
    """The visit's 64 MinHash values; None if it is too short to have a shape."""
    shingles = visit_shingles(events)
    if not shingles:
        return None
    sketch = MinHash(
        num_perm=NUM_PERM, seed=1, permutations=_TEMPLATE.permutations, scheme=_TEMPLATE.scheme
    )
    sketch.update_batch([s.encode("utf-8") for s in shingles])
    return tuple(int(v) for v in sketch.hashvalues)


def band_keys(values: tuple[int, ...]) -> list[str]:
    out = []
    for band in range(BANDS):
        part = ",".join(str(v) for v in values[band * ROWS : (band + 1) * ROWS])
        out.append(f"band:{band}:{hashlib.blake2b(part.encode(), digest_size=8).hexdigest()}")
    return out


def similarity(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    """MinHash's estimate of the two visits' Jaccard: the share of equal values."""
    return sum(x == y for x, y in zip(a, b, strict=True)) / NUM_PERM


def near_copy_writes(session_id: str, end_ms: int, values: tuple[int, ...]) -> list[Write]:
    """The visit into the index, at its end."""
    out = [Write(end_ms, "memory", f"visit:{session_id}", MINHASH, "set", list(values), session_id)]
    entry = f"{end_ms}|{session_id}"
    out += [
        Write(end_ms, "memory", key, VISITS, "include", entry, session_id)
        for key in band_keys(values)
    ]
    return out


def near_copies(view: StateView, values: tuple[int, ...], session_id: str | None = None) -> int:
    """How many other visits that ended in the last day this one nearly copies, as of the view."""
    since, candidates = view.as_of_ms - WINDOW_MS, set()
    for key in band_keys(values):
        for entry in view.field("memory", key, VISITS, ()):
            ended, other = entry.split("|", 1)
            if int(ended) >= since and other != session_id:
                candidates.add(other)
    return sum(
        similarity(values, tuple(view.field("memory", f"visit:{other}", MINHASH)))
        >= NEAR_COPY_JACCARD
        for other in candidates
    )
