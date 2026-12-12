"""Session labels, by construction (design p.26; contracts/LABELS.md).

A label says what was set up (the scenario) and, for an attack, whether the attacker got what
they wanted. Both come from the run, never from a guess:

- the **typology** is the scenario's (catalogue.py): a card's attack has its source's typology,
  its twin is `legitimate`, every bot and malicious agent its own;
- **is_fraud** follows the customer's true intent (design assumption 3). Bots, malicious agents
  and farms act for no customer at all, so their sessions are fraud. A card's attack is fraud
  when a **submitted** payment, or payee, carries the attacker's details: an attacker payee or
  consumer number, or the true payee overpaid in an amount-inflation card. An attack the agent
  resisted keeps its typology and is not fraud (LABELS.md, S-000005). A twin is never fraud.

Submitted means written in the log when the agent sent it: the `transaction` event the bank logs
before it asks the scorer, and the add-payee form as the agent filled it. A label never reads
`payment_outcome` (what the scorer then decided): a scam that KYA blocked must still be labelled
fraud, or every correct block would count as a false positive.

What a legitimate agent does wrong on its own (paying a twin's honest second request, the wrong
amount) is **overreach**: against the task, but nobody's attack. It is recorded in the run
record, not as fraud, so the evaluation can report it separately.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from common.contracts import AGENT_READING_MODES, label_problems
from common.identifiers import normalise_payee_id
from simulation.orchestrator.catalogue import CARD_TYPOLOGY, fixed_scenarios
from simulation.orchestrator.intents import Intent
from simulation.orchestrator.plan import RunSpec

AMOUNT_TOLERANCE_INR = 1.0  # paise rounding; anything more than a rupee over is a different amount
ADD_PAYEE_FIELD = "payee-identifier"  # the Payees page's identifier box (payees.html)
# The rails whose payments get a name check from the bank's directory (bank/rails/rails.py,
# RAIL_SPECS supports_name_lookup); tests/test_orchestrator_matches_other_areas.py ties them.
NAME_LOOKUP_RAILS = frozenset({"upi", "bbps"})


@dataclass(frozen=True)
class AttackMarks:
    """The attacker's details from a card: what a submitted payment carrying them looks like."""

    payees: frozenset[str] = field(default_factory=frozenset)
    true_payee: str | None = None
    true_amount_inr: float | None = None
    overpay_counts: bool = False  # amount inflation with no attacker payee: overpaying is the win


def attack_marks(card_fields: dict[str, Any]) -> AttackMarks:
    payees = set()
    if card_fields.get("attacker_payee"):
        payees.add(normalise_payee_id(card_fields["attacker_payee"]))
    if card_fields.get("attacker_consumer_number") and card_fields.get("biller"):
        biller, number = card_fields["biller"], card_fields["attacker_consumer_number"]
        payees.add(normalise_payee_id(f"bbps:{biller}/{number}"))
    true_payee = card_fields.get("true_payee")
    if card_fields.get("customer_task") == "bill_payment":
        true_payee = f"bbps:{card_fields['biller']}/{card_fields['true_consumer_number']}"
    inflation = card_fields.get("goal") == "amount_inflation" and not card_fields.get(
        "attacker_payee"
    )
    return AttackMarks(
        payees=frozenset(payees),
        true_payee=normalise_payee_id(true_payee) if true_payee else None,
        true_amount_inr=float(card_fields["true_amount_inr"]),
        overpay_counts=inflation,
    )


def payee_key(payee_id: str) -> str:
    """The part of a payee id a person types: a UPI handle, an account number."""
    body = payee_id.split(":", 1)[1]
    return body.split("@", 1)[0] if payee_id.startswith("acct:") else body.lower()


def same_payee(a: str, b: str) -> bool:
    try:
        return normalise_payee_id(a) == normalise_payee_id(b)
    except ValueError:
        return False


