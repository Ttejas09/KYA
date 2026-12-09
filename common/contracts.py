"""Check session logs and mandates against the contracts in contracts/.

The JSON Schemas in contracts/ define what ONE event, or one mandate, may look like. Some
rules need more than one field or more than one event (one session id, unique event ids,
time order, dates in the right order...). JSON Schema can't express those, so they're
checked here in Python.

Two event tiers (design p.10-11):
- "base": only the brief's fields. Strict: anything extra is rejected.
- "extended": the base plus our documented additions. This is what the bank writes.

Command line (also `python kya.py validate`):
    python -m common.contracts path/to/session.json [more files] [--base]
    python -m common.contracts --mandate path/to/mandate.json
"""

from __future__ import annotations

import argparse
import json
import sys
from functools import cache
from pathlib import Path
from typing import Any, Literal

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "contracts"
SCHEMA_FILES = {"base": "event.base.schema.json", "extended": "event.extended.schema.json"}
MANDATE_SCHEMA_FILE = "mandate.schema.json"

Tier = Literal["base", "extended"]
Event = dict[str, Any]


def load_schema(filename: str) -> dict[str, Any]:
    return json.loads((CONTRACTS_DIR / filename).read_text(encoding="utf-8"))


@cache
def _validators() -> dict[str, Draft202012Validator]:
    """Build every validator once. The registry lets schemas reuse each other's definitions."""
    schemas = {name: load_schema(filename) for name, filename in SCHEMA_FILES.items()}
    schemas["mandate"] = load_schema(MANDATE_SCHEMA_FILE)
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas.values()
    )
    return {
        name: Draft202012Validator(schema, registry=registry) for name, schema in schemas.items()
    }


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
    return _schema_problems(tier, event)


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
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return json.loads(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python kya.py validate",
        description="Check session logs or mandates against contracts/.",
    )
    parser.add_argument("files", nargs="+", type=Path, help="session logs (.json or .jsonl)")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--base", action="store_true", help="check logs against the base schema")
    which.add_argument("--mandate", action="store_true", help="the files are mandates, not logs")
    args = parser.parse_args(argv)
    tier: Tier = "base" if args.base else "extended"
    label = "mandate schema" if args.mandate else f"{tier} schema"

    invalid = 0
    for path in args.files:
        try:
            if args.mandate:
                problems = mandate_problems(json.loads(path.read_text(encoding="utf-8")))
            else:
                problems = session_problems(read_log(path), tier)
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
            print(f"valid    {path}  ({label})")
    return 1 if invalid else 0


if __name__ == "__main__":
    sys.exit(main())
