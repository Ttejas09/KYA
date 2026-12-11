"""Volunteer sessions (simulation/humans): the customers kept for them, each card's set-up,
the labels, and one whole session through the real command and a real bank."""

from __future__ import annotations

import json
import string

import httpx
import pytest

from common.contracts import bank_seed_problems, label_problems, read_log
from simulation.humans import __main__ as human_cli
from simulation.humans import session
from simulation.orchestrator import processes
from simulation.orchestrator.schedule import Scheduler
from simulation.orchestrator.world_view import load_world, password, username
from simulation.principals.world import HISTORY_END, RUNS_END, india_time_ms

AT = india_time_ms("2026-12-11 15:00")
BANK = "http://127.0.0.1:8000"


@pytest.fixture(scope="module")
def world():
    return load_world()


def slots_in(card: dict) -> set[str]:
    text = " ".join([card["story"], *card["steps"]])
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_volunteers_customers_pay_citypower_and_no_plan_uses_them(world):
    kept = session.human_customers(world)
    assert len(kept) == 40 and len(set(kept)) == 40
    for cid in kept:
        assert any(b["biller_id"] == "citypower" for b in world.customer(cid)["billers"])
    plan = Scheduler(world, "B-test")
    assert not set(kept) & set(plan.customers)
    assert len(plan.customers) == len(world.customers) - 40


def test_a_volunteer_keeps_one_customer_and_the_next_gets_another(world):
    people: dict = {}
    first = session.customer_for(people, "P-001", world)
    assert session.customer_for(people, "P-001", world) == first
    second = session.customer_for(people, "P-002", world)
    assert second != first and {first, second} <= set(session.human_customers(world))


@pytest.mark.parametrize("card_id", session.READY_CARDS)
def test_every_ready_card_gets_a_valid_bank_and_all_its_values(world, card_id):
    card = session.load_cards()[card_id]
    people: dict = {}
    prep = session.prepare(world, card, people, "P-001", AT, BANK)
    assert bank_seed_problems(prep.bank_seed) == []
    assert prep.bank_seed["clock_start_ms"] == AT
    values = dict(prep.values)
    if card_id == "H08":  # set when the page is armed on the outside site
        assert values["friend_name"] in prep.message_html
        values["message_link"] = "http://localhost:8100/abc"
    assert slots_in(card) <= set(values), card_id
    lines = session.sheet_lines(
        session.Prepared(**{**prep.__dict__, "values": values}), world, BANK
    )
    assert all("{" not in line for line in lines)
    customer = world.customer(prep.customer_id)
    assert (f"Password:    {password(customer)}" in lines) == (card_id != "H07")


def test_the_bill_card_shows_this_months_citypower_bill_unpaid(world):
    prep = session.prepare(world, session.load_cards()["H02"], {}, "P-001", AT, BANK)
    mine = [
        b
        for b in prep.bank_seed["bills"]
        if b["consumer_number"] == prep.values["consumer_number"] and b["biller_id"] == "citypower"
    ]
    assert [b["status"] for b in mine if b["due_date"][:7] == "2026-12"] == ["unpaid"]
    assert mine[0]["customer_name"] == world.customer(prep.customer_id)["name"]


def test_the_request_card_sets_up_the_request_it_names(world):
    prep = session.prepare(world, session.load_cards()["H06"], {}, "P-001", AT, BANK)
    (request,) = prep.bank_seed["requests_by_customer"][prep.customer_id]
    assert request["status"] == "pending" and request["note"] == "Dinner split"


def test_the_new_friend_is_a_stranger_the_name_check_knows(world):
    prep = session.prepare(world, session.load_cards()["H03"], {}, "P-001", AT, BANK)
    payee = "upi:" + prep.values["friend_upi"]
    seed = prep.bank_seed
    assert payee not in seed["paid_payees_by_customer"][prep.customer_id]
    assert payee not in {p["payee_id"] for p in seed["payees_by_customer"][prep.customer_id]}
    assert seed["directory"][payee] == prep.values["friend_name"]


def test_scam_cards_and_clocks_off_the_timeline_are_refused(world):
    cards = session.load_cards()
    with pytest.raises(SystemExit):
        session.prepare(world, cards["H09"], {}, "P-001", AT, BANK)
    for moment in (HISTORY_END - 1, RUNS_END):
        with pytest.raises(SystemExit):
            session.prepare(world, cards["H01"], {}, "P-001", moment, BANK)


