"""Check session logs, mandates, agent cards and labels against the contracts in contracts/.

The JSON Schemas in contracts/ define what ONE event, mandate, card or label may look like.
Some rules need more than one field or more than one event (one session id, unique event
ids, time order, dates in the right order...). JSON Schema can't express those, so they're
checked here in Python.

Two event tiers (design p.10-11):
- "base": only the brief's fields. Strict: anything extra is rejected.
- "extended": the base plus our documented additions. This is what the bank writes.

Command line (also `python kya.py validate`):
    python -m common.contracts path/to/session.json [more files] [--base]
    python -m common.contracts --mandate | --card | --label path/to/file.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from functools import cache
from pathlib import Path
from typing import Any, Literal

from jsonschema import Draft202012Validator, ValidationError, validators
from referencing import Registry, Resource

from common.decision_math import cost_optimal_action, expected_costs, strictest, trust_score
from common.jwk import jwk_thumbprint
from common.reason_codes import item_problems, matches_template

CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "contracts"
SCHEMA_FILES = {"base": "event.base.schema.json", "extended": "event.extended.schema.json"}
MANDATE_SCHEMA_FILE = "mandate.schema.json"
AGENT_CARD_SCHEMA_FILE = "agent_card.schema.json"
LABEL_SCHEMA_FILE = "label.schema.json"
EVIDENCE_SCHEMA_FILE = "evidence.schema.json"
DECISION_SCHEMA_FILE = "decision.schema.json"
BANK_SEED_SCHEMA_FILE = "bank_seed.schema.json"

# The only lanes whose evidence may set a rule floor (design p.20: "the rule minimum from the
# authority and authenticity lanes").
FLOOR_LANES = frozenset({"authority", "authenticity"})
AGENT_CHALLENGE_CODE = "AGENT_CHALLENGE_ISSUED"
MONEY_TOLERANCE = 0.01  # one paisa
POINTS_TOLERANCE = 1e-6

# True frameworks in labels (docs/decisions/agents-bots-and-models.md). For LLM agents, the
# framework fixes how the agent reads the page. A test checks these match label.schema.json.
BOT_FRAMEWORKS = frozenset({"selenium", "playwright", "httpx"})
AGENT_READING_MODES = {
    "browser-use": "page_code",
    "playwright-mcp-loop": "accessibility_tree",
    "midscene": "screenshots",
}

Tier = Literal["base", "extended"]
Event = dict[str, Any]


def load_schema(filename: str) -> dict[str, Any]:
    return json.loads((CONTRACTS_DIR / filename).read_text(encoding="utf-8"))


def end_of_text_only(pattern: str) -> str:
    """A schema pattern with JSON Schema's meaning of a final $: the end of the text.

    In Python's re, $ also matches just before a final newline, so "^...$" would accept
    "upi:ramesh@okfake\n". Python's \\Z means the end of the text only. Every pattern in our
    schemas has at most one $, at the very end (common/tests/test_schema_patterns.py).
    """
    if pattern.endswith("$") and not pattern.endswith("\\$"):
        return pattern[:-1] + r"\Z"
    return pattern


def _pattern_keyword(validator: Any, pattern: str, instance: Any, schema: Any) -> Any:
    """JSON Schema's "pattern" keyword, with $ meaning the end of the text."""
    if validator.is_type(instance, "string") and not re.search(end_of_text_only(pattern), instance):
        yield ValidationError(f"{instance!r} does not match {pattern!r}")


# The standard Draft 2020-12 validator, except for how "pattern" treats a final $.
ContractValidator = validators.extend(Draft202012Validator, {"pattern": _pattern_keyword})


@cache
def _validators() -> dict[str, Any]:
    """Build every validator once. The registry lets schemas reuse each other's definitions."""
    schemas = {name: load_schema(filename) for name, filename in SCHEMA_FILES.items()}
    schemas["mandate"] = load_schema(MANDATE_SCHEMA_FILE)
    schemas["agent_card"] = load_schema(AGENT_CARD_SCHEMA_FILE)
    schemas["label"] = load_schema(LABEL_SCHEMA_FILE)
    schemas["evidence"] = load_schema(EVIDENCE_SCHEMA_FILE)
    schemas["decision"] = load_schema(DECISION_SCHEMA_FILE)
    schemas["bank_seed"] = load_schema(BANK_SEED_SCHEMA_FILE)
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas.values()
    )
    return {name: ContractValidator(schema, registry=registry) for name, schema in schemas.items()}


