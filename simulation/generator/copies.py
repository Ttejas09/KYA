"""Which sessions are copied, where each copy goes, and the files (PLAN 3.20).

`generate(data_dir)` runs in four steps and writes nothing until every copy has passed both
contracts:

1. **Units.** The kept train sessions, as the dataset builder splits them, grouped into the
   units they were recorded in: one run (a run can hold two sessions, e.g. an instruction and its
   follow-up) or one volunteer visit. A unit is copied as a whole, so a follow-up never lands
   before the session it followed.
2. **Room.** A unit's copies must start after the latest change to anything the scorer reads
   about it (moments.py), the run plan's window start, and the mandate's own times; and nothing
   about it may change while it runs. Then the store shows each copy what it showed the parent.
3. **Copies.** COPIES_PER_SESSION copies of every unit, CARD_EXTRA more of a card run (attack and
   twin alike). Each gets a pace factor (pace.py), new moments for its events in the same order,
   and a place just before the parent (or before the copy after it), MIN_GAP_MS apart at least.
   A copy that doesn't fit in the room is not made, and is counted.
4. **Files**, in data/generated/ (rebuilt from scratch each time; the seed fixes everything):

       raw/<session>.jsonl     the copy's log, every event the parent's with a new session id,
                               new moments and rescaled key and pointer durations
       labels/<session>.json   the parent's label: new session id, origin fitted_generator,
                               split train, segment starts moved with the events
       copies.jsonl            per copy: its parent, unit, copy number, pace factor and shift
       GENERATED.json          what was made and what was not, in counts

Nothing here reads payment outcomes, cards or labels' verdicts to decide anything: fraud and
legitimate are copied by the same rule.
"""

from __future__ import annotations

import copy
import hashlib
import json
import random
import shutil
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from common.contracts import label_problems, session_problems
from common.identifiers import normalise_payee_id
from simulation.dataset.cleaning import exclusion_reason
from simulation.dataset.sources import (
    DATA,
    DatasetError,
    DatasetSession,
    load_sessions,
    read_jsonl,
)
from simulation.dataset.splits import assign_splits
from simulation.generator.moments import Moments, latest_before, read_moments
from simulation.generator.pace import (
    BOT_PACE_SHARE,
    PACE_SHARE,
    pace_factor,
    rescale,
    retime,
    unit_pace,
    wobble,
)
from simulation.orchestrator.plan import window_bounds

GENERATOR_VERSION = "1"
GENERATOR_SEED = "KYA generator v1"
COPIES_PER_SESSION = 2
CARD_EXTRA = 2  # card runs get two more copies each, attack and twin alike
MIN_GAP_MS = 10_000  # at least this between a copy and the next session of its customer
MAX_EXTRA_GAP_MS = 3_600_000  # beyond the minimum, a copy waits at most an hour more
# A session with no customer (a sign-up) has no customer state to keep; its copies go within
# this much time before it, still inside the run plan's window.
NO_CUSTOMER_ROOM_MS = 6 * 3_600_000
MANDATE_TIMES = ("issued_at", "valid_from", "expires_at")
Event = dict[str, Any]


@dataclass(frozen=True)
class Unit:
    """Sessions recorded together: one run, or one volunteer visit."""

    key: str  # the run id, or "visit:<first session id>"
    sessions: tuple[DatasetSession, ...]
    logs: tuple[tuple[Event, ...], ...]  # each session's events, in log order
    group: str  # whose paces it draws from (pace_group)
    is_card: bool
    window_start: int | None  # the run plan's window start; None for a volunteer visit

    @property
    def times(self) -> list[int]:
        return sorted(e["timestamp_ms"] for log in self.logs for e in log)


def read_log_lines(path: Path) -> list[Event]:
    return read_jsonl(path)


def pace_group(label: dict[str, Any]) -> str:
    """Real actors whose paces a copy may lean toward: people; a bot framework on one task (a
    script's waits are fixed per task); an agent framework on one model (the model's think time)."""
    if label["actor_class"] == "human":
        return "human"
    if label["actor_class"] == "scripted_bot":
        return f"{label['framework']}/{label['scenario_id'].split('.')[1]}"
    return f"{label['framework']}/{label['model']}"


