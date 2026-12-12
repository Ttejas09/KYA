"""The engine's side of the state-store rules (contracts/STATE_STORE.md).

- contract test 5: `payment_outcome` events are never read by the scorer;
- the engine reads the store only through a view's reads, never its writes (checked in the
  engine's source, so a later change can't slip a write in);
- a view from after the moment being decided is refused: it would hold that moment's future.
"""

from __future__ import annotations

import ast
import copy
import json
from pathlib import Path

import pytest

from common.state_store import StateStore
from engine import decision_time, score
from engine.score import score_with_timings
from engine.tests.golden_store import golden_view
from engine.tests.test_goldens import GOLDEN

ENGINE = Path(__file__).resolve().parents[1]


def golden(prefix: str) -> tuple[list[dict], dict]:
    folder = next(f for f in GOLDEN if f.name.startswith(prefix))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    return json.loads((folder / "log.json").read_text("utf-8")), expected["store_facts"]


def comparable(decision: dict) -> dict:
    """A decision without what must differ between two inputs: the input's hash and timing."""
    out = copy.deepcopy(decision)
    out.pop("scoring_latency_ms")
    out["details"].pop("input_sha256")
    return out


@pytest.mark.parametrize("prefix", ["G01", "G03", "G04"])
@pytest.mark.parametrize("status", ["executed", "declined", "pending"])
def test_payment_outcome_is_never_read_by_the_scorer(prefix, status):
    log, facts = golden(prefix)
    pay = [e for e in log if e["event_type"] == "transaction"][-1]
    outcome = {
        **{k: pay[k] for k in ("session_id", "principal_id")},
        "event_id": "e999",
        "event_type": "payment_outcome",
        "payment_outcome": {
            "transaction_event_id": pay["event_id"],
            "decided_action": "allow",
            "status": status,
        },
    }
    # Once just after the payment, as the bank writes it, and once sorted before it: the
    # scorer must give the same answer as if neither were there.
    after = [*log, {**outcome, "timestamp_ms": pay["timestamp_ms"] + 5}]
    before = [{**outcome, "timestamp_ms": pay["timestamp_ms"] - 5}, *log]

    # No lane counts as late here (the replay hook): this test is about what the scorer reads,
    # and a GC pause past the 10 ms budget would otherwise make two equal inputs differ.
    def decide(events):
        return comparable(score_with_timings(events, golden_view(facts, events), [])[0])

    plain = decide(log)
    for changed in (after, before):
        assert decide(changed) == plain


def test_the_engine_only_reads_the_store():
    """No write, schedule or private store access anywhere in engine/ (tests excluded)."""
    banned = {"apply", "schedule", "advance_to", "_store", "_records", "_put", "StateStore"}
    found = []
    for path in sorted(ENGINE.rglob("*.py")):
        if "tests" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            name = getattr(node, "attr", None) or getattr(node, "id", None)
            if name in banned:
                found.append(f"{path.name}:{node.lineno} {name}")
    assert found == []


def test_a_view_from_after_the_decision_is_refused():
    log, facts = golden("G01")
    later = StateStore().view(decision_time(log) + 1)
    with pytest.raises(ValueError, match="after the moment being decided"):
        score(log, later)
    score(log, StateStore().view(decision_time(log)))  # exactly at the moment: fine


def test_the_decision_moment_is_the_last_payment_not_a_later_event():
    log, _ = golden("G01")
    pay = [e for e in log if e["event_type"] == "transaction"][-1]
    late = {**log[0], "event_id": "e998", "timestamp_ms": pay["timestamp_ms"] + 60_000}  # a page
    assert decision_time([*log, late]) == pay["timestamp_ms"]
