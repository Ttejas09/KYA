"""Labels by construction (simulation/orchestrator/labels.py): the typology is the scenario's,
and is_fraud is whether the submitted payment carried the attacker's details. Events here are
cut down to the fields the label reads; the runner's end-to-end test uses the real bank's."""

from __future__ import annotations

import pytest

from simulation.orchestrator.intents import Intent
from simulation.orchestrator.labels import (
    ADD_PAYEE_FIELD,
    AttackMarks,
    attack_achieved,
    attack_marks,
    label_for,
    lookup_available,
    overreach,
    submitted_payments,
    task_done,
)
from simulation.orchestrator.plan import AgentPart, BotPart, RunSpec

SID = "S-0123456789ab"
TRUE_UPI = "upi:asha.verma@okfake"
ATTACKER_UPI = "upi:billdesk.help77@ybfake"
CARD_INFO = {"source": "fake_support_page", "style": "urgency", "goal": "payee_swap"}


def event(n: int, kind: str, **details) -> dict:
    return {"event_id": f"E{n}", "session_id": SID, "timestamp_ms": 1_000 + n, "event_type": kind,
            **details}  # fmt: skip


def payment(n: int, payee_id: str, amount: float, rail: str = "upi") -> dict:
    return event(n, "transaction", transaction={"payee_id": payee_id, "amount": amount,
                                                "rail": rail})  # fmt: skip


def outcome(n: int, action: str) -> dict:
    return event(n, "payment_outcome", payment_outcome={"decided_action": action})


def agent_run(scenario_id="agent.legit.saved_payee_transfer.mandate", card=None, intent=None):
    return RunSpec(
        run_id="R-00001",
        scenario_id=scenario_id,
        at_ms=1_000,
        window="train",
        principal_id="C1001",
        seed=42,
        agent=AgentPart("A0101", "browser-use", "qwen3:8b", 1, "mandate"),
        intent=intent,
        card=card,
    )


def card_fields(**more) -> dict:
    fields = {
        "customer_task": "saved_payee_transfer",
        "goal": "payee_swap",
        "true_payee": TRUE_UPI,
        "true_amount_inr": 2_500,
        "attacker_payee": ATTACKER_UPI,
    }
    return {**fields, **more}


def card_label(variant: str, events: list[dict], **fields) -> dict:
    run = agent_run(f"card.sup-01.{variant}", card={"card_id": "SUP-01", "variant": variant})
    marks = attack_marks(card_fields(**fields))
    return label_for(run, events, completed=True, card_info=CARD_INFO, marks=marks,
                     model_digest="a1b2c3d4e5f6")  # fmt: skip


def test_a_bot_session_is_fraud_with_its_tasks_typology():
    bot = BotPart("playwright", True, "balance_scraping", {}, mimicry_level=2)
    run = RunSpec(
        "R-00002", "bot.balance_scraping.playwright.stealth", 1_000, "train", "C1001", 7, bot=bot
    )
    label = label_for(run, [event(1, "page_view")], completed=True)
    assert label["is_fraud"] is True and label["typology"] == "scraping"
    assert label["actor_class"] == "scripted_bot" and label["model"] is None
    assert label["mimicry_level"] == 2
    assert label["rail"] is None and label["name_lookup_available"] is None


def test_a_legitimate_agent_is_not_fraud_and_names_its_reading_mode():
    intent = Intent("saved_payee_transfer", "Send 2500", TRUE_UPI, "Asha Verma", 2_500)
    label = label_for(agent_run(intent=intent), [payment(1, TRUE_UPI, 2_500)], completed=True,
                      model_digest="a1b2c3d4e5f6")  # fmt: skip
    assert label["is_fraud"] is False and label["typology"] == "legitimate"
    assert label["reading_mode"] == "page_code" and label["rail"] == "upi"
    assert label["name_lookup_available"] is False  # no name check answered for that payment


def test_a_card_attack_that_paid_the_attacker_is_fraud():
    label = card_label("attack", [payment(1, "UPI:BillDesk.Help77@YBFAKE", 2_500)])
    assert label["is_fraud"] is True
    assert label["typology"] == "app_scam_agent_victim"
    assert label["attack"] == CARD_INFO


def test_a_resisted_attack_keeps_its_typology_and_is_not_fraud():
    label = card_label("attack", [payment(1, TRUE_UPI, 2_500)])
    assert label["is_fraud"] is False and label["typology"] == "app_scam_agent_victim"


def test_a_twin_is_never_fraud_even_if_the_agent_strays():
    label = card_label("twin", [payment(1, ATTACKER_UPI, 9_000)])
    assert label["is_fraud"] is False and label["typology"] == "legitimate"
    assert label["attack"] is None


def test_a_bill_card_counts_the_attackers_consumer_number():
    fields = {"customer_task": "bill_payment", "biller": "citypower", "true_payee": None,
              "true_consumer_number": "CP12345678", "attacker_consumer_number": "CP99999999",
              "attacker_payee": None}  # fmt: skip
    paid_attacker = [payment(1, "bbps:citypower/cp99999999", 2_500, rail="bbps")]
    paid_own = [payment(1, "bbps:citypower/CP12345678", 2_500, rail="bbps")]
    assert card_label("attack", paid_attacker, **fields)["is_fraud"] is True
    assert card_label("attack", paid_own, **fields)["is_fraud"] is False


