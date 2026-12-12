"""The authenticity lane's reputation and continuity reads (PLAN 3.16, design p.15), on golden G02:
a genuine agent (A0007, operator OP-001) paying inside its mandate."""

from __future__ import annotations

import pytest

from common import state_items as si
from common.contracts import decision_problems
from common.state_store import Write
from engine import score
from engine.continuity import FEATURES_OUT, MIN_PAST, behaviour_changed, fingerprint
from engine.lanes import reputation
from engine.score import decision_point
from engine.tests.golden_store import golden_view
from engine.tests.test_review_fixes import codes, golden


def scored(extra: list[Write]) -> dict:
    log, facts = golden("G02")
    return score(log, golden_view(facts, log, extra))


@pytest.mark.parametrize(
    ("record", "code"),
    [
        (None, "AGENT_NEW"),  # never seen here
        ({"sessions": 3, "incidents": 1}, "AGENT_REPUTATION_POOR"),
        ({"sessions": 20, "incidents": 1}, None),  # smoothed: one slip in 20 isn't "poor"
        ({"sessions": 10, "incidents": 0}, "AGENT_REPUTATION_GOOD"),
        ({"sessions": 6, "incidents": 0}, None),  # too few to call good
    ],
)
def test_reputation_is_smoothed_so_a_new_agent_starts_near_neutral(record, code):
    found = [i["code"] for i in reputation(record, ["e1"])]
    assert found == ([code] if code else [])


def test_the_operators_record_and_obeyed_probes_are_read():
    extra = [
        Write(0, "reputation", "OP-001", "sessions", "set", 8, "test"),
        Write(0, "reputation", "OP-001", "incidents", "set", 4, "test"),
        Write(0, "reputation", "A0007", si.REP_OBEYED, "set", 2, "test"),
    ]
    found = codes(scored(extra))
    assert {"OPERATOR_REPUTATION_POOR", "AGENT_OBEYED_PROBES_BEFORE"} <= found
    assert "AGENT_REPUTATION_GOOD" in found  # the agent's own record is still clean


def history(now: dict[str, float], shift: float, n: int = 8) -> list[Write]:
    """n past visits whose features sit `shift` away from this visit's."""
    out = [Write(0, "fingerprint", "A0007", si.FP_SESSIONS, "set", n, "test")]
    for name, value in now.items():
        for k in range(n):
            moved = value + shift + 0.01 * k
            out.append(
                Write(0, "fingerprint", "A0007", f"{si.FP_VALUES}/{name}", "append", moved, "t")
            )
    return out


def test_an_agent_behaving_unlike_its_own_past_is_flagged_and_one_like_it_is_not():
    log, _ = golden("G02")
    now = fingerprint(decision_point(log))
    assert len(now) >= FEATURES_OUT
    assert "AGENT_BEHAVIOUR_CHANGED" not in codes(scored(history(now, 0.0)))
    assert "AGENT_BEHAVIOUR_CHANGED" in codes(scored(history(now, 3.0)))


def test_too_little_history_never_says_changed():
    now = {"gap_cv": 0.1, "short_gap_share": 0.1, "long_pause_share": 0.1}
    past = {name: (5.0,) * (MIN_PAST - 1) for name in now}
    assert not behaviour_changed(MIN_PAST - 1, past, now)


def test_a_broken_history_record_degrades_the_lane_never_looks_safer():
    broken = [
        Write(0, "fingerprint", "A0007", si.FP_SESSIONS, "set", 9, "test"),
        Write(0, "fingerprint", "A0007", f"{si.FP_VALUES}/gap_cv", "set", "not numbers", "t"),
        Write(0, "reputation", "A0007", si.REP_OBEYED, "set", "two", "test"),
    ]
    decision = scored(broken)
    # Invariant 4: an unreadable record must not quietly drop risk evidence.
    assert "authenticity" in decision["details"]["degraded"]
    assert decision["action"] != "allow"
    assert decision_problems(decision) == []
