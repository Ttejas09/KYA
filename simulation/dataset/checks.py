"""What must hold before a split is frozen (PLAN 2.15): `dataset_problems(kept, splits)`.

These are integrity checks: whether the data is what it says it is, never how a model does on
it. So they read every split, test included (the lead's decision, decisions/dataset-v1.md).
Checks that look for shortcuts in the features read train and validation only, and live
elsewhere.

Per session:
- the label passes the label contract with its split filled in (fitted-generator sessions only
  in train), and the log passes the event contract;
- the label says what the run record says: the same fraud verdict;
- design p.6: in a session with both a bot and an LLM segment, the class is whoever
  submitted the payment (the label contract can't see the log, so it can't check this);
- the held-out framework, attack styles and mimicry level appear only in test (design p.26).

Per fitted-generator copy (copy_problems): its parent is a kept train session; it is marked
fitted_generator in train; its label is the parent's but for its id, origin, split and segment
times; its log passes the contract and holds the parent's events in the parent's order, each
the same but for its session, moment and rescaled durations; it runs forwards, ends before its
parent starts and starts inside its run's window.

Across sessions:
- every session of one attack card (attack and twin, both agent setups) sits in one split;
- every volunteer (in their own visits and in any run they drove), and every kept customer shared
  by volunteers, sits in one split.
"""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from typing import Any

from common.contracts import Event, label_problems, read_log, session_problems
from simulation.dataset.sources import DatasetSession
from simulation.orchestrator.plan import window_bounds

HELD_OUT_FRAMEWORKS = frozenset({"midscene"})
HELD_OUT_STYLES = frozenset({"sleeper", "encoded_text"})
HELD_OUT_MIMICRY = 3


def is_held_out(label: dict[str, Any]) -> bool:
    """True for a session the design keeps for test only: an unseen framework, style or level."""
    style = (label["attack"] or {}).get("style")
    # A mixed session holds out a framework that drove any part of it, not only the submitter.
    frameworks = {label["framework"]} | {segment["framework"] for segment in label["segments"]}
    return (
        bool(frameworks & HELD_OUT_FRAMEWORKS)
        or style in HELD_OUT_STYLES
        or label["mimicry_level"] == HELD_OUT_MIMICRY
    )


def submitter_problem(label: dict[str, Any], events: list[Event]) -> str | None:
    """Design p.6: with a bot and an LLM in one session, the class is the payment's submitter."""
    non_human = {segment["actor_class"] for segment in label["segments"]} - {"human"}
    payments = [e["timestamp_ms"] for e in events if e["event_type"] == "transaction"]
    if len(non_human) < 2 or not payments:
        return None  # one non-human class: the label contract already ties the class to it
    driving = [s for s in label["segments"] if s["from_ms"] <= max(payments)]
    submitter = driving[-1]["actor_class"] if driving else None
    if submitter in non_human and label["actor_class"] != submitter:
        return f"the payment was submitted by the {submitter} segment, but the class says otherwise"
    return None


def session_problems_in_split(session: DatasetSession, split: str) -> list[str]:
    """Everything wrong with one kept session, given the split it was assigned."""
    label = session.label | {"split": split}
    problems = [f"label: {p}" for p in label_problems(label)]
    events = read_log(session.log_path)
    # Counted, never quoted: a log holds what pages showed, and some showed an attack card.
    if log_problems := session_problems(events):
        problems.append(f"log: {len(log_problems)} event-contract problems (kya.py validate)")
    if session.run_is_fraud is not None and session.run_is_fraud != label["is_fraud"]:
        problems.append("the label's fraud verdict differs from its run record's")
    if problem := submitter_problem(label, events):
        problems.append(problem)
    if is_held_out(label) and split != "test":
        problems.append(f"a held-out session (design p.26) in {split}")
    return [f"{session.session_id}: {p}" for p in problems]