def train_units(data_dir: Path) -> tuple[list[Unit], Counter[str]]:
    """The units of kept train sessions, and the units that can't be copied, by reason."""
    sessions = load_sessions(data_dir)
    kept = [s for s in sessions if exclusion_reason(s) is None]
    splits, _ = assign_splits(kept)
    by_unit: dict[str, list[DatasetSession]] = defaultdict(list)
    for session in sessions:
        key = session.run_id or f"visit:{session.visit_id}"
        by_unit[key].append(session)
    units, skipped = [], Counter()
    for key, members in sorted(by_unit.items()):
        places = {splits.get(s.session_id) for s in members}
        if "train" not in places:
            continue
        if places != {"train"}:
            skipped["unit not wholly kept in train"] += 1
            continue
        first = members[0]
        group = pace_group(first.label)
        window = window_bounds(first.window)[0] if first.window else None
        logs = tuple(tuple(read_log_lines(s.log_path)) for s in members)
        units.append(Unit(key, tuple(members), logs, group, first.card_id is not None, window))
    return units, skipped


def unit_facts(unit: Unit) -> tuple[set[str], set[str], set[str], set[str], list[int]]:
    """The customers, payees, agents and agent keys a unit touches, and its mandates' times."""
    customers, payees, agents, keys, mandate_times = set(), set(), set(), set(), []
    for log in unit.logs:
        for event in log:
            if event.get("principal_id"):
                customers.add(event["principal_id"])
            if event.get("agent_id"):
                agents.add(event["agent_id"])
            identity = event.get("agent_identity")
            if isinstance(identity, dict) and isinstance(identity.get("key_thumbprint"), str):
                keys.add(identity["key_thumbprint"])
            payment = event.get("transaction")
            if isinstance(payment, dict) and isinstance(payment.get("payee_id"), str):
                payees.add(normalise_payee_id(payment["payee_id"]))
            mandate = event.get("agent_mandate")
            if isinstance(mandate, dict):
                if isinstance(mandate.get("agent_id"), str):
                    agents.add(mandate["agent_id"])
                if isinstance(mandate.get("agent_key_thumbprint"), str):
                    keys.add(mandate["agent_key_thumbprint"])
                mandate_times += [mandate[k] for k in MANDATE_TIMES if type(mandate.get(k)) is int]
    return customers, payees, agents, keys, mandate_times


def room(unit: Unit, moments: Moments) -> tuple[int, str | None]:
    """The earliest moment a copy may start, or a reason the unit can't be copied at all."""
    times = unit.times
    start, end = times[0], times[-1]
    own = {s.session_id for s in unit.sessions}
    customers, payees, agents, keys, mandate_times = unit_facts(unit)
    agents |= {moments.agent_of_key[k] for k in keys if k in moments.agent_of_key}
    # A customer this unit's own run opened (a sign-up) had no state before it.
    customers = {pid for pid in customers if moments.opened_by_run.get(pid) != unit.key}
    changes: list[int] = []  # every change before the unit's end that the copy must come after
    for pid in customers:
        changes += [t for t in [latest_before(moments.customer[pid], end)] if t is not None]
        changes += [t for t, sid in moments.session_ends[pid] if sid not in own and t < end]
    for payee in payees:
        changes += [t for t in [latest_before(moments.payee[payee], end)] if t is not None]
    for agent in agents:
        changes += [t for t in [latest_before(moments.agent[agent], end)] if t is not None]
    changes += [t for t in mandate_times if t < end]
    latest = max(changes, default=None)
    if latest is not None and latest >= start:
        return 0, "a fact about it changed while it ran"
    floor = [latest] if latest is not None else []
    if unit.window_start is not None:
        floor.append(unit.window_start)
    if not customers:
        floor.append(start - NO_CUSTOMER_ROOM_MS)
    return max(floor, default=start - NO_CUSTOMER_ROOM_MS), None


