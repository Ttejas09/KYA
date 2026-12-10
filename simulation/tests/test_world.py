"""Tests for the synthetic world: rupee anchors, customers, history and profiles (PLAN 1.12).

The world is built once for the whole module (about 2.5 s) and every test reads that one copy,
parsed back from the exact texts `python kya.py world write` saves.
"""

from __future__ import annotations

import collections
import json
import random
import re

import pytest

from common.identifiers import normalise_payee_id
from common.placeholders import CUSTOMER_NAME
from simulation.principals import world_files
from simulation.principals.history import build_history, profile_of
from simulation.principals.paysim_profile import PROFILE_FILE
from simulation.principals.rupees import (
    KINDS,
    draw_amount,
    drawn_mean,
    national_mix,
    paysim_percentiles,
    rupee_average,
    scale,
)
from simulation.principals.world import HISTORY_END, HISTORY_START, RUNS_END, build_world
from simulation.registry.roster import FLEET_SETUPS, ROSTER, agent_card, india_time_ms

# Pinned after the first build (2026-12-11). Change it only on purpose, with a line in
# docs/decisions/synthetic-world.md: every laptop must make exactly this world.
WORLD_DIGEST = "49e3d50363bd3d07399b9bf9d18b922db59852e89798dee1652fa053914c9ed7"


@pytest.fixture(scope="module")
def texts() -> dict[str, str]:
    return world_files.world_texts()


@pytest.fixture(scope="module")
def customers(texts) -> list[dict]:
    return json.loads(texts["customers.json"])


@pytest.fixture(scope="module")
def payees(texts) -> dict:
    return json.loads(texts["payees.json"])


@pytest.fixture(scope="module")
def history(texts) -> list[dict]:
    return [json.loads(line) for line in texts["history.jsonl"].splitlines()]


# --- rupee anchors ----------------------------------------------------------------------


def test_each_average_is_the_official_value_over_count():
    # Worked by hand from the figures quoted in rupees.py (2026-12-11).
    expected = {"upi_p2p": 2_710, "upi_p2m": 628, "imps": 12_692, "neft": 46_115, "bbps": 3_990}
    assert {k: round(rupee_average(k)) for k in KINDS} == expected


def test_upi_is_most_of_the_count_but_not_the_whole():
    mix = national_mix()
    assert sum(mix.values()) == pytest.approx(1)
    assert mix["upi_p2p"] + mix["upi_p2m"] == pytest.approx(0.924, abs=0.001)
    assert mix["imps"] > 0.02 and mix["neft"] > 0.04


def test_the_mean_draw_is_exactly_the_official_average():
    for kind in KINDS:
        percentiles = paysim_percentiles(KINDS[kind].paysim_type)
        assert drawn_mean(percentiles) * scale(kind) == pytest.approx(rupee_average(kind))


def test_a_draw_reads_the_percentile_table_by_straight_lines():
    class Fixed(random.Random):
        def random(self) -> float:
            return 0.505  # halfway between the 50th and 51st percentile

    p = paysim_percentiles("PAYMENT")
    expected = (p[50] + p[51]) / 2 * scale("upi_p2m") * 2.0  # spending level 2
    assert draw_amount("upi_p2m", Fixed(), level=2.0) == pytest.approx(expected, abs=0.01)
    t = paysim_percentiles("TRANSFER")  # transfers are typed in whole rupees
    assert draw_amount("neft", Fixed()) == round((t[50] + t[51]) / 2 * scale("neft"))


# --- the world --------------------------------------------------------------------------


def test_the_world_is_exactly_the_pinned_one(texts):
    assert world_files.world_digest(texts) == WORLD_DIGEST


def test_customers_are_synthetic_and_well_formed(customers):
    ids = [c["principal_id"] for c in customers]
    assert ids == [f"C{n}" for n in range(1001, 1301)]
    names = [c["name"] for c in customers]
    assert len(set(names)) == len(names)
    assert all(CUSTOMER_NAME.fullmatch(name) for name in names)
    for c in customers:
        assert c["upi_id"].endswith("@okfake")
        assert c["account"].endswith("@KYAB0000101")
        assert c["devices"][0]["device"] == 1 and "d" not in c["devices"][0]["key"]
        assert 1 <= len(c["agents"]) <= 3
        # Nothing happens before the account exists.
        assert all(d["added_at"] > c["account_opened_at"] for d in c["devices"])
    levels = [c["habits"]["level"] for c in customers]
    assert sum(levels) / len(levels) == pytest.approx(1, abs=0.001)  # averaged to exactly 1


