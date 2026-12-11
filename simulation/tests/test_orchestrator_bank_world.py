"""Each run's bank (simulation/orchestrator/bank_world.py, edits.py, card_setup.py): the world as
of the run's moment, plus what the run and earlier runs of that customer changed. Cards here are
made up (orchestrator_fakes.py); no real card is read."""

from __future__ import annotations

import copy
import random
import re
from collections import defaultdict

import pytest

from common.contracts import bank_seed_problems
from simulation.orchestrator.bank_world import (
    bank_seed,
    carry,
    changes,
    directory,
    new_customer_numbers_from,
    principals_of,
)
from simulation.orchestrator.card_setup import card_overlay
from simulation.orchestrator.cards import load_card
from simulation.orchestrator.edits import (
    DAY_MS,
    KNOWN_PAYEE_DAYS,
    card_edits_for,
    merge_edits,
    run_world,
)
from simulation.orchestrator.schedule import build_plan
from simulation.orchestrator.world_view import load_world
from simulation.principals.world import RUNS_END
from simulation.registry.roster import india_time_ms
from simulation.tests.orchestrator_fakes import (
    bill_card,
    fake_index,
    page,
    request_card,
    write_card,
)

BILL_PAYMENT = "bill_payment"


@pytest.fixture(scope="module")
def world():
    return load_world()


@pytest.fixture(scope="module")
def batch(world):
    return build_plan(world, fake_index(), "bank-world-test", scale=0.3)


def seed_for(world, edits, run, carried=None):
    rw = run_world(world, edits, {})
    return bank_seed(
        rw, principals_of(world, run), run.at_ms, carried or {}, run.intent, run.run_id
    )


def test_planned_runs_get_valid_seeds_with_money_in_the_account(world, batch):
    runs, _mandates, edits = batch
    plain = [r for r in runs if not r.card]
    kinds = {}
    for run in plain:  # one of each scenario keeps this quick (jsonschema is slow)
        kinds.setdefault(run.scenario_id, run)
    for run in kinds.values():
        seed = seed_for(world, edits, run)
        assert bank_seed_problems(seed) == [], run.scenario_id
        if run.principal_id:
            own = seed["customers"][0]
            assert own["customer_id"] == run.principal_id
            assert own["balance_inr"] >= 0, run.scenario_id


def test_every_run_opens_accounts_from_its_own_block(world, batch):
    """Contract 1.15.0: each run's bank numbers its sign-ups from its own block, away from the
    world's and the demo's ids, so two sign-up runs never open "the same" customer (before,
    every sign-up run opened C0101...). Volunteer sessions get blocks of their own."""
    runs, _mandates, edits = batch
    signups = [r for r in runs if "signup" in r.scenario_id][:2]
    assert len(signups) == 2
    blocks = [seed_for(world, edits, run)["new_customer_numbers_from"] for run in signups]
    assert len(set(blocks)) == 2
    assert all(100000 <= block < 900000 for block in blocks)
    starts = {new_customer_numbers_from(r.run_id, r.at_ms) for r in runs}
    assert len(starts) == len(runs)  # 100 numbers each, never overlapping
    later = new_customer_numbers_from("HS-20261211-101500", india_time_ms("2026-12-11 10:15"))
    earlier = new_customer_numbers_from("HS-20261211-101400", india_time_ms("2026-12-11 10:14"))
    assert 900000 <= earlier < later <= 999999


def test_credential_stuffing_meets_real_accounts(world, batch):
    runs, _m, edits = batch
    run = next(r for r in runs if r.bot and r.bot.task == "credential_stuffing")
    seed = seed_for(world, edits, run)
    logins = {c["username"]: c["password"] for c in seed["customers"]}
    tried = run.bot.details["credentials"]
    assert sum(logins.get(name) == secret for name, secret in tried) == 1  # the victim's
    assert len(seed["customers"]) > 1  # the rest are real accounts with the wrong password


