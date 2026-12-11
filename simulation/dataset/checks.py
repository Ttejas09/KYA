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

Across sessions:
- every session of one attack card (attack and twin, both agent setups) sits in one split;
- every volunteer (in their own visits and in any run they drove), and every kept customer shared
  by volunteers, sits in one split.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from common.contracts import Event, label_problems, read_log, session_problems
from simulation.dataset.sources import DatasetSession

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