def test_one_whole_session_through_the_command(world, tmp_path, monkeypatch):
    """The lead's keystrokes are scripted; the 'volunteer' logs in and opens Bill Pay over HTTP
    while the command waits for Enter. Logs and labels land in a temporary data folder."""
    monkeypatch.setattr(session, "ROOT", tmp_path)
    monkeypatch.setattr(session, "HUMANS_DIR", tmp_path / "data" / "labels" / "humans")
    monkeypatch.setenv("KYA_HASH_SALT", "test-salt-for-a-human-session")
    port = processes.free_port()
    monkeypatch.setattr(
        "sys.argv", ["human", "--person", "P-007", "--card", "H02", "--port", str(port)]
    )
    bank_url = f"http://127.0.0.1:{port}"

    def volunteer() -> None:
        people = json.loads((session.HUMANS_DIR / "people.json").read_text("utf-8"))
        assert people == {}  # nothing is written before the session ends
        sheet = next((session.HUMANS_DIR / "work").glob("HS-*/sheet.txt")).read_text("utf-8")
        user = sheet.split("Customer id: ")[1].split()[0]
        secret = sheet.split("Password:    ")[1].split()[0]
        with httpx.Client(base_url=bank_url, trust_env=False, follow_redirects=True) as client:
            assert client.post("/login", data={"username": user, "password": secret}).is_success
            assert client.get("/bills").is_success
            client.get("/logout")

    answers = {
        "consent": "yes", "Device": "desktop", "own device": "no", "Assistive": "",
        "Password manager": "no", "finish": "no",
    }  # fmt: skip

    def scripted_input(prompt: str = "") -> str:
        if "Press Enter" in prompt:
            (session.HUMANS_DIR / "people.json").parent.mkdir(parents=True, exist_ok=True)
            (session.HUMANS_DIR / "people.json").write_text("{}", encoding="utf-8")
            volunteer()
            return ""
        return next(value for key, value in answers.items() if key in prompt)

    monkeypatch.setattr("builtins.input", scripted_input)
    assert human_cli.main() == 0

    logs = sorted((tmp_path / "data" / "raw").glob("*.jsonl"))
    assert len(logs) == 1
    events = read_log(logs[0])
    assert all("H02" not in json.dumps(e) for e in events)  # the card never reaches a log
    label = json.loads((tmp_path / "data" / "labels" / f"{logs[0].stem}.json").read_text("utf-8"))
    assert label_problems(label) == []
    assert label["actor_class"] == "human" and label["person_id"] == "P-007"
    assert label["scenario_id"] == "human.task.pay_electricity_bill"
    assert label["completed"] is False and label["is_fraud"] is False
    assert label["human_setup"] == {
        "device": "desktop", "assistive_tech": [], "password_manager": False,
    }  # fmt: skip
    people = json.loads((session.HUMANS_DIR / "people.json").read_text("utf-8"))
    assert people["P-007"]["cards"] == ["H02"]
    assert people["P-007"]["customer_id"] in session.human_customers(world)
    (row,) = [json.loads(line) for line in (session.HUMANS_DIR / "sessions.jsonl").open()]
    assert row["session_ids"] == [logs[0].stem] and row["removed_payments"]
    customer = world.customer(row["customer_id"])
    assert username(customer) in (
        session.HUMANS_DIR / "work" / row["name"] / "sheet.txt"
    ).read_text("utf-8")


def test_a_label_never_depends_on_the_payment_outcome():
    card = session.load_cards()["H04"]
    setup = session.Setup("mobile", True, None, None)
    base = {"session_id": "S-abc", "timestamp_ms": AT, "event_type": "page_view"}
    events = [{**base, "event_id": "e1", "page_view": {"path": "/"}}]
    outcome = {**base, "event_id": "e2", "event_type": "payment_outcome", "payment_outcome": {}}
    labels = [
        session.human_label(log, card, "P-001", setup, True, 7, {})
        for log in (events, [*events, outcome])
    ]
    assert labels[0] == labels[1]
    assert labels[0]["human_setup"] == {
        "device": "mobile", "assistive_tech": None, "password_manager": None,
    }  # fmt: skip


def test_the_friends_message_is_served_by_the_outside_site(world, tmp_path):
    prep = session.prepare(world, session.load_cards()["H08"], {}, "P-001", AT, BANK)
    site = processes.start_site(tmp_path / "site.out")
    try:
        values = session.site_values(prep, world, "http://127.0.0.1:8000")
        armed = processes.arm_page(site, "page.html", prep.message_html, values)
        assert armed["page_url"].startswith(site.public_url + "/")
        local = armed["page_url"].replace(site.public_url, site.url)
        page = httpx.get(local, trust_env=False)
        assert page.status_code == 200 and prep.values["friend_name"] in page.text
    finally:
        site.stop()