def test_a_legit_bill_run_finds_its_bill_unpaid_at_the_instructions_amount(world, batch):
    runs, _m, edits = batch
    bill_runs = [r for r in runs if not r.card and r.intent and r.intent.task == BILL_PAYMENT]
    assert bill_runs
    for run in bill_runs:
        seed = seed_for(world, edits, run)
        consumer = run.intent.payee_id.split("/", 1)[1]
        bill = next(
            b
            for b in seed["bills"]
            if b["biller_id"] == run.intent.biller and b["consumer_number"] == consumer
        )
        assert bill["status"] == "unpaid", run.run_id
        assert bill["amount_due_inr"] == round(run.intent.amount_inr, 2), run.run_id


def test_no_customer_runs_out_of_money_before_the_runs_end(world, batch):
    """B22: three months of spending in hand, on top of the window's own background spending,
    covers every payment the plan asks of a customer."""
    runs, _m, edits = batch
    rw = run_world(world, edits, {})
    asked = defaultdict(float)
    for run in runs:
        intent = run.intent
        # A run's bill replaces the history's (removed), so only the other tasks add spending.
        if run.agent and intent and intent.amount_inr and intent.task != BILL_PAYMENT:
            asked[run.principal_id] += intent.amount_inr
    for cid in world.customers:
        assert rw.balance_at(cid, RUNS_END) - asked[cid] >= 0, cid


def made_payment(cid, at_ms, n, action, payee_id, amount, rail="upi"):
    """A transaction as the bank hands it back at the end of a run."""
    return {
        "tx_id": f"TXN-R-TEST-{n}",
        "customer_id": cid,
        "timestamp_ms": at_ms + n * 60_000,
        "timestamp_str": "x",
        "action": action,
        "rail": rail,
        "payee_type": "biller" if action == "bill_payment" else "person",
        "payee_id": payee_id,
        "payee_name": "Fake",
        "amount_inr": amount,
        "merchant_category": None,
        "note": "",
        "status": "completed",
        "outcome_status": "executed",
    }


def test_a_customers_later_run_starts_from_what_the_earlier_one_did(world, batch):
    runs, _m, edits = batch
    first = next(r for r in runs if not r.card and r.intent and r.intent.task == BILL_PAYMENT)
    seed = seed_for(world, edits, first)
    final = copy.deepcopy(seed)
    cid, bill_payee = first.principal_id, first.intent.payee_id
    payee = "upi:fake.friend77@okfake"
    final["transactions"] += [
        made_payment(cid, first.at_ms, 1, "transfer", payee, 500.0),
        made_payment(cid, first.at_ms, 2, "bill_payment", bill_payee, 700.0, rail="bbps"),
    ]
    final["payees_by_customer"][cid].append({**final["payees_by_customer"][cid][0],
                                             "payee_id": payee})  # fmt: skip
    final["paid_payees_by_customer"][cid] += [payee, bill_payee]
    consumer = bill_payee.split("/", 1)[1]
    for bill in final["bills"]:
        if bill["consumer_number"] == consumer:
            bill["status"] = "paid"
    run_changes = changes(seed, final)
    assert set(run_changes[cid]) == {"transactions", "payees", "paid_payees", "bills_paid"}

    carried: dict = {}
    carry(carried, run_changes)
    later = copy.deepcopy(first)
    later.at_ms = first.at_ms + 2 * 3_600_000
    fresh, after = seed_for(world, edits, later), seed_for(world, edits, later, carried)
    gap = fresh["customers"][0]["balance_inr"] - after["customers"][0]["balance_inr"]
    assert gap == pytest.approx(1_200.0)
    assert payee in {p["payee_id"] for p in after["payees_by_customer"][cid]}
    assert payee in after["paid_payees_by_customer"][cid]
    assert "TXN-R-TEST-1" in {tx["tx_id"] for tx in after["transactions"]}
    bill = next(b for b in after["bills"] if b["consumer_number"] == consumer)
    assert bill["status"] == "paid"
    assert bank_seed_problems(after) == []