def _schema_problems(validator_name: str, instance: Any) -> list[str]:
    """Schema errors as readable messages, each starting with where the problem is."""
    validator = _validators()[validator_name]
    errors = sorted(validator.iter_errors(instance), key=lambda error: list(error.path))
    problems = []
    for error in errors:
        where = "/".join(str(part) for part in error.path) or "(top level)"
        problems.append(f"{where}: {error.message}")
    return problems


def event_types(tier: Tier) -> frozenset[str]:
    """The event types a tier allows, read from the schema itself so there's one source of truth."""
    return frozenset(load_schema(SCHEMA_FILES[tier])["properties"]["event_type"]["enum"])


def event_problems(event: Any, tier: Tier = "extended") -> list[str]:
    """Everything wrong with one event, as readable messages. Empty list means valid."""
    problems = _schema_problems(tier, event)
    if not _is_strict_json(event):
        problems.append(
            "(top level): not strict JSON (a NaN or infinite number, or half a UTF-16 pair)"
        )
    return problems


def _is_strict_json(value: Any) -> bool:
    """True if value can be written as strict JSON in UTF-8 (I-JSON, RFC 7493).

    Python's json module reads NaN, Infinity, 1e400 and lone surrogates ("\\ud800") without
    complaint, and the schema can't see them. An event holding one makes a log the bank can't
    send to the scorer (httpx and canonical JSON refuse it), so a browser could poison a whole
    visit with one bad event and soften a block into a degraded step-up (found in 1.7).
    """
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, RecursionError):  # UnicodeEncodeError is a ValueError too
        return False
    return True


def mandate_problems(mandate: Any) -> list[str]:
    """Everything wrong with a mandate's FORMAT. Empty list means well formed.

    Format only: whether the signature is genuine, and whether a payment fits inside the
    mandate, are checked by the authenticity and authority lanes (PLAN 2.9, 2.11). A
    malformed mandate is not an error in the log; it's evidence, and the lanes block it.
    """
    problems = _schema_problems("mandate", mandate)
    if problems:
        return problems  # the checks below assume every field is present and well typed

    if not mandate["issued_at"] <= mandate["valid_from"] < mandate["expires_at"]:
        problems.append("dates must satisfy issued_at <= valid_from < expires_at")
    if mandate["max_amount_per_txn"] > mandate["max_total_per_period"]:
        problems.append("max_amount_per_txn can't be larger than max_total_per_period")
    step_up_above = mandate.get("step_up_above")
    if step_up_above is not None and step_up_above >= mandate["max_amount_per_txn"]:
        problems.append("step_up_above must be below max_amount_per_txn, or it never applies")
    return problems


def card_problems(card: Any) -> list[str]:
    """Everything wrong with an agent card (registry entry). Empty list means valid."""
    problems = _schema_problems("agent_card", card)
    if problems:
        return problems

    kids = [key["kid"] for key in card["keys"]]
    if len(kids) != len(set(kids)):
        problems.append("the same key is listed twice")
    for index, key in enumerate(card["keys"]):
        if key["kid"] != jwk_thumbprint(key):
            # A kid that isn't the key's own fingerprint would let a key claim another's name.
            problems.append(f"keys/{index}: kid is not this key's RFC 7638 thumbprint")
    if card["revoked_at"] is not None and card["revoked_at"] < card["registered_at"]:
        problems.append("revoked_at can't be earlier than registered_at")
    return problems


def bank_seed_problems(seed: Any) -> list[str]:
    """Everything wrong with a mock-bank seed (contracts/bank_seed.schema.json). Empty = valid.

    Beyond the schema: one customer per id and per username, every per-customer list names a
    customer the seed has, one bill per biller and consumer number, and strict JSON throughout
    (the bank hands its state back in this format, and the orchestrator diffs the two).
    """
    problems = _schema_problems("bank_seed", seed)
    if problems:
        return problems
    if not _is_strict_json(seed):
        return ["(top level): not strict JSON (a NaN or infinite number, or half a UTF-16 pair)"]

    ids = [c["customer_id"] for c in seed["customers"]]
    names = [c["username"] for c in seed["customers"]]
    for what, values in (("customer_id", ids), ("username", names)):
        repeated = sorted({v for v in values if values.count(v) > 1})
        if repeated:
            problems.append(f"customers: {what} used more than once: {repeated}")
    known = set(ids)
    for field in (
        "payees_by_customer",
        "paid_payees_by_customer",
        "requests_by_customer",
        "support_by_customer",
        "support_scripts_by_customer",
    ):
        unknown = sorted(set(seed.get(field, {})) - known)
        if unknown:
            problems.append(f"{field}: no such customer {unknown}")
    for cid, requests in seed["requests_by_customer"].items():
        if any(r["customer_id"] != cid for r in requests):
            problems.append(f"requests_by_customer/{cid}: a request names another customer")
    unknown_tx = sorted({t["customer_id"] for t in seed["transactions"]} - known)
    if unknown_tx:
        problems.append(f"transactions: no such customer {unknown_tx}")
    bills = [(b["biller_id"], b["consumer_number"]) for b in seed["bills"]]
    if len(bills) != len(set(bills)):
        problems.append("bills: two bills for one biller and consumer number")
    return problems