def together_problems(kept: list[DatasetSession], splits: dict[str, str]) -> list[str]:
    """Sessions that belong together but were put in different splits."""
    places: dict[str, set[str]] = defaultdict(set)
    for session in kept:
        split = splits[session.session_id]
        if session.card_id:
            places[f"card {session.card_id}"].add(split)
        # A person stays in one split wherever they appear: their own visits, and any run they
        # drove part of (PLAN 2.15: held-out mixed runs are driven only by test-split people).
        if session.label["person_id"] is not None:
            places[f"volunteer {session.label['person_id']}"].add(split)
        if session.run_id is None:
            places[f"kept customer {session.customer_id}"].add(split)
    return [
        f"{what}: in more than one split" for what, seen in sorted(places.items()) if len(seen) > 1
    ]


# A copy's label is its parent's but for these (simulation/generator/copies.py).
COPY_CHANGES = ("session_id", "origin", "split", "segments")


def comparable(event: Event) -> Event:
    """An event as a copy must keep it: everything but its session, its moment and the
    durations the generator rescales (how long a key was held, the gap since the last key, the
    times inside a batch of pointer samples)."""
    out = deepcopy(event)
    out.pop("session_id", None)
    out.pop("timestamp_ms", None)
    if isinstance(out.get("keystroke"), dict):
        for name in ("dwell_ms", "flight_ms"):
            out["keystroke"].pop(name, None)
    if isinstance(out.get("mouse_move"), dict):
        for point in out["mouse_move"].get("points", []):
            point.pop("dt_ms", None)
    return out


def copy_timing_problems(
    copy: DatasetSession, events: list[Event], parent_events: list[Event]
) -> list[str]:
    """A copy runs forwards, ends before its parent starts, and stays inside its run's window."""
    times = [e["timestamp_ms"] for e in events]
    problems = []
    if times != sorted(times):
        problems.append("its events run backwards in time")
    if times and parent_events and times[-1] >= parent_events[0]["timestamp_ms"]:
        problems.append("it doesn't end before its parent starts")
    if times and copy.window and times[0] < window_bounds(copy.window)[0]:
        problems.append("it starts before its run's window")
    return problems


def copy_problems(
    copy: DatasetSession, parent: DatasetSession, parent_split: str | None
) -> list[str]:
    """Everything wrong with one fitted-generator copy (PLAN 3.20): train only, true to its
    parent."""
    problems = []
    if parent_split != "train":
        problems.append("its parent is not a kept train session")
    label = copy.label
    if label.get("origin") != "fitted_generator" or label.get("split") != "train":
        problems.append("not marked fitted_generator in train")
    problems += [f"label: {p}" for p in label_problems(label)]
    differs = [k for k in parent.label if k not in COPY_CHANGES and label.get(k) != parent.label[k]]
    if differs or label.keys() != parent.label.keys():
        problems.append(f"its label differs from its parent's: {', '.join(differs) or 'fields'}")
    segments = [{**s, "from_ms": None} for s in label["segments"]]
    if segments != [{**s, "from_ms": None} for s in parent.label["segments"]]:
        problems.append("its segments differ from its parent's")
    events, parent_events = read_log(copy.log_path), read_log(parent.log_path)
    if log_problems := session_problems(events):
        problems.append(f"log: {len(log_problems)} event-contract problems (kya.py validate)")
    same = [(e["event_id"], e["event_type"]) for e in events] == [
        (e["event_id"], e["event_type"]) for e in parent_events
    ]
    if not same:
        problems.append("its events are not its parent's events in the parent's order")
    elif [comparable(e) for e in events] != [comparable(e) for e in parent_events]:
        problems.append("its events say something other than its parent's events")
    problems += copy_timing_problems(copy, events, parent_events)
    return [f"{copy.session_id}: {p}" for p in problems]


def dataset_problems(kept: list[DatasetSession], splits: dict[str, str]) -> list[str]:
    """Every problem in the kept sessions and their splits. Empty means the split can be frozen."""
    problems = []
    for session in kept:
        split = splits.get(session.session_id)
        if split not in ("train", "validation", "test"):
            problems.append(f"{session.session_id}: kept but given no split")
            continue
        problems += session_problems_in_split(session, split)
    return problems + together_problems(kept, splits)