def test_every_payee_id_is_normalised_and_synthetic(payees, history):
    ids = [p["payee_id"] for group in ("people", "shops") for p in payees[group]]
    ids += [p["payee_id"] for s in history for p in s["payments"]]
    for payee_id in set(ids):
        assert normalise_payee_id(payee_id) == payee_id
        if payee_id.startswith("upi:"):
            assert payee_id.endswith("fake")
        if payee_id.startswith("acct:"):
            assert payee_id.split("@")[1][:5] in ("KYAB0", "FAKE0")
    assert all(s["display_name"].startswith("Demo ") for s in payees["shops"])


def test_nothing_in_a_person_says_how_or_by_whom_they_are_paid(payees):
    people = payees["people"]
    # No planned payer count (the mule signal the payee lane must find for itself) ...
    assert all(
        set(p) == {"payee_id", "display_name", "payee_type", "account_opened_at"} for p in people
    )
    # ... and people are numbered 1, 2, 3 ... whether they're usual payees or paid once.
    upi_ids = [p["payee_id"] for p in people if p["payee_id"].startswith("upi:")]
    numbers = [int(m.group(1)) for i in upi_ids if (m := re.search(r"([0-9]+)(?:-[a-z]+)?@", i))]
    assert max(numbers) <= len(people)
    assert len(numbers) == len(set(numbers))


def test_agents_are_taken_up_only_while_registered(customers):
    entries = {e.agent_id: e for e in ROSTER}
    for c in customers:
        for a in c["agents"]:
            entry = entries[a["agent_id"]]
            assert a["adopted_at"] > india_time_ms(entry.registered)
            assert entry.revoked is None or a["adopted_at"] < india_time_ms(entry.revoked)
        # Everyone can still use at least one agent when the runs start.
        assert any(
            entries[a["agent_id"]].revoked is None
            or india_time_ms(entries[a["agent_id"]].revoked) > HISTORY_END
            for a in c["agents"]
        )


def test_payees_are_saved_only_once_both_accounts_exist(customers, payees):
    opened = {p["payee_id"]: p["account_opened_at"] for p in payees["people"]}
    for c in customers:
        for p in c["payees"]:
            assert p["added_at"] > max(c["account_opened_at"], opened[p["payee_id"]])


def test_a_customer_who_keeps_two_devices_uses_both(customers, history):
    keeps_two = {
        c["principal_id"]
        for c in customers
        if len(c["devices"]) == 2 and all(d["revoked_at"] is None for d in c["devices"])
    }
    assert keeps_two
    used = collections.defaultdict(set)
    for s in history:
        if s["principal_id"] in keeps_two and s["device"] is not None:
            used[s["principal_id"]].add(s["device"])
    assert all(used[pid] == {1, 2} for pid in keeps_two)


def test_building_the_history_leaves_the_world_unchanged():
    world = build_world()
    people = len(world.people)
    first, _ = build_history(world)
    second, _ = build_history(world)
    assert len(world.people) == people and first == second


def test_nothing_in_the_history_happens_before_it_could(customers, history):
    by_id = {c["principal_id"]: c for c in customers}
    registered = {e.agent_id: india_time_ms(e.registered) for e in ROSTER}
    revoked = {e.agent_id: india_time_ms(e.revoked) for e in ROSTER if e.revoked}
    for s in history:
        c = by_id[s["principal_id"]]
        assert HISTORY_START - 300_000 <= s["start_ms"] < RUNS_END
        if s["agent_id"]:
            agent = s["agent_id"]
            assert s["device"] is None
            assert registered[agent] < s["start_ms"] < revoked.get(agent, RUNS_END)
            assert any(
                a["agent_id"] == agent and a["adopted_at"] <= s["start_ms"] for a in c["agents"]
            )
        else:
            device = next(d for d in c["devices"] if d["device"] == s["device"])
            assert device["added_at"] <= s["start_ms"]
            assert device["revoked_at"] is None or s["start_ms"] < device["revoked_at"]
        saved = {p["payee_id"]: p["added_at"] for p in c["payees"]}
        for p in s["payments"]:
            assert s["start_ms"] <= p["ms"] < s["end_ms"]
            assert p["payee_id"] not in saved or p["ms"] > saved[p["payee_id"]]


def test_new_payee_marks_exactly_each_first_payment(customers, history):
    # The bank's memory starts before 1 May: payees saved earlier, billers and regular shops.
    seen: set[tuple[str, str]] = set()
    for c in customers:
        pid = c["principal_id"]
        seen |= {(pid, p["payee_id"]) for p in c["payees"] if p["added_at"] < HISTORY_START}
        seen |= {(pid, b["payee_id"]) for b in c["billers"] if b["added_at"] < HISTORY_START}
        seen |= {(pid, shop) for shops in c["regular_shops"].values() for shop in shops}
    for s in history:
        for p in s["payments"]:
            key = (s["principal_id"], p["payee_id"])
            assert p["new_payee"] == (key not in seen)
            seen.add(key)