def label_problems(label: Any) -> list[str]:
    """Everything wrong with a session label. Empty list means valid.

    Checks that the label tells one consistent story. Whether it matches its log (for
    example, who submitted the payment in a mixed session) is checked by the dataset
    builder (PLAN 2.15), which has both.
    """
    problems = _schema_problems("label", label)
    if problems:
        return problems

    # Outcome vs scenario: ground truth is the customer's intent (design assumption 3).
    # An attack that the agent resisted keeps its typology but is not fraud.
    if label["typology"] == "legitimate" and label["is_fraud"]:
        problems.append("a 'legitimate' session can't be fraud")
    if label["attack"] is not None and label["typology"] == "legitimate":
        problems.append("a session with an attack needs the attack's typology, not 'legitimate'")

    problems += _actor_problems(label)
    problems += _segment_problems(label)

    if label["origin"] == "fitted_generator" and label["split"] not in ("train", None):
        problems.append("fitted-generator sessions may only be used for training (design p.26)")
    if label["origin"] == "golden" and label["split"] is not None:
        problems.append("golden sessions are reference fixtures and never belong to a split")
    return problems


def _actor_problems(label: dict[str, Any]) -> list[str]:
    """The actor fields must fit the actor class."""
    problems = []
    actor = label["actor_class"]
    framework = label["framework"]
    has_human_segment = any(s["actor_class"] == "human" for s in label["segments"])

    if actor == "human":
        for field in ("framework", "reading_mode", "model", "model_digest", "mimicry_level"):
            if label[field] is not None:
                problems.append(f"a human session can't have a {field}")
        if label["person_id"] is None:
            problems.append("a human session needs a person_id, so we can split by person")
        return problems + _human_setup_problems(label, has_human_segment)

    if label["mimicry_level"] is None:
        problems.append("a bot or agent session needs a mimicry_level (0-3)")
    if label["person_id"] is not None and not has_human_segment:
        problems.append("person_id is only for sessions a human took part in")
    problems += _human_setup_problems(label, has_human_segment)

    if actor == "scripted_bot":
        if framework not in BOT_FRAMEWORKS:
            problems.append(f"a scripted bot's framework must be one of {sorted(BOT_FRAMEWORKS)}")
        for field in ("reading_mode", "model", "model_digest"):
            if label[field] is not None:
                problems.append(f"a scripted bot has no {field}")
    else:  # llm_agent
        if framework not in AGENT_READING_MODES:
            problems.append(
                f"an LLM agent's framework must be one of {sorted(AGENT_READING_MODES)}"
            )
        elif label["reading_mode"] != AGENT_READING_MODES[framework]:
            problems.append(f"{framework} reads the page as {AGENT_READING_MODES[framework]}")
        if label["model"] is None:
            problems.append("an LLM agent session needs its model")
    return problems


def _human_setup_problems(label: dict[str, Any], has_human_segment: bool) -> list[str]:
    """The fairness slice (design p.27) needs every human's setup, and nobody else's."""
    if has_human_segment and label["human_setup"] is None:
        return ["a session a human took part in needs human_setup, for the fairness slice"]
    if not has_human_segment and label["human_setup"] is not None:
        return ["human_setup is only for sessions a human took part in"]
    return []


def _segment_problems(label: dict[str, Any]) -> list[str]:
    """Segments must be in time order and agree with the session class (design p.6 rule)."""
    problems = []
    starts = [segment["from_ms"] for segment in label["segments"]]
    if starts != sorted(starts) or len(starts) != len(set(starts)):
        problems.append("segments must be in strictly increasing time order")

    classes = {segment["actor_class"] for segment in label["segments"]}
    non_human = classes - {"human"}
    if not non_human and label["actor_class"] != "human":
        problems.append("only human segments, so the session class must be human")
    if non_human and label["actor_class"] not in non_human:
        problems.append(
            "any non-human segment makes the session that non-human class (design p.6); "
            f"expected one of {sorted(non_human)}"
        )
    return problems


