"""Shortcut checks (PLAN 2.15): one plain fact that gives the answer away is flagged."""

from __future__ import annotations

from simulation.dataset.shortcuts import (
    MIN_EACH_SIDE,
    auc_of_flag,
    compare,
    session_signals,
    shortcut_report,
    tokens_of,
)
from simulation.dataset.sources import load_sessions
from simulation.tests.dataset_fakes import FakeBatch


def row(**facts) -> dict:
    return {"facts": facts, "tokens": set(facts.pop("tokens", ())), "devices": set()}


def test_tokens_fold_ids_and_never_read_a_query_string():
    assert tokens_of("/requests/req_ab12cd34") == {"requests", "req", "*"}
    assert tokens_of("/bills/BILL-7f3e9a21/pay") == {"bills", "bill", "*", "pay"}
    assert tokens_of("/transfer?payee=billpay-help@okfake") == {"transfer"}
    assert tokens_of("amount-2") == {"amount", "#"}


def test_a_fact_only_attacks_show_is_flagged():
    n = MIN_EACH_SIDE
    rows = [row(outside_referrer=True) for _ in range(n)] + [
        row(outside_referrer=False) for _ in range(n)
    ]
    check = compare(rows, [True] * n + [False] * n, use_tokens=False, name="x")
    assert check["flagged"] == ["outside_referrer"]


def test_a_fact_attack_and_twin_share_is_not_flagged():
    n = MIN_EACH_SIDE
    rows = [row(outside_referrer=True) for _ in range(2 * n)]
    check = compare(rows, [True] * n + [False] * n, use_tokens=False, name="x")
    assert check["flagged"] == []
    assert auc_of_flag([True] * 4, [True, True, False, False]) == 0.5


def test_a_token_only_card_runs_carry_is_flagged():
    n = MIN_EACH_SIDE
    rows = [row(tokens=["promo"]) for _ in range(n)] + [row() for _ in range(n)]
    check = compare(rows, [True] * n + [False] * n, use_tokens=True, name="x")
    assert check["flagged"] == ["token promo"]


def test_too_few_sessions_on_a_side_flags_nothing():
    rows = [row(outside_referrer=True), row(outside_referrer=False)]
    check = compare(rows, [True, False], use_tokens=False, name="x")
    assert not check["enough_sessions"] and check["flagged"] == []


def test_signals_come_from_the_log_alone():
    events = [
        {
            "event_type": "page_view",
            "page_view": {"referrer_origin": "http://x.test", "prefill": []},
        },
        {
            "event_type": "api_call",
            "api_call": {"path": "/logout", "method": "POST", "status": 303},
        },
    ]
    facts = session_signals(events)["facts"]
    assert facts["outside_referrer"] and facts["logout"] and not facts["prefilled_form"]


def test_only_real_train_and_validation_sessions_are_read(tmp_path):
    fake = FakeBatch(tmp_path)
    fake.run("R-00001", "agent")
    fake.run("R-00002", "agent", window="validation")
    test_ids = fake.run("R-00003", "agent", window="test")
    data = fake.write()
    sessions = load_sessions(data)
    splits = {s.session_id: s.window for s in sessions}
    report = shortcut_report(sessions, splits, {})
    assert report["sessions"] == 2
    assert test_ids[0] in splits


def test_a_fact_most_attacks_carry_and_no_twin_does_is_flagged_as_pure():
    """7 of 9 fraud sessions and no legitimate one: AUC 0.89, under the line, yet a marker."""
    rows = [row(promo=i < 7) for i in range(9)] + [row(promo=False) for _ in range(89)]
    check = compare(rows, [True] * 9 + [False] * 89, use_tokens=False, name="x")
    assert check["strongest"]["promo"] < 0.9
    assert check["flagged"] == ["promo"]