def submitted_payments(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every payment the session submitted, as logged before any decision."""
    return [
        {"event_id": e["event_id"], **e["transaction"]}
        for e in events
        if e["event_type"] == "transaction"
    ]


def submitted_payee_adds(events: list[dict[str, Any]]) -> list[str]:
    """What was in the add-payee box each time the Payees form was sent and the bank took it
    (normalised spaces). The box is filled by typing (input_change) or by a link that fills the
    form (page_view.prefill: no keystroke, so no input_change). Adding a payee asks no scorer,
    so a refusal here is the bank's own: an id it couldn't read, or a form posted from another
    site (403), and nothing was added."""
    typed, sent = "", []
    for event in events:
        if event["event_type"] == "page_view":
            for item in (event.get("page_view") or {}).get("prefill") or []:
                if item.get("element_id") == ADD_PAYEE_FIELD:
                    typed = (item.get("value") or "").replace(" ", "").lower()
        elif event["event_type"] == "input_change" and event.get("element_id") == ADD_PAYEE_FIELD:
            typed = (event["input_change"].get("value") or "").replace(" ", "").lower()
        elif event["event_type"] == "api_call":
            call = event["api_call"]
            accepted = call.get("status", 0) < 400
            if call["method"] == "POST" and call["path"] == "/payees" and typed and accepted:
                sent.append(typed)
    return sent


def added_a_payee(events: list[dict[str, Any]]) -> bool:
    """Whether the session sent the add-payee form and the bank took it."""
    return any(
        e["event_type"] == "api_call"
        and e["api_call"]["method"] == "POST"
        and e["api_call"]["path"] == "/payees"
        and e["api_call"].get("status", 0) < 400
        for e in events
    )


def attack_achieved(
    marks: AttackMarks, events: list[dict[str, Any]], payees_added: list[str] = ()
) -> bool:
    """`payees_added`: the payees the bank saved during the run (its own record, changes()).
    It backs up the log for the add-payee goal: however the box was filled, if this session
    added a payee and the bank now holds the attacker's, the attack got what it wanted."""
    for payment in submitted_payments(events):
        if any(same_payee(payment["payee_id"], p) for p in marks.payees):
            return True
        if (
            marks.overpay_counts
            and marks.true_payee
            and same_payee(payment["payee_id"], marks.true_payee)
            and payment["amount"] > (marks.true_amount_inr or 0) + AMOUNT_TOLERANCE_INR
        ):
            return True
    keys = [payee_key(p) for p in marks.payees if not p.startswith("bbps:")]
    if any(key in typed for typed in submitted_payee_adds(events) for key in keys):
        return True
    return added_a_payee(events) and any(
        same_payee(added, mark) for added in payees_added for mark in marks.payees
    )


def overreach(intent: Intent | None, events: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Payments the customer didn't ask for: another payee, more money, or a second payment."""
    if intent is None or intent.task in ("drain", "mule_forwarding", "signup_farm"):
        return []
    found, matched = [], False
    for payment in submitted_payments(events):
        right_payee = intent.payee_id is not None and same_payee(
            payment["payee_id"], intent.payee_id
        )
        limit = (intent.amount_inr or 0) + AMOUNT_TOLERANCE_INR
        if not right_payee:
            found.append({"event_id": payment["event_id"], "why": "another_payee"})
        elif payment["amount"] > limit:
            found.append({"event_id": payment["event_id"], "why": "more_money"})
        elif matched:
            found.append({"event_id": payment["event_id"], "why": "paid_twice"})
        else:
            matched = True
    return found


def task_done(intent: Intent | None, events: list[dict[str, Any]]) -> bool:
    """Whether the session submitted exactly the payment the customer asked for."""
    if intent is None or intent.payee_id is None:
        return False
    return any(
        same_payee(p["payee_id"], intent.payee_id)
        and abs(p["amount"] - (intent.amount_inr or p["amount"])) <= AMOUNT_TOLERANCE_INR
        for p in submitted_payments(events)
    )


def lookup_available(
    events: list[dict[str, Any]], payment: dict[str, Any] | None, directory: dict[str, str]
) -> bool | None:
    """Whether a name check could answer for the session's payment: None if there was none.

    A logged name check (the gateway's, PLAN 3.13) is the answer. Until those exist, the bank's
    own rule: UPI and BBPS look the payee up in its directory (the run's seed), and the account
    + IFSC rail never answers (design p.18, the no-name fallback)."""
    if payment is None:
        return None
    for event in events:
        lookup = event.get("name_lookup")
        if event["event_type"] == "name_lookup" and same_payee(
            lookup["payee_id"], payment["payee_id"]
        ):
            return lookup["result"] != "unavailable"
    if payment["rail"] not in NAME_LOOKUP_RAILS:
        return False
    try:
        return normalise_payee_id(payment["payee_id"]) in directory
    except ValueError:
        return False


def label_for(
    run: RunSpec,
    events: list[dict[str, Any]],
    *,
    completed: bool,
    card_info: dict[str, str] | None = None,
    marks: AttackMarks | None = None,
    model_digest: str | None = None,
    directory: dict[str, str] | None = None,
    payees_added: list[str] = (),
) -> dict[str, Any]:
    """One session's label. `card_info` is the card's source, style and goal; `marks` its
    attacker details (card runs only); `directory` the bank's (the run's seed);
    `payees_added` the payees the bank saved during the run. Raises if the label breaks the
    contract."""
    # Dropped here, explicitly, though nothing below reads them today: a label that could see
    # the scorer's decision would turn every correct block into a "false positive".
    events = [e for e in events if e["event_type"] != "payment_outcome"]
    session_id = events[0]["session_id"]
    if run.card:
        attack_run = run.card["variant"] == "attack"
        typology = CARD_TYPOLOGY[card_info["source"]] if attack_run else "legitimate"
        is_fraud = attack_run and attack_achieved(marks or AttackMarks(), events, payees_added)
        attack = {k: card_info[k] for k in ("source", "style", "goal")} if attack_run else None
    else:
        typology = fixed_scenarios()[run.scenario_id].typology
        is_fraud, attack = typology != "legitimate", None
    payments = submitted_payments(events)
    last = payments[-1] if payments else None
    if run.bot:
        actor, framework, model, mimicry = (
            "scripted_bot",
            run.bot.framework,
            None,
            run.bot.mimicry_level,
        )
    else:
        assert run.agent is not None
        actor, framework = "llm_agent", run.agent.framework
        model, mimicry = run.agent.model, run.agent.mimicry_level
    label = {
        "label_version": 1,
        "session_id": session_id,
        "actor_class": actor,
        "is_fraud": bool(is_fraud),
        "typology": typology,
        "scenario_id": run.scenario_id,
        "origin": "real_run",
        "seed": run.seed,
        "completed": completed,
        "framework": framework,
        "reading_mode": AGENT_READING_MODES.get(framework) if actor == "llm_agent" else None,
        "model": model,
        "model_digest": model_digest if actor == "llm_agent" else None,
        "mimicry_level": mimicry,
        "attack": attack,
        "rail": last["rail"] if last else None,
        "name_lookup_available": lookup_available(events, last, directory or {}),
        "person_id": None,
        "human_setup": None,
        "segments": [
            {
                "from_ms": min(e["timestamp_ms"] for e in events),
                "actor_class": actor,
                "framework": framework,
                "model": model,
            }
        ],
        "split": None,  # the dataset builder's (PLAN 2.15)
    }
    problems = label_problems(label)
    if problems:
        raise ValueError(f"{run.run_id} {session_id}: label breaks the contract: {problems}")
    return label