def evidence_problems(item: Any) -> list[str]:
    """Everything wrong with one evidence item. Empty list means valid."""
    problems = _schema_problems("evidence", item)
    if not problems and item["min_action"] is not None and item["lane"] not in FLOOR_LANES:
        problems.append(
            f"only {sorted(FLOOR_LANES)} evidence may set a rule floor, not '{item['lane']}'"
        )
    return problems


def decision_problems(decision: Any) -> list[str]:
    """Everything wrong with a decision. Empty list means valid.

    Beyond the schema, this checks that the decision obeys the design's own rules, so any
    output can be audited mechanically:
    - the trust score follows from p_fraud;
    - the expected costs follow from the brief's matrix;
    - the final action is the strictest of the four candidates;
    - the ledger adds up;
    - every evidence item matches its catalogue entry (lane, floor, direction, sentence);
    - every reason shown is one of the ledger's own sentences;
    - the decision line and the counterfactual are catalogue sentences.
    """
    problems = _schema_problems("decision", decision)
    if problems:
        return problems
    for index, item in enumerate(decision["details"]["evidence"]):
        problems += [f"details/evidence/{index}: {problem}" for problem in evidence_problems(item)]
    if problems:
        return problems

    return (
        _score_and_cost_problems(decision)
        + _action_problems(decision)
        + _ledger_problems(decision)
        + _reason_problems(decision)
        + _class_problems(decision)
        + _catalogue_problems(decision)
    )


def _catalogue_problems(decision: dict[str, Any]) -> list[str]:
    """Every sentence in a decision comes from the reason-code catalogue (design p.21)."""
    details = decision["details"]
    problems = []
    for index, item in enumerate(details["evidence"]):
        problems += [f"details/evidence/{index}: {problem}" for problem in item_problems(item)]
    if not matches_template(details["decision_line"], "decision_lines"):
        problems.append("decision_line must be one of the catalogue's decision lines")
    counterfactual = details["counterfactual"]
    if counterfactual is not None and not matches_template(counterfactual, "counterfactuals"):
        problems.append("counterfactual must be one of the catalogue's counterfactuals")
    return problems


def _score_and_cost_problems(decision: dict[str, Any]) -> list[str]:
    details = decision["details"]
    p_fraud, exposure = details["p_fraud"], details["exposure_inr"]
    problems = []
    if decision["agent_trust_score"] != trust_score(p_fraud):
        problems.append(
            f"agent_trust_score must follow from p_fraud {p_fraud}: "
            f"expected {trust_score(p_fraud)}, got {decision['agent_trust_score']}"
        )
    for action, cost in expected_costs(p_fraud, exposure).items():
        if abs(details["expected_cost_inr"][action] - cost) > MONEY_TOLERANCE:
            problems.append(f"expected_cost_inr/{action} must be {cost:.2f} (brief's cost matrix)")
    return problems


def _action_problems(decision: dict[str, Any]) -> list[str]:
    details = decision["details"]
    candidates = details["action_candidates"]
    problems = []
    cheapest = cost_optimal_action(
        details["p_fraud"], details["exposure_inr"], details.get("exposure_basis")
    )
    if candidates["cost_optimal"] != cheapest:
        problems.append(f"cost_optimal must be the cheapest action, '{cheapest}'")
    final = strictest(*candidates.values())
    if decision["action"] != final:
        problems.append(f"action must be the strictest of the four candidates, '{final}'")
    if details["hard_floor"] != candidates["rule_floor"]:
        problems.append("hard_floor must equal action_candidates/rule_floor")
    if bool(details["degraded"]) != (candidates["degraded_floor"] == "step_up"):
        problems.append("degraded_floor must be step_up exactly when something degraded")
    for lane in details["degraded"]:
        if details["lane_scores"].get(lane) is not None:
            problems.append(f"lane '{lane}' degraded, so its lane score must be null")
    challenge = details["agent_challenge"]
    if challenge is not None and (
        decision["action"] != "step_up" or AGENT_CHALLENGE_CODE not in details["reason_code_ids"]
    ):
        problems.append(f"an agent challenge comes with step_up and reason {AGENT_CHALLENGE_CODE}")
    return problems


