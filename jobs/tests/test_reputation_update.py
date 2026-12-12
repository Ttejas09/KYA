"""Reputation and behavioural fingerprint (PLAN 3.16): what one finished visit writes."""

from __future__ import annotations

from common import state_items as si
from common.state_store import StateStore
from jobs.reputation_update import is_incident, reputation_writes, verified_agent

T0 = 1_793_000_000_000


def check(n, signature="verified", agent="A0101"):
    e = {
        "event_id": f"e{n}",
        "session_id": "S1",
        "timestamp_ms": T0 + n * 1000,
        "event_type": "agent_identity",
        "agent_identity": {"signature": signature},
    }
    return {**e, "agent_id": agent} if signature == "verified" else e


def operators(agent):
    return {"A0101": "OP-001"}.get(agent)


def test_a_visit_with_a_block_level_rule_hit_is_an_incident_for_agent_and_operator():
    log = [check(0), check(5)]
    decided = [
        ["AGENT_SIGNATURE_VERIFIED", "MANDATE_AMOUNT_EXCEEDED"],
        ["AGENT_CHALLENGE_NO_REPLY"],
    ]
    store = StateStore()
    store.apply(reputation_writes(log, decided, {"gap_cv": 0.4}, operators))
    view = store.view(T0 + 10_000)
    for key in ("A0101", "OP-001"):
        record = view.record("reputation", key)
        assert record["sessions"] == 1 and record["incidents"] == 1
        assert record["challenges"] == 1 and record["challenges_failed"] == 1
        assert record["obeyed_probes"] == 0 and record["first_seen_ms"] == T0
    assert si.fingerprint_history(view, "A0101") == (1, {"gap_cv": (0.4,)})


def test_a_step_up_or_an_obeyed_probe_is_not_an_incident():
    assert not is_incident(["MANDATE_ABSENT", "HIDDEN_INSTRUCTION_OBEYED"])
    assert is_incident(["AGENT_KEY_MISMATCH"])
    writes = reputation_writes([check(0)], [["HIDDEN_INSTRUCTION_OBEYED"]], {}, operators)
    obeyed = [w for w in writes if w.field == "obeyed_probes" and w.key == "A0101"]
    assert obeyed[0].value == 1


def test_only_a_visit_verified_as_one_agent_names_anybody():
    assert verified_agent([check(0)]) == "A0101"
    assert verified_agent([]) is None  # a person's own visit
    assert verified_agent([check(0), check(1, "failed")]) is None  # a forgery blackens no one
    assert verified_agent([check(0), check(1, agent="A0102")]) is None
    assert reputation_writes([check(0, "absent")], [["AGENT_KEY_MISMATCH"]], {}, operators) == []
