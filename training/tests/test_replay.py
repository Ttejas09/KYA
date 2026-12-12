"""The time-ordered replay (training/replay.py): what each decision may see, and who writes.

Built from golden logs moved in time, in a temporary folder, never the real data/.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from common import state_items as si
from common.state_store import Write
from training.dataset import Session
from training.replay import DECIDE, OBSERVE, replay, timeline

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "contracts" / "golden"
DAY_MS = 86_400_000


def golden_log(name: str) -> list[dict]:
    return json.loads((next(GOLDEN.glob(f"{name}*")) / "log.json").read_text("utf-8"))


def session(tmp: Path, name: str, sid: str, shift_ms: int, split="train", parent=None) -> Session:
    """A golden visit as session `sid`, moved `shift_ms` later, written where training reads it."""
    log = [
        dict(e, session_id=sid, timestamp_ms=e["timestamp_ms"] + shift_ms) for e in golden_log(name)
    ]  # event ids keep their arrival numbers (e0042): they are unique within a visit
    path = tmp / f"{sid}.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in log), "utf-8")
    label = {"is_fraud": False, "actor_class": "human", "split": split}
    return Session(sid, split, label, path, f"group-{sid}", parent, ())


def habits_from_the_start(name: str) -> list[Write]:
    """The bank keeps a record of the golden's customer's habits from the start of time."""
    principal = next(e["principal_id"] for e in golden_log(name) if e.get("principal_id"))
    return [Write(0, "profile", principal, si.SINCE, "set", 0, "test seed")]


def codes(result, sid: str) -> set[str]:
    return {
        i["code"] for d in result.decisions if d.session.session_id == sid for i in d.lanes.ledger
    }


def test_a_real_earlier_visit_is_seen_and_a_generated_copy_is_not(tmp_path):
    """G01: a customer pays a bill. The same payment a day later sees the first one as paid
    before when the first was real (its /observe wrote the profile), never when it was a copy."""
    later, seed = session(tmp_path, "G01", "S-later", DAY_MS), habits_from_the_start("G01")
    real = replay([session(tmp_path, "G01", "S-first", 0), later], seed)
    copy = replay([session(tmp_path, "G01", "S-copy", 0, parent="S-first"), later], seed)
    assert "PAYEE_PAID_BEFORE" in codes(real, "S-later")
    assert "PAYEE_PAID_BEFORE" not in codes(copy, "S-later")
    assert "FIRST_TIME_PAYEE" in codes(copy, "S-later")
    assert len(real.decisions) == len(copy.decisions) == 2  # the copy is still decided
    assert not real.skipped and not copy.skipped


def test_a_decision_never_sees_a_visit_that_ends_after_it(tmp_path):
    """The later visit's writes land at its end; the earlier decision came first."""
    first, seed = session(tmp_path, "G01", "S-first", 0), habits_from_the_start("G01")
    result = replay([session(tmp_path, "G01", "S-later", DAY_MS), first], seed)
    assert "PAYEE_PAID_BEFORE" not in codes(result, "S-first")
    assert "PAYEE_PAID_BEFORE" in codes(result, "S-later")
    assert [d.session.session_id for d in result.decisions] == ["S-first", "S-later"]


def test_test_split_sessions_are_never_replayed(tmp_path):
    with pytest.raises(ValueError, match="test split"):
        replay([session(tmp_path, "G01", "S-test", 0, split="test")], seed=[])


def test_at_the_same_moment_decisions_come_before_observations(tmp_path):
    a = session(tmp_path, "G01", "S-a", 0)
    steps = timeline([a])
    assert [s[1] for s in steps] == [DECIDE, OBSERVE]
    moment = steps[0][0]
    tied = sorted([(moment, OBSERVE, "S-a", 0), (moment, DECIDE, "S-b", 0)])
    assert tied[0][1] == DECIDE


def test_every_decision_of_a_visit_is_replayed_once(tmp_path):
    """G04 has one payment; G08 (credential stuffing) has none and is decided at its end."""
    result = replay(
        [session(tmp_path, "G04", "S-pay", 0), session(tmp_path, "G08", "S-bot", DAY_MS)], seed=[]
    )
    kinds = {d.session.session_id: d.lanes.kind for d in result.decisions}
    assert kinds == {"S-pay": "payment", "S-bot": "other"}
    assert "LOGIN_FAILURE_BURST" in codes(result, "S-bot")