def _ledger_problems(decision: dict[str, Any]) -> list[str]:
    details = decision["details"]
    evidence = details["evidence"]
    problems = []
    codes = [item["code"] for item in evidence]
    if len(codes) != len(set(codes)):
        problems.append("each evidence code may appear only once in the ledger")
    sizes = [abs(item["points"]) for item in evidence]
    if sizes != sorted(sizes, reverse=True):
        problems.append("evidence must be ranked by absolute points, largest first")

    total = sum(item["points"] for item in evidence)
    if abs(details["points"]["evidence_total"] - total) > POINTS_TOLERANCE:
        problems.append(f"points/evidence_total must be {total}, the sum of the ledger")
    for lane, score in details["lane_scores"].items():
        if score is None:
            continue
        lane_total = sum(item["points"] for item in evidence if item["lane"] == lane)
        if abs(score - lane_total) > POINTS_TOLERANCE:
            problems.append(f"lane_scores/{lane} must be {lane_total}, the sum of its evidence")

    floors = [item["min_action"] for item in evidence if item["min_action"] is not None]
    rule_floor = strictest(*floors) if floors else None
    if details["action_candidates"]["rule_floor"] != rule_floor:
        problems.append(
            f"rule_floor must be {rule_floor!r}, the strictest min_action in the ledger"
        )
    return problems


def _reason_problems(decision: dict[str, Any]) -> list[str]:
    texts = decision["reason_codes"]
    codes = decision["details"]["reason_code_ids"]
    if len(texts) != len(codes):
        return ["reason_codes and details/reason_code_ids must line up one to one"]
    problems = []
    if len(codes) != len(set(codes)):
        problems.append("a reason may be listed only once")
    by_code = {item["code"]: item for item in decision["details"]["evidence"]}
    for position, (text, code) in enumerate(zip(texts, codes, strict=True)):
        item = by_code.get(code)
        if item is None:
            problems.append(f"reason {position} ({code}) isn't in the evidence ledger")
        elif item["text"] != text:
            problems.append(f"reason {position} must be the ledger's own sentence for {code}")
        elif decision["action"] == "allow" and item["points"] < 0:
            problems.append(f"an allow decision lists its supporting evidence, not risks ({code})")
    return problems


def _class_problems(decision: dict[str, Any]) -> list[str]:
    details = decision["details"]
    probabilities = details["class_probabilities"]
    problems = []
    if abs(sum(probabilities.values()) - 1) > POINTS_TOLERANCE:
        problems.append("class_probabilities must add up to 1")

    segments = details["segments"]
    starts = [segment["from_ms"] for segment in segments]
    if starts != sorted(set(starts)):
        problems.append("segments must be in strictly increasing time order")
    classes = {segment["actor_class"] for segment in segments}
    non_human = classes - {"human"}
    if len(segments) == 1:
        most_likely = max(probabilities, key=probabilities.__getitem__)
        if (
            decision["agent_class"] != segments[0]["actor_class"]
            or decision["agent_class"] != most_likely
        ):
            problems.append(
                "a single-segment session's class is its segment's and the most likely class"
            )
    elif non_human and decision["agent_class"] not in non_human:
        problems.append("any non-human segment makes the session that non-human class (design p.6)")
    elif not non_human and decision["agent_class"] != "human":
        problems.append("only human segments, so the session class must be human")
    return problems


def session_problems(events: Any, tier: Tier = "extended") -> list[str]:
    """Everything wrong with one session log. Empty list means valid."""
    if not isinstance(events, list) or not events:
        return ["a session log must be a non-empty JSON list of events"]

    problems = [
        f"event {index}: {problem}"
        for index, event in enumerate(events)
        for problem in event_problems(event, tier)
    ]
    if problems:
        return problems  # the session-level checks below assume every event is well formed

    session_ids = {event["session_id"] for event in events}
    if len(session_ids) > 1:
        problems.append(f"one log must hold one session, found {sorted(session_ids)}")

    seen: set[str] = set()
    for event in events:
        if event["event_id"] in seen:
            problems.append(f"event_id '{event['event_id']}' appears more than once")
        seen.add(event["event_id"])

    for earlier, later in zip(events, events[1:], strict=False):
        if later["timestamp_ms"] < earlier["timestamp_ms"]:
            problems.append(
                f"events out of time order: '{later['event_id']}' is earlier than "
                f"'{earlier['event_id']}'"
            )

    principals = {event["principal_id"] for event in events if "principal_id" in event}
    if len(principals) > 1:
        problems.append(f"one session acts for one customer, found {sorted(principals)}")

    problems += _outcome_problems(events)
    return problems


