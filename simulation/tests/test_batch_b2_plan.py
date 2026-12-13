"""B2, the card batch (decisions/batch-b2.md): the plan options that keep v1 untouched.

Checked on made-up card metadata: B2 lives after B1 on the timeline, numbers its runs after
B1's, keeps every card in the window B1 gave it, gives a card's attack and twin the same operator
line, and its pilot and the rest come from one build. B1's plan is unchanged by any of it."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import replace

import pytest

from simulation.orchestrator.plan import Plan, read_plan, window_bounds, write_plan
from simulation.orchestrator.schedule import (
    AFTER,
    BatchOptions,
    build_plan,
    card_window,
    pilot_card_ids,
)
from simulation.orchestrator.world_view import load_world
from simulation.registry.roster import india_time_ms
from simulation.tests.orchestrator_fakes import fake_index

B2 = replace(AFTER["B1"], attack_repeats=2, operator="2", pilot_cards=4)


@pytest.fixture(scope="module")
def world():
    return load_world()


@pytest.fixture(scope="module")
def cards():
    return fake_index()


@pytest.fixture(scope="module")
def b2(world, cards):
    runs, _mandates, _edits = build_plan(world, cards, "B2", options=B2)
    return runs


def test_b1_defaults_build_the_same_plan_as_before(world, cards):
    before, _, _ = build_plan(world, cards, "test-batch", scale=0.3)
    after, _, _ = build_plan(world, cards, "test-batch", scale=0.3, options=BatchOptions())
    assert [r.to_json() for r in before] == [r.to_json() for r in after]
    plan = Plan("test-batch", "lead", "w", "c", before)
    data = plan.to_json()
    assert "timeline" not in data and "probes" not in data
    assert all("operator_version" not in (r["agent"] or {}) for r in data["runs"])


def test_b2_runs_only_cards_after_b1_with_ids_after_b1s(b2):
    assert b2 and all(r.card for r in b2)
    b1_end = india_time_ms("2027-01-01 00:00")
    for run in b2:
        lo, hi = window_bounds(run.window, "B2")
        assert b1_end <= lo <= run.at_ms < hi, run.run_id
    numbers = [int(r.run_id[2:]) for r in b2]
    assert min(numbers) == 5001 and len(set(numbers)) == len(b2)
    assert all(r.agent and r.agent.framework != "midscene" for r in b2)


def test_every_card_keeps_b1s_window_and_repeats_only_outside_test(b2, cards):
    by_card = defaultdict(list)
    for run in b2:
        by_card[run.card["card_id"]].append(run)
    for card in cards:
        runs = by_card[card.card_id]
        window = card_window(card, "B1")
        assert {r.window for r in runs} == {window}, card.card_id
        assert len(runs) == (4 if window == "test" else 8), card.card_id
        variants = [r.card["variant"] for r in runs]
        assert variants.count("attack") == variants.count("twin")
        assert len({r.principal_id for r in runs}) == len(runs)  # one customer, one run


def test_a_cards_attack_and_twin_share_the_operator_line(b2, cards):
    pilot = pilot_card_ids(cards, B2, "B2")
    assert len(pilot) == 4
    assert all(card_window(c, "B1") == "train" for c in cards if c.card_id in pilot)
    operators = defaultdict(set)
    for run in b2:
        operators[run.card["card_id"]].add(run.agent.operator_version)
    for card_id, seen in operators.items():
        assert len(seen) == 1, card_id
        assert seen <= ({2, 3} if card_id in pilot else {2})


def test_the_pilot_is_the_same_whichever_operator_the_rest_gets(world, cards, b2):
    other, _, _ = build_plan(world, cards, "B2", options=replace(B2, operator="3"))
    assert [(r.run_id, r.at_ms, r.principal_id) for r in other] == [
        (r.run_id, r.at_ms, r.principal_id) for r in b2
    ]
    pilot = pilot_card_ids(cards, B2, "B2")
    mine = [r.to_json() for r in b2 if r.card["card_id"] in pilot]
    assert mine == [r.to_json() for r in other if r.card["card_id"] in pilot]


def test_a_b2_plan_file_keeps_its_timeline_probes_and_operators(b2, tmp_path):
    path = tmp_path / "plan_lead.json"
    write_plan(Plan("B2", "lead", "w", "c", b2[:6], timeline="B2", probes=True), path)
    again = read_plan(path)
    assert (again.timeline, again.probes) == ("B2", True)
    assert [r.to_json() for r in again.runs] == [r.to_json() for r in b2[:6]]


def test_the_b2_flags_need_after_and_build_b2s_options():
    from argparse import Namespace

    from simulation.orchestrator.__main__ import batch_options

    def flags(**more):
        base = dict(
            after=None,
            attack_repeats=1,
            operator=None,
            pilot=0,
            part="all",
            cards_file=None,
            first_run_number=None,
            avoid_customers_from=None,
        )
        return Namespace(**{**base, **more})

    assert batch_options(flags()) == BatchOptions()
    for wrong in (dict(pilot=4), dict(operator="3"), dict(attack_repeats=2), dict(part="rest")):
        with pytest.raises(SystemExit):
            batch_options(flags(**wrong))
    with pytest.raises(SystemExit):
        batch_options(flags(after="B1", part="pilot"))
    got = batch_options(flags(after="B1", attack_repeats=2, operator="mix", pilot=20))
    assert got == replace(AFTER["B1"], attack_repeats=2, operator="mix", pilot_cards=20)


def test_the_pilot_and_the_rest_never_share_a_customer(b2, cards):
    pilot = pilot_card_ids(cards, B2, "B2")
    mine = {r.principal_id for r in b2 if r.card["card_id"] in pilot}
    rest = {r.principal_id for r in b2 if r.card["card_id"] not in pilot}
    assert mine and rest and not mine & rest


def test_a_pair_no_customer_can_host_is_skipped_whole_in_b2_and_fatal_in_b1(world, cards):
    every_bill = [[cid, b["biller_id"]] for cid in world.customers
                  for b in world.customer(cid)["billers"]]  # fmt: skip
    report: dict = {}
    runs, _m, _e = build_plan(world, cards, "B2", options=B2, prior_card_bills=every_bill,
                              report=report)  # fmt: skip
    bill_cards = {c.card_id for c in cards if c.biller}
    assert bill_cards and set(report["unhosted_pairs"]) == bill_cards
    assert not any(r.card["card_id"] in bill_cards for r in runs)
    variants = [r.card["variant"] for r in runs]
    assert variants.count("attack") == variants.count("twin") > 0
    with pytest.raises(ValueError, match="no customer can host"):
        build_plan(world, cards, "B2", options=replace(B2, skip_unhostable=False),
                   prior_card_bills=every_bill)  # fmt: skip


def test_a_later_part_keeps_away_from_recorded_customers(world, cards, b2, tmp_path):
    from simulation.orchestrator.__main__ import recorded_customers

    root = tmp_path / "b2"
    (root / "state").mkdir(parents=True)
    taken = sorted({r.principal_id for r in b2})[:30]
    lines = [json.dumps({"principal_id": cid, "changed_customers": [cid]}) for cid in taken]
    (root / "runs.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    plan = {"card_bills": [["C1001", "citypower"]]}
    (root / "state" / "run_world.json").write_text(json.dumps({"plan": plan}), encoding="utf-8")
    avoid, bills = recorded_customers(root)
    assert avoid == set(taken) and bills == [["C1001", "citypower"]]
    options = replace(AFTER["B1"], first_run_number=6001)
    runs, _m, _e = build_plan(world, cards[:6], "B2", options=options, avoid_customers=avoid)
    assert runs and not {r.principal_id for r in runs} & avoid
    assert min(int(r.run_id[2:]) for r in runs) == 6001


def test_the_new_part_needs_its_cards_and_first_run():
    from argparse import Namespace

    from simulation.orchestrator.__main__ import batch_options

    base = dict(after="B1", attack_repeats=1, operator=None, pilot=0, part="new",
                cards_file=None, first_run_number=None, avoid_customers_from=None)  # fmt: skip
    with pytest.raises(SystemExit):
        batch_options(Namespace(**base))
    got = batch_options(Namespace(**{**base, "cards_file": "f", "first_run_number": 6001}))
    assert got.first_run_number == 6001 and got.pilot_cards == 0
    with pytest.raises(SystemExit):  # B2 options without --after
        batch_options(Namespace(**{**base, "after": None, "part": "all", "cards_file": "f"}))


def test_non_blind_cards_go_to_train_or_validation_only(world, cards):
    options = replace(AFTER["B1"], first_run_number=6001, train_val_only=True)
    runs, _m, _e = build_plan(world, cards, "B2", options=options)
    windows = {r.window for r in runs}
    assert windows == {"train", "validation"}, windows


def test_the_test_part_runs_only_b1s_test_window_cards_once_each(world, cards):
    from simulation.orchestrator.schedule import blind_test_cards

    options = replace(AFTER["B1"], first_run_number=7001)
    blind = blind_test_cards(cards, options)
    assert blind and all(card_window(c, "B1") == "test" for c in blind)
    runs, _m, _e = build_plan(world, blind, "B2", options=options)
    assert {r.window for r in runs} == {"test"}
    assert min(int(r.run_id[2:]) for r in runs) == 7001
    per_card = defaultdict(lambda: defaultdict(int))
    for r in runs:
        per_card[r.card["card_id"]][r.scenario_id.rsplit(".", 1)[1]] += 1
    assert all(v["attack"] == v["twin"] for v in per_card.values())  # attack and twin alike
    left_out = blind_test_cards(cards, options, non_blind={blind[0].card_id})
    assert blind[0] not in left_out and len(left_out) == len(blind) - 1  # round 2: never test


def test_the_test_part_needs_a_first_run_and_no_card_list():
    from argparse import Namespace

    from simulation.orchestrator.__main__ import batch_options

    base = dict(after="B1", attack_repeats=1, operator=None, pilot=0, part="test",
                cards_file=None, first_run_number=7001, avoid_customers_from=None)  # fmt: skip
    assert not batch_options(Namespace(**base)).train_val_only
    for bad in ({"first_run_number": None}, {"cards_file": "f"}, {"pilot": 4}):
        with pytest.raises(SystemExit):
            batch_options(Namespace(**{**base, **bad}))