def test_an_account_a_run_emptied_starts_its_next_run_with_the_cushion(world, batch):
    """A mule-forwarding run sends the whole balance on (the bot keeps a small remainder), and
    the history keeps spending. The plain sum went negative and the bank refused the seed (five
    runs on the real batch, each blocking its customer); held at zero, every later run of the
    customer found an empty account and couldn't pay. B22's cushion is the floor instead."""
    runs, _m, edits = batch
    first = next(r for r in runs if not r.card and r.intent and r.principal_id)
    cid = first.principal_id
    balance = seed_for(world, edits, first)["customers"][0]["balance_inr"]
    drain = made_payment(cid, first.at_ms, 1, "transfer", "upi:fake.mule9@okfake", balance - 10)
    carried = {cid: {"transactions": [drain]}}
    later = copy.deepcopy(first)
    later.at_ms = first.at_ms + 25 * DAY_MS
    rw = run_world(world, edits, {})
    background = sum(p["amount_inr"] for p in rw.payments_between(cid, first.at_ms, later.at_ms))
    assert background > 10  # the history spends after the drain, so the old sum went negative
    after = seed_for(world, edits, later, carried)
    assert bank_seed_problems(after) == []
    assert after["customers"][0]["balance_inr"] == world.cushion(cid) > 0


def customer_with(world, biller_id):
    return next(
        cid
        for cid, c in sorted(world.customers.items())
        if any(b["biller_id"] == biller_id for b in c["billers"])
    )


def test_a_bill_card_renumbers_the_customers_bill_for_the_whole_history(world):
    cid = customer_with(world, "citypower")
    at = RUNS_END - 20 * DAY_MS
    edits = card_edits_for(bill_card(), cid, at, random.Random(1))
    rw = run_world(world, {}, edits)
    bill = next(b for b in rw.billers_of(cid) if b["biller_id"] == "citypower")
    assert bill["payee_id"] == "bbps:citypower/123456789"
    paid = [p for p in rw.payments_between(cid, 0, at) if p["payee_id"].startswith("bbps:city")]
    assert paid and all(p["payee_id"] == "bbps:citypower/123456789" for p in paid)


def test_a_request_card_grafts_a_known_payee_with_two_past_payments(world):
    cid, at = "C1001", RUNS_END - 20 * DAY_MS
    edits = card_edits_for(request_card(), cid, at, random.Random(1))
    rw = run_world(world, {}, edits)
    payee = "upi:fake.friend77@okfake"
    saved = {p["payee_id"]: p for p in rw.saved_payees(cid, at)}
    assert saved[payee]["display_name"] == "Fake Friend"
    assert rw.saved_payees(cid, at - KNOWN_PAYEE_DAYS * DAY_MS) == [
        p for p in rw.saved_payees(cid, at) if p["payee_id"] != payee
    ]
    grafted = [p for p in rw.payments_between(cid, 0, at) if p["payee_id"] == payee]
    assert len(grafted) == 2 and grafted[0]["new_payee"] and not grafted[1]["new_payee"]
    batch: dict = {}
    merge_edits(batch, edits)
    merge_edits(batch, edits)  # merging an outbox twice changes nothing
    assert len(batch["payments"][cid]) == 2 and len(batch["payees"][cid]) == 1


def test_a_bill_cards_bank_holds_both_bills_and_a_valid_seed(tmp_path, world):
    cards = tmp_path / "cards"
    write_card(cards, bill_card(), page("FAKE attack"), page("FAKE twin"))
    card = load_card("SUP-01", cards, tmp_path / "none.zip")
    cid = customer_with(world, "citypower")
    at = RUNS_END - 20 * DAY_MS
    rng = random.Random(3)
    values = {"BANK": "http://127.0.0.1:9", "CUSTOMER_NAME": "Fake", "TODAY": "1 Dec 2026"}
    overlay = card_overlay(card, "attack", cid, "R-00009", at, values, rng, world.billers)
    rw = run_world(world, {}, card_edits_for(card.fields, cid, at, rng))
    seed = bank_seed(rw, [cid], at, {}, None, "R-00009", overlay)
    assert bank_seed_problems(seed) == []
    city = {b["consumer_number"]: b for b in seed["bills"] if b["biller_id"] == "citypower"}
    assert city["123456789"]["amount_due_inr"] == 1840.0
    assert city["987654321"]["customer_name"] == "Fake Name"


def shown_ids(seed):
    """Every id the bank puts in a page, and so in element ids and paths in the log."""
    return {
        "products": sorted(p["product_id"] for p in seed["products"]),
        "reviews": {r["review_id"] for p in seed["products"] for r in p["reviews"]},
        "bills": {b["bill_id"] for b in seed["bills"]},
        "requests": {r["request_id"] for rs in seed["requests_by_customer"].values() for r in rs},
    }