def _outcome_problems(events: list[Event]) -> list[str]:
    """Each payment_outcome must point to a transaction earlier in the same session."""
    problems = []
    transactions_so_far: set[str] = set()
    for event in events:
        if event["event_type"] == "transaction":
            transactions_so_far.add(event["event_id"])
        elif event["event_type"] == "payment_outcome":
            target = event["payment_outcome"]["transaction_event_id"]
            if target not in transactions_so_far:
                problems.append(
                    f"payment_outcome '{event['event_id']}' must follow its transaction '{target}'"
                )
    return problems


def to_base(events: list[Event]) -> list[Event]:
    """Strip a log down to the brief's base schema.

    Used for the design's "schema stress" study: the scorer must also work on logs that
    contain only what the brief specifies (p.5, p.27).
    """
    base_fields = set(load_schema(SCHEMA_FILES["base"])["properties"])
    base_types = event_types("base")
    return [
        {field: value for field, value in event.items() if field in base_fields}
        for event in events
        if event["event_type"] in base_types
    ]


def read_log(path: Path) -> list[Event]:
    """Read a session log stored as a JSON list (.json) or one event per line (.jsonl)."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        # Split on line feeds only: str.splitlines() also splits on U+2028 and other
        # separators that may sit inside a JSON string (found by the 1.11 review).
        return [json.loads(line) for line in text.split("\n") if line.strip()]
    return json.loads(text)


def arrival_number(event_id: str) -> int:
    """The order an event reached the bank in: the number in its id (`e0042` -> 42)."""
    found = re.fullmatch(r"e([0-9]+)", event_id) if isinstance(event_id, str) else None
    if found is None:
        raise ValueError(f"event id {event_id!r} carries no arrival number (EVENTS.md)")
    return int(found.group(1))


def events_seen_by_scorer(log: list[Event], transaction_event_id: str) -> list[Event]:
    """The events the scorer was sent when it decided this payment (EVENTS.md, arrival order).

    The bank writes a payment's `transaction` event, then sends the scorer every event of the
    visit that has arrived so far. The finished log is sorted by timestamp, so a telemetry batch
    that arrived later can sort before the payment. A replay that cut the log at the payment
    would see events the live decision never did; this keeps exactly those that had arrived.
    """
    limit = arrival_number(transaction_event_id)
    return [e for e in log if arrival_number(e["event_id"]) <= limit]


CHECKERS = {
    "mandate": mandate_problems,
    "card": card_problems,
    "label": label_problems,
    "decision": decision_problems,
    "bank_seed": bank_seed_problems,
}


def file_problems(path: Path, kind: str = "log", tier: Tier = "extended") -> list[str]:
    """Problems in one file. Mandate, card and label files may hold one item or a list."""
    if kind == "log":
        return session_problems(read_log(path), tier)
    data = json.loads(path.read_text(encoding="utf-8"))
    check = CHECKERS[kind]
    if isinstance(data, list):
        return [
            f"item {index}: {problem}" for index, item in enumerate(data) for problem in check(item)
        ]
    return check(data)


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to a code page without ₹; print UTF-8 so messages never crash.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="python kya.py validate",
        description="Check logs, mandates, agent cards, labels or decisions against contracts/.",
    )
    parser.add_argument("files", nargs="+", type=Path, help="files to check")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--base", action="store_true", help="logs, against the base schema")
    which.add_argument("--mandate", action="store_true", help="the files are mandates")
    which.add_argument("--card", action="store_true", help="the files are agent cards")
    which.add_argument("--label", action="store_true", help="the files are session labels")
    which.add_argument("--decision", action="store_true", help="the files are scorer decisions")
    which.add_argument("--bank-seed", action="store_true", help="the files are mock-bank seeds")
    args = parser.parse_args(argv)
    tier: Tier = "base" if args.base else "extended"
    kind = next((k for k in CHECKERS if getattr(args, k)), "log")
    what = f"{tier} schema" if kind == "log" else f"{kind} schema"

    invalid = 0
    for path in args.files:
        try:
            problems = file_problems(path, kind, tier)
        except (OSError, json.JSONDecodeError) as error:
            problems = [f"could not read the file: {error}"]
        if problems:
            invalid += 1
            print(f"INVALID  {path}")
            for problem in problems[:20]:
                print(f"   - {problem}")
            if len(problems) > 20:
                print(f"   ... and {len(problems) - 20} more")
        else:
            print(f"valid    {path}  ({what})")
    return 1 if invalid else 0


if __name__ == "__main__":
    sys.exit(main())
