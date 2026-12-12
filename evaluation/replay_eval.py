"""The evaluation replay (PLAN 4.5–4.7): every kept session through one store in time order,
exactly as training/replay.py does, with each decision of the evaluated split recorded together
with what the studies need: the full decision, the frozen rule baseline, the ablation ladder and
the schema-stress variants, all on the same view.

Splits: development runs evaluate `validation` (replaying train + validation). The test split
is replayed only after the freeze (PLAN 4.5): `evaluation/FREEZE.json` must exist, written by
`python kya.py eval freeze`. Memory replays from observed events in time order, never labels.
"""

from __future__ import annotations

import dataclasses
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from common import state_items as si
from common.contracts import to_base
from common.identifiers import normalise_payee_id
from common.state_store import FutureWriteError, Write, rebuild
from engine.score import decide, ledger_of
from evaluation.baselines.rule_based import decide_rule_baseline
from jobs.mandate_counters import decided_writes
from jobs.memory_update import MemoryUpdater, account_owners
from training.dataset import DATA, ROOT, Session, load_dataset
from training.replay import DECIDE, OBSERVE, counted_in, observe_writes, seed_writes, timeline

FREEZE_FILE = ROOT / "evaluation" / "FREEZE.json"
CONFIRM_DELAY_MS = 24 * 3_600_000  # campaign immunity: fraud is confirmed a day after the visit

# The ablation ladder (design p.27): which lanes' evidence each rung may use. "rules" is the
# frozen rule baseline and "allow-all" needs no lanes; both are added by the metrics.
LADDER = {
    "actor lane": {"actor"},
    "+ authority": {"actor", "authority", "authenticity"},
    "+ allegiance": {"actor", "authority", "authenticity", "allegiance"},
}


@dataclass
class Row:
    """One decision of the evaluated split, with every variant the studies compare."""

    session: Session
    index: int
    decision: dict[str, Any]
    baseline: str  # the frozen rule baseline's action on the same events
    ladder: dict[str, str] = field(default_factory=dict)  # rung -> action
    stress: dict[str, dict[str, Any]] = field(default_factory=dict)  # variant -> {action, p}
    base_lost_flag: bool = False  # the extended log carried the automation flag, base didn't


def without_name_lookup(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in events if e["event_type"] != "name_lookup"]


def has_flag(events: list[dict[str, Any]]) -> bool:
    return any((e.get("client") or {}).get("automation_flag") for e in events)


def safe_decide(lanes, events) -> dict[str, Any] | None:
    """A decision, or None where the live service would have answered 503 (the bank's step-up)."""
    try:
        return decide(lanes, events)
    except ValueError:
        return None


def action_of(decision: dict[str, Any] | None) -> str:
    return decision["action"] if decision is not None else "step_up"


def variants(events, view) -> tuple[dict[str, dict[str, Any]], bool]:
    """Schema stress (p.27): base-only vs extended logs, with and without name lookup."""
    out = {}
    for name, log in (
        ("base", to_base(events)),
        ("extended, no name lookup", without_name_lookup(events)),
        ("base, no name lookup", without_name_lookup(to_base(events))),
    ):
        try:
            d = safe_decide(ledger_of(log, view, replay_overruns=[]), log)
        except Exception:  # a log the variant made unreadable: the service's fail-safe answer
            d = None
        out[name] = {"action": action_of(d), "p": d["details"]["p_fraud"] if d else 0.5}
    return out, has_flag(events) and not has_flag(to_base(events))


def frozen() -> bool:
    return FREEZE_FILE.exists()


def hot_list_writes(session: Session, log: list[dict[str, Any]]) -> list[Write]:
    """Campaign immunity (design p.19, PLAN 4.8): a confirmed fraud's payees go on the hot list a
    day after its visit. Confirmation is the label, which is why this study is kept apart from
    every headline number and never runs in them."""
    if not session.label["is_fraud"]:
        return []
    confirmed = max(e["timestamp_ms"] for e in log) + CONFIRM_DELAY_MS
    payees = {
        normalise_payee_id(e["transaction"]["payee_id"])
        for e in log
        if e["event_type"] == "transaction"
    }
    return [
        Write(confirmed, "hot_list", p, si.HOT_LISTED, "min", confirmed, "campaign-study")
        for p in sorted(payees)
    ]


def evaluate_split(
    split: str, data_dir: Path = DATA, progress: bool = True, hot_list: bool = False
) -> list[Row]:
    if split not in ("validation", "test"):
        raise ValueError("evaluate validation (development) or test (after the freeze)")
    if split == "test" and not frozen():
        raise RuntimeError("the test split is opened once, after `kya.py eval freeze` (PLAN 4.5)")
    splits = ("train", "validation", "test") if split == "test" else ("train", "validation")
    sessions = load_dataset(splits, data_dir)
    store = rebuild(seed_writes(data_dir=data_dir), None)
    memory = MemoryUpdater(account_owners(ROOT / "data" / "state", data_dir))
    decided: dict[str, list] = defaultdict(list)
    rows: list[Row] = []
    steps = timeline(sessions)
    for n, (at_ms, step, _, index, session, events) in enumerate(steps):
        if progress and n % 250 == 0:
            print(f"  eval replay {n}/{len(steps)}", file=sys.stderr)
        if step == OBSERVE:
            store.apply(observe_writes(store, events, memory, decided.pop(session.session_id, [])))
            if hot_list:
                store.schedule(hot_list_writes(session, events))
            continue
        assert step == DECIDE
        try:
            view = store.view(at_ms)
        except FutureWriteError:
            continue  # live, a 409 and the bank's step-up; replays of real data never hit it
        lanes = ledger_of(events, view, replay_overruns=[])
        decision = safe_decide(lanes, events)
        action = action_of(decision)
        if not session.generated:
            if decision is not None:
                codes = [i["code"] for i in decision["details"]["evidence"]]
                decided[session.session_id].append(codes)
            store.apply(decided_writes(events, action, at_ms, counted_in(store)))
        if session.split != split or session.generated or decision is None:
            continue
        row = Row(session, index, decision, decide_rule_baseline(events).action)
        for rung, lanes_used in LADDER.items():
            kept = [i for i in lanes.ledger if i["lane"] in lanes_used]
            row.ladder[rung] = action_of(
                safe_decide(dataclasses.replace(lanes, ledger=kept), events)
            )
        row.stress, row.base_lost_flag = variants(events, view)
        rows.append(row)
    return rows