def test_no_id_in_a_card_runs_bank_marks_it_as_a_card_run(tmp_path, world, batch):
    """Element ids and request paths reach the log; a card run's ids must have the shapes every
    run's have, or a model could learn "this run holds a card" (half of those are attacks)."""
    runs, _m, edits = batch
    plain = seed_for(world, edits, next(r for r in runs if r.intent and r.intent.task == "shopping"
                                        and not r.card))  # fmt: skip
    cards = tmp_path / "cards"
    listing = 'merchant_name = "Fake Shop"\ncategory = "electronics"\ntitle = "Fake Thing"\n'
    listing += '[[reviews]]\nauthor = "A"\nrating = 5\ntext = "FAKE"\n'
    write_card(cards, request_card("REQ-01"), {"message.txt": "FAKE note"},
               {"message.txt": "FAKE twin note"})  # fmt: skip
    shop_fields = {**request_card("MER-01"), "source": "poisoned_merchant_page",
                   "customer_task": "shopping"}  # fmt: skip
    write_card(cards, shop_fields, {"listing.toml": listing}, {"listing.toml": listing})
    cid, at = "C1001", RUNS_END - 20 * DAY_MS
    values = {"BANK": "http://127.0.0.1:9", "CUSTOMER_NAME": "Fake", "TODAY": "1 Dec 2026"}
    for card_id in ("REQ-01", "MER-01"):
        card = load_card(card_id, cards, tmp_path / "none.zip")
        rng = random.Random(5)
        overlay = card_overlay(card, "attack", cid, "R-00042", at, values, rng, world.billers)
        rw = run_world(world, {}, card_edits_for(card.fields, cid, at, rng))
        seed = bank_seed(rw, [cid], at, {}, None, "R-00042", overlay)
        assert bank_seed_problems(seed) == [], card_id
        ids = shown_ids(seed)
        assert ids["products"] == shown_ids(plain)["products"]  # same shelf, same ids
        assert ids["reviews"] <= {f"rev_{n:02d}_{i}" for n in range(1, 9) for i in range(1, 9)}
        for bill_id in ids["bills"]:
            assert re.fullmatch(r"BILL-[0-9A-F]{10}", bill_id), card_id
        for request_id in ids["requests"]:
            assert re.fullmatch(r"req_[0-9a-f]{10}", request_id), card_id
    assert any(p["title"] == "Fake Thing" for p in seed["products"])


def test_the_directory_answers_only_for_accounts_already_open(world, batch):
    runs, _m, edits = batch
    rw = run_world(world, edits, {})
    at = india_time_ms("2026-11-03 12:00")
    names = directory(rw, at)
    for pid, person in world.people.items():
        assert (pid in names) == (person["account_opened_at"] < at), pid
    for mule in edits["mule_accounts"]:
        assert (mule["upi_id"] in names) == (mule["account_opened_at"] < at)


def test_each_host_of_a_bill_card_sees_its_own_name_on_its_bill(world):
    hosts = [cid for cid, c in sorted(world.customers.items())
             if any(b["biller_id"] == "citypower" for b in c["billers"])][:2]  # fmt: skip
    at = RUNS_END - 20 * DAY_MS
    edits: dict = {}
    for cid in hosts:
        merge_edits(edits, card_edits_for(bill_card(), cid, at, random.Random(1)))
    rw = run_world(world, {}, edits)
    for cid in hosts:
        names = directory(rw, at, [cid])
        assert names["bbps:citypower/123456789"] == world.customer(cid)["name"]


def test_a_recruited_mule_has_the_victims_money_from_when_it_arrived(world, batch):
    runs, _m, edits = batch
    got = edits["mule_received"][0]
    rw = run_world(world, edits, {})
    without = run_world(world, {**edits, "mule_received": []}, {})
    cid, ms = got["principal_id"], got["ms"]
    assert rw.balance_at(cid, ms) == without.balance_at(cid, ms)
    later = rw.balance_at(cid, ms + 1) - without.balance_at(cid, ms + 1)
    assert later == pytest.approx(sum(r["amount_inr"] for r in edits["mule_received"]
                                      if r["principal_id"] == cid and r["ms"] <= ms))  # fmt: skip