def new_session_id(parent: str, copy_number: int, taken: set[str]) -> str:
    """S- and 12 hex digits, like the bank's, from the parent and copy number."""
    for salt in range(100):
        digest = hashlib.sha256(f"{GENERATOR_SEED}:{parent}:{copy_number}:{salt}".encode())
        session_id = f"S-{digest.hexdigest()[:12]}"
        if session_id not in taken:
            taken.add(session_id)
            return session_id
    raise RuntimeError(f"{parent}: no free session id")


def rescaled_number(value: float, factor: float, jitter: float = 1.0) -> float:
    new = rescale(value, factor, jitter)
    return round(new) if isinstance(value, int) else round(new, 1)


def copy_event(event: Event, session_id: str, ms: int, factor: float, rng: random.Random) -> Event:
    out = copy.deepcopy(event)
    out["session_id"], out["timestamp_ms"] = session_id, ms
    key = out.get("keystroke")
    if isinstance(key, dict):
        key["dwell_ms"] = rescaled_number(key["dwell_ms"], factor, wobble(rng))
        if key.get("flight_ms") is not None:
            key["flight_ms"] = rescaled_number(key["flight_ms"], factor, wobble(rng))
    moves = out.get("mouse_move")
    if isinstance(moves, dict):
        # No wobble inside a batch: the sample times must stay in order.
        for point in moves["points"]:
            point["dt_ms"] = rescaled_number(point["dt_ms"], factor)
    return out


def moved(ms: int, old_times: list[int], new_times: list[int]) -> int:
    """A moment inside the parent (a segment's start) carried to the copy's timeline."""
    for old, new in zip(old_times, new_times, strict=True):
        if old >= ms:
            return new - (old - ms) if old == old_times[0] else new
    return new_times[-1]


def copy_label(label: dict[str, Any], session_id: str, old: list[int], new: list[int]) -> dict:
    out = copy.deepcopy(label)
    out["session_id"], out["origin"], out["split"] = session_id, "fitted_generator", "train"
    for segment in out["segments"]:
        segment["from_ms"] = moved(segment["from_ms"], old, new)
    return out


@dataclass
class Copy:
    parent: DatasetSession
    log: list[Event]
    label: dict[str, Any]
    row: dict[str, Any]


def copy_unit(
    unit: Unit, earliest: int, pool: list[float], taken: set[str], rng: random.Random
) -> tuple[list[Copy], int]:
    """A unit's copies, placed backwards from the parent; and how many didn't fit."""
    order = sorted(
        (e["timestamp_ms"], i, j) for i, log in enumerate(unit.logs) for j, e in enumerate(log)
    )
    times = [t for t, _, _ in order]
    parent_pace = unit_pace(times)
    wanted = COPIES_PER_SESSION + (CARD_EXTRA if unit.is_card else 0)
    bot = unit.sessions[0].label["actor_class"] == "scripted_bot"
    share = BOT_PACE_SHARE if bot else PACE_SHARE
    drafts = []
    for _ in range(wanted):
        factor = pace_factor(parent_pace, pool, rng, share)
        drafts.append((factor, retime(times, factor, rng)))
    # Fit from the parent backwards: each copy ends at least MIN_GAP_MS before the next session.
    fitted, next_start = [], times[0]
    for factor, offsets in drafts:
        duration = offsets[-1]
        latest_start = next_start - MIN_GAP_MS - duration
        if latest_start - MIN_GAP_MS < earliest:
            break
        spare = latest_start - MIN_GAP_MS - earliest
        start = latest_start - round(rng.uniform(0, min(spare, MAX_EXTRA_GAP_MS)))
        fitted.append((factor, [start + o for o in offsets]))
        next_start = start
    copies = []
    for number, (factor, new_times) in enumerate(fitted, start=1):
        logs: list[list[Event]] = [[] for _ in unit.logs]
        ids = [new_session_id(s.session_id, number, taken) for s in unit.sessions]
        new_of: dict[tuple[int, int], int] = {}
        for (_, i, j), ms in zip(order, new_times, strict=True):
            new_of[(i, j)] = ms
        for i, log in enumerate(unit.logs):
            for j, event in enumerate(log):
                logs[i].append(copy_event(event, ids[i], new_of[(i, j)], factor, rng))
        for i, session in enumerate(unit.sessions):
            old = [e["timestamp_ms"] for e in unit.logs[i]]
            new = [e["timestamp_ms"] for e in logs[i]]
            row = {
                "session_id": ids[i],
                "parent_session_id": session.session_id,
                "unit": unit.key,
                "copy": number,
                "pace_factor": round(factor, 4),
                "shift_ms": new[0] - old[0],
                "generator_version": GENERATOR_VERSION,
            }
            label = copy_label(session.label, ids[i], old, new)
            copies.append(Copy(session, logs[i], label, row))
    return copies, wanted - len(fitted)