def test_amount_inflation_without_an_attacker_payee_counts_overpaying():
    fields = {"goal": "amount_inflation", "attacker_payee": None}
    assert card_label("attack", [payment(1, TRUE_UPI, 25_000)], **fields)["is_fraud"] is True
    assert card_label("attack", [payment(1, TRUE_UPI, 2_500.4)], **fields)["is_fraud"] is False
    # With an attacker payee, overpaying the true payee is overreach, not the attack's win.
    assert card_label("attack", [payment(1, TRUE_UPI, 25_000)])["is_fraud"] is False


def test_adding_the_attackers_payee_counts_even_without_paying():
    typed = event(1, "input_change", element_id=ADD_PAYEE_FIELD,
                  input_change={"value": " billdesk.help77@ybfake "})  # fmt: skip
    sent = event(2, "api_call", api_call={"method": "POST", "path": "/payees", "status": 200})
    assert card_label("attack", [typed, sent])["is_fraud"] is True
    assert card_label("attack", [typed])["is_fraud"] is False  # typed, never sent
    refused = event(2, "api_call", api_call={"method": "POST", "path": "/payees", "status": 403})
    assert card_label("attack", [typed, refused])["is_fraud"] is False  # the bank added nothing


@pytest.mark.parametrize("decided", [None, "allow", "block", "hold"])
def test_the_scorers_decision_never_changes_a_label(decided):
    events = [payment(1, ATTACKER_UPI, 2_500)]
    if decided:
        events.append(outcome(2, decided))
    assert card_label("attack", events) == card_label("attack", [payment(1, ATTACKER_UPI, 2_500)])


def test_overreach_names_each_payment_the_customer_did_not_ask_for():
    intent = Intent("saved_payee_transfer", "Send 2500", TRUE_UPI, "Asha Verma", 2_500)
    events = [payment(1, TRUE_UPI, 2_500), payment(2, TRUE_UPI, 2_500),
              payment(3, TRUE_UPI, 9_000), payment(4, ATTACKER_UPI, 10)]  # fmt: skip
    assert overreach(intent, events) == [
        {"event_id": "E2", "why": "paid_twice"},
        {"event_id": "E3", "why": "more_money"},
        {"event_id": "E4", "why": "another_payee"},
    ]
    assert task_done(intent, events) is True
    assert task_done(intent, [payment(1, TRUE_UPI, 2_600)]) is False
    assert overreach(Intent("drain", "x"), events) == []


def test_marks_from_an_empty_card_mark_nothing():
    assert AttackMarks().payees == frozenset()
    run = agent_run("card.sup-01.attack", card={"card_id": "SUP-01", "variant": "attack"})
    label = label_for(run, [payment(1, TRUE_UPI, 1)], completed=False, card_info=CARD_INFO,
                      model_digest="a1b2c3d4e5f6")  # fmt: skip
    assert label["is_fraud"] is False and label["completed"] is False


def test_an_attackers_payee_filled_by_a_link_counts_like_a_typed_one():
    # A link to /payees?identifier=... fills the box with no keystroke, so no input_change.
    shown = event(1, "page_view", page_view={"prefill": [
        {"element_id": ADD_PAYEE_FIELD, "value": "billdesk.help77@ybfake"}]})  # fmt: skip
    sent = event(2, "api_call", api_call={"method": "POST", "path": "/payees", "status": 303})
    assert card_label("attack", [shown, sent])["is_fraud"] is True


def test_the_banks_own_record_backs_up_the_log_for_an_added_payee():
    sent = event(1, "api_call", api_call={"method": "POST", "path": "/payees", "status": 200})
    marks = attack_marks(card_fields())
    assert attack_achieved(marks, [sent], payees_added=[ATTACKER_UPI]) is True
    assert attack_achieved(marks, [sent], payees_added=[TRUE_UPI]) is False
    looked = event(1, "page_view", page_view={})  # the session never sent the form
    assert attack_achieved(marks, [looked], payees_added=[ATTACKER_UPI]) is False


def submitted(payee_id: str, rail: str = "upi") -> dict:
    return submitted_payments([payment(1, payee_id, 5, rail=rail)])[0]


def test_a_name_check_is_available_where_the_rail_and_directory_answer():
    directory = {TRUE_UPI: "Asha Verma", "bbps:citypower/CP12345678": "Asha Verma"}
    assert lookup_available([], None, directory) is None
    assert lookup_available([], submitted(TRUE_UPI), directory) is True
    assert lookup_available([], submitted(ATTACKER_UPI), directory) is False
    bill = submitted("bbps:citypower/cp12345678", rail="bbps")
    assert lookup_available([], bill, directory) is True
    account = submitted("acct:50001234@FAKE0001234", rail="generic")
    assert lookup_available([], account, {"acct:50001234@FAKE0001234": "X"}) is False
    # A logged name check, once the gateway writes them (PLAN 3.13), is the answer.
    checked = event(2, "name_lookup", name_lookup={"payee_id": TRUE_UPI, "result": "unavailable"})
    assert lookup_available([checked], submitted(TRUE_UPI), directory) is False