def test_usual_payees_are_shared_like_paysims_receivers(customers, history):
    usual = {p["payee_id"] for c in customers for p in c["payees"]}
    payers = collections.defaultdict(set)
    for s in history:
        for p in s["payments"]:
            if p["payee_id"] in usual:
                payers[p["payee_id"]].add(s["principal_id"])
    shares = collections.Counter(min(len(v), 3) for v in payers.values())
    histogram = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
    paysim = histogram["senders_per_transfer_receiver"]["histogram"]
    total = sum(paysim.values())
    for senders in (1, 2):
        ours = shares[senders] / len(payers)
        assert ours == pytest.approx(paysim[str(senders)] / total, abs=0.05)


def test_every_kind_of_payment_happens(history):
    kinds = collections.Counter(p["kind"] for s in history for p in s["payments"])
    assert set(kinds) == set(KINDS)
    actions = {p["action"] for s in history for p in s["payments"]}
    assert actions == {"transfer", "merchant_payment", "bill_payment", "request_payment"}


def test_a_profile_reads_only_sessions_that_ended_before_its_moment(history):
    mine = [s for s in history if s["principal_id"] == "C1001"]
    paying = [s for s in mine if s["payments"]]
    session = paying[len(paying) // 2]
    moment = session["payments"][0]["ms"]  # the moment this payment is decided
    profile = profile_of("C1001", mine, moment)
    ended = [s for s in mine if s["end_ms"] < moment]
    assert session not in ended  # a session never sees itself
    assert profile == profile_of("C1001", ended, moment)
    assert profile["sessions"] == len(ended)
    assert profile["payments"] == sum(len(s["payments"]) for s in ended)


def test_the_saved_profiles_are_profile_of_at_the_runs_start(texts, history):
    profiles = json.loads(texts["profiles.json"])
    assert len(profiles) == 300
    mine = [s for s in history if s["principal_id"] == "C1150"]
    assert profiles["C1150"] == profile_of("C1150", mine, HISTORY_END)
    assert profiles["C1150"]["median_transfer_inr"] > 0


# --- the agent fleet --------------------------------------------------------------------


def test_the_fleet_covers_every_setup_and_hides_the_model_from_the_bank():
    fleet = [e for e in ROSTER if e.model is not None]
    assert len(fleet) == 24
    assert {(e.declared_framework, e.model) for e in fleet} == set(FLEET_SETUPS)
    assert all("model" not in agent_card(e) for e in ROSTER)
    revoked = [e for e in fleet if e.revoked]
    assert len(revoked) == 3
    assert all(india_time_ms(e.revoked) > india_time_ms(e.registered) for e in revoked)
    during_runs = [e for e in revoked if india_time_ms(e.revoked) >= HISTORY_END]
    assert len(during_runs) == 2  # so AGENT_REVOKED cases happen in the runs


# --- the command ------------------------------------------------------------------------


def test_write_then_check_and_a_changed_file_is_caught(tmp_path, texts, monkeypatch, capsys):
    monkeypatch.setattr(world_files, "world_texts", lambda: texts)
    assert world_files.main(["write", "--out", str(tmp_path)]) == 0
    assert world_files.main(["check", "--out", str(tmp_path)]) == 0
    (tmp_path / "profiles.json").write_text("{}\n", encoding="utf-8")
    assert world_files.main(["check", "--out", str(tmp_path)]) == 1
    assert "profiles.json" in capsys.readouterr().out


def test_customers_keep_living_through_the_runs_window(customers, history):
    # PLAN 2.1: the runs (1 Nov to 31 Dec) happen between ordinary sessions, so a run is never
    # a customer's first activity in weeks, and the background pays the December bills too.
    during = [s for s in history if s["start_ms"] >= HISTORY_END]
    active = {s["principal_id"] for s in during}
    assert len(active) == len(customers)
    december = india_time_ms("2026-12-01 00:00")
    december_bills = {
        (s["principal_id"], p["payee_id"])
        for s in during
        for p in s["payments"]
        if p["kind"] == "bbps" and s["start_ms"] >= december
    }
    assert len(december_bills) > 0.9 * sum(len(c["billers"]) for c in customers)
    a0113 = india_time_ms(next(e.revoked for e in ROSTER if e.agent_id == "A0113"))
    assert not [s for s in during if s["agent_id"] == "A0113" and s["start_ms"] >= a0113]