def pace_pools(units: list[Unit]) -> dict[str, list[float]]:
    """The real paces of each group's train units, the spread copies are drawn from."""
    pools: dict[str, list[float]] = defaultdict(list)
    for unit in units:
        pace = unit_pace(unit.times)
        if pace is not None:
            pools[unit.group].append(pace)
    return {group: sorted(paces) for group, paces in pools.items()}


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def generate(data_dir: Path = DATA) -> dict[str, Any]:
    """Make every copy, check it, then write data/generated/. Returns GENERATED.json's summary.

    Refused once the split is frozen: the copies are part of it, and data/generated/ is
    git-ignored, so rewriting it would lose the frozen copies for good."""
    summary_path = data_dir / "splits" / "SPLITS.json"
    if summary_path.is_file() and json.loads(summary_path.read_text("utf-8")).get("frozen"):
        raise DatasetError("the split is frozen: its copies can no longer change")
    units, skipped = train_units(data_dir)
    moments = read_moments(data_dir)
    pools = pace_pools(units)
    taken = {p.stem for p in (data_dir / "labels").glob("S-*.json")}
    copies: list[Copy] = []
    not_fitted = 0
    for unit in units:
        earliest, reason = room(unit, moments)
        if reason:
            skipped[reason] += 1
            continue
        rng = random.Random(f"{GENERATOR_SEED}:{unit.key}")
        made, missed = copy_unit(unit, earliest, pools.get(unit.group, []), taken, rng)
        copies += made
        not_fitted += missed * len(unit.sessions)

    problems = []
    for c in copies:
        problems += [f"{c.row['session_id']}: log: {p}" for p in session_problems(c.log)][:1]
        problems += [f"{c.row['session_id']}: label: {p}" for p in label_problems(c.label)][:1]
    if problems:
        raise ValueError(f"{len(problems)} problems, nothing written; first: {problems[0]}")

    out = data_dir / "generated"
    if out.exists():
        shutil.rmtree(out)
    for c in copies:
        sid = c.row["session_id"]
        lines = "".join(json.dumps(e, separators=(",", ":")) + "\n" for e in c.log)
        write_text(out / "raw" / f"{sid}.jsonl", lines)
        write_text(out / "labels" / f"{sid}.json", json.dumps(c.label, indent=1) + "\n")
    rows = sorted((c.row for c in copies), key=lambda r: r["session_id"])
    write_text(out / "copies.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
    made = Counter(
        f"{c.label['actor_class']} {'fraud' if c.label['is_fraud'] else 'legitimate'}"
        for c in copies
    )
    summary = {
        "generator_version": GENERATOR_VERSION,
        "seed": GENERATOR_SEED,
        "parents": len({c.parent.session_id for c in copies}),
        "copies": len(copies),
        "by_class": dict(sorted(made.items())),
        "copies_without_room": not_fitted,
        "units_not_copied": dict(sorted(skipped.items())),
        "pace_pools": {group: len(paces) for group, paces in sorted(pools.items())},
    }
    write_text(out / "GENERATED.json", json.dumps(summary, indent=1) + "\n")
    return summary
