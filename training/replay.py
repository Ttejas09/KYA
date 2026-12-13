"""The time-ordered replay: every decision scored as the live service would have scored it
(contracts/STATE_STORE.md "Replaying", training/AGENTS.md, PLAN 2.12).

Fusion learns from the lanes' findings, and the lanes read the state store, so each training
decision must see exactly what the bank knew at that moment, never later (invariant 8). This
module drives one store through the sessions' timeline the way service/app.py does live:

1. **The seed** (jobs/state_seed `world_writes`): the world, the registry and the runs' edits,
   each write at its own time, let in only when time reaches it.
2. **One queue in time order.** Each session contributes a "decide" step per decision (each
   payment, or the visit's last event if it paid nothing: training/dataset.py
   `decision_inputs`), and a real session one "observe" step at its last event. At the same
   moment, decisions go first: the service hands out a view as of T before anything from T is
   written.
3. **Decide:** the store's view as of T; the lanes (`engine.score.ledger_of`) and the decision
   (`engine.score.decide`) on it; then, as the service does, a payment that wasn't blocked is
   counted on its mandate at once (jobs/mandate_counters `decided_writes`). That decision is made
   without fusion (the rules and floors alone), so the store a training run builds never
   depends on an earlier fusion model. Only counts between two overlapping visits on one mandate
   could differ; the visit's own earlier payments are counted by the lane itself.
4. **Observe:** at the visit's end, the profile updater and the counter corrections, exactly
   the writes `POST /observe` would make.

What never writes: **fitted-generator copies** (they are not real visits: training/dataset.py)
and **test-split sessions**, which this module is never given (load_dataset leaves them out),
so nothing from the test split reaches a train or validation decision. Labels are never read
here: the store learns only what the bank saw.

Lane timings are not judged (`replay_overruns=[]`): a replay must give the same ledger on any
machine, and a training run on a busy laptop mustn't teach fusion that lanes go missing.
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from common.state_store import FutureWriteError, StateStore, Write, rebuild
from engine.continuity import fingerprint
from engine.score import Lanes, decide, decision_time, ledger_of
from jobs.mandate_counters import counter_writes, decided_writes
from jobs.memory_update import MemoryUpdater, account_owners, decided_part
from jobs.payee_history import payee_history_writes
from jobs.profile_update import profile_writes, visits_of_bank_log
from jobs.reputation_update import reputation_writes
from jobs.state_seed import world_writes
from training.dataset import DATA, ROOT, Session, decision_inputs, read_session_log

DECIDE, OBSERVE = 0, 1  # at the same moment, decide first


@dataclass
class Decision:
    """One replayed decision: the session it belongs to, the lanes' findings, the action."""

    session: Session
    index: int  # which of the visit's decisions (payments in order)
    at_ms: int
    lanes: Lanes
    action: str


@dataclass
class Replay:
    decisions: list[Decision]
    skipped: Counter  # why a decision couldn't be made, as the service would have answered


def seed_writes(
    state_dir: Path = ROOT / "data" / "state", data_dir: Path = DATA, later: tuple[Path, ...] = ()
) -> list[Write]:
    """The store's seed; `later`: a later batch's folders (data/b2), folded after B1's edits."""
    return world_writes(state_dir, data_dir, later)


def counted_in(store: StateStore):
    """The service's own bookkeeping: payments of a visit already counted on a mandate."""

    def counted(key: str, session_id: str) -> frozenset:
        return store.written("mandate_counters", key, f"counted/{session_id}", frozenset())

    return counted


def operator_of(store: StateStore):
    """An agent's operator, from its registry card (item 5; an operator never changes)."""

    def operator(agent_id: str) -> str | None:
        card = store.written("agent_registry", agent_id, "card")
        return card.get("operator_id") if card else None

    return operator


def observe_writes(
    store: StateStore,
    log: list[dict[str, Any]],
    memory: MemoryUpdater | None = None,
    decided: list[list[str]] = (),
) -> list[Write]:
    """What `POST /observe` writes for a finished visit (service/app.py `observe_visit`):
    `memory` is the replay's one cross-session memory (3.15), `decided` the evidence codes of
    the visit's decisions, which its agent's reputation learns from (3.16)."""
    writes = [w for visit in visits_of_bank_log(log) for w in profile_writes(visit)]
    writes += [w for visit in visits_of_bank_log(log) for w in payee_history_writes(visit)]
    writes += counter_writes(log, counted_in(store))
    seen = fingerprint(decided_part(log))  # as the engine reads the visit at its decision
    writes += reputation_writes(log, list(decided), seen, operator_of(store))
    return writes + (memory or MemoryUpdater()).writes(log, store.written)


def timeline(sessions: Iterable[Session]) -> list[tuple]:
    """Every step in time order: (moment, DECIDE or OBSERVE, session id, index, session, events)."""
    steps = []
    for session in sessions:
        log = read_session_log(session)
        for index, events in enumerate(decision_inputs(log)):
            steps.append(
                (decision_time(events), DECIDE, session.session_id, index, session, events)
            )
        if not session.generated:  # a copy is not a real visit: the bank never learned of it
            end = max(e["timestamp_ms"] for e in log)
            steps.append((end, OBSERVE, session.session_id, 0, session, log))
    return sorted(steps, key=lambda step: step[:4])


def replay(
    sessions: list[Session],
    seed: list[Write],
    progress: bool = False,
    owners: dict[str, str] | None = None,
) -> Replay:
    """Replay these sessions (never test ones) through one store seeded with `seed`. `owners`:
    whose account each payee id is (cross-session memory's money in; default: the world's)."""
    if any(s.split == "test" for s in sessions):
        raise ValueError("the test split is never replayed before the freeze (PLAN 4.5)")
    store = rebuild(seed, None)
    decisions, skipped = [], Counter()
    if owners is None:
        owners = account_owners(ROOT / "data" / "state", DATA)
    memory, decided = MemoryUpdater(owners), defaultdict(list)  # as one live service holds them
    steps = timeline(sessions)
    for n, (at_ms, step, _, index, session, events) in enumerate(steps):
        if progress and n % 200 == 0:
            print(f"  replay {n}/{len(steps)}", file=sys.stderr)
        if step == OBSERVE:
            store.apply(observe_writes(store, events, memory, decided.pop(session.session_id, [])))
            continue
        try:
            view = store.view(at_ms)
        except FutureWriteError:  # live, the service would answer 409 and the bank step up
            skipped["the store had moved past this moment (409)"] += 1
            continue
        lanes = ledger_of(events, view, replay_overruns=[])
        try:
            decision = decide(lanes, events, without_fusion=True)
        except ValueError:  # fewer than 3 reasons: live, a 503 and the bank's step-up
            skipped["fewer than 3 reasons (503)"] += 1
            continue
        decisions.append(Decision(session, index, at_ms, lanes, decision["action"]))
        if not session.generated:
            decided[session.session_id].append([i["code"] for i in decision["details"]["evidence"]])
            store.apply(decided_writes(events, decision["action"], at_ms, counted_in(store)))
    return Replay(decisions, skipped)
