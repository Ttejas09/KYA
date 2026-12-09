"""The reason-code catalogue (contracts/reason_codes.toml, design p.21).

Every reason the scorer gives comes from the catalogue: a stable code, the lane it belongs to,
which way it may push the score, the rule floor it carries (authority and authenticity rules
only), and its plain-language template.

item_problems() checks an evidence item against its catalogue entry. That turns three design
promises into checks:
- reason codes come from a published catalogue (p.21);
- monotone direction: a risk can never make a payment look safer (p.19);
- every rule gets its minimum action (p.15-16).
"""

from __future__ import annotations

import re
import string
import tomllib
from functools import cache
from pathlib import Path
from typing import Any

CATALOGUE_FILE = Path(__file__).resolve().parents[1] / "contracts" / "reason_codes.toml"

CODE_PATTERN = re.compile(r"[A-Z][A-Z0-9_]{2,63}")
LANES = frozenset({"actor", "authenticity", "authority", "allegiance", "context", "runtime"})
FLOOR_LANES = frozenset({"authority", "authenticity"})
FLOOR_ACTIONS = frozenset({"step_up", "hold", "block"})
DIRECTIONS = frozenset({"risk", "support", "info", "learned"})
MAX_TEXT_LENGTH = 300  # evidence.schema.json limit for a sentence


@cache
def load_catalogue() -> dict[str, Any]:
    with CATALOGUE_FILE.open("rb") as file:
        return tomllib.load(file)


def placeholders(template: str) -> set[str]:
    """The {names} a template needs."""
    return {field for _, field, _, _ in string.Formatter().parse(template) if field is not None}


def render(template: str, params: dict[str, Any] | None = None) -> str:
    """Fill a template. Missing or extra params are errors, so nothing is silently left blank."""
    params = params or {}
    needed = placeholders(template)
    if set(params) != needed:
        raise ValueError(f"template needs {sorted(needed)}, got {sorted(params)}")
    return template.format(**params)


def render_code(code: str, params: dict[str, Any] | None = None) -> str:
    """The sentence for an evidence code."""
    return render(load_catalogue()["codes"][code]["template"], params)


def format_inr(amount: float) -> str:
    """Rupees with Indian digit grouping: 9,500 · 1,50,000 · 1,23,45,678.50.

    Paise are shown only when there are some.
    """
    paise = round(abs(amount) * 100)
    rupees, paise_part = divmod(paise, 100)
    digits = str(rupees)
    head, last_three = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:  # after the last three digits, Indian grouping goes in twos
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    text = ",".join([*groups, last_three])
    if paise_part:
        text += f".{paise_part:02d}"
    return f"-{text}" if amount < 0 and paise else text


# --- Checking the catalogue itself ---------------------------------------------------------


def catalogue_problems(catalogue: dict[str, Any] | None = None) -> list[str]:
    """Everything wrong with the catalogue. Empty list means valid."""
    catalogue = catalogue if catalogue is not None else load_catalogue()
    problems = []
    if not isinstance(catalogue.get("version"), str):
        problems.append("the catalogue needs a version string")

    for code, entry in catalogue.get("codes", {}).items():
        problems += [f"codes.{code}: {problem}" for problem in _entry_problems(code, entry)]
    for section in ("decision_lines", "counterfactuals"):
        for name, template in catalogue.get(section, {}).items():
            if not CODE_PATTERN.fullmatch(name):
                problems.append(f"{section}.{name}: names are UPPER_SNAKE_CASE")
            problems += [f"{section}.{name}: {p}" for p in _template_problems(template)]
    return problems


def _entry_problems(code: str, entry: dict[str, Any]) -> list[str]:
    problems = []
    if not CODE_PATTERN.fullmatch(code):
        problems.append("codes are UPPER_SNAKE_CASE, 3-64 characters")
    allowed_keys = {"lane", "direction", "min_action", "design", "template"}
    if set(entry) - allowed_keys:
        problems.append(f"unknown keys {sorted(set(entry) - allowed_keys)}")
    for key in ("lane", "direction", "design", "template"):
        if key not in entry:
            problems.append(f"missing '{key}'")
    if problems:
        return problems

    if entry["lane"] not in LANES:
        problems.append(f"unknown lane '{entry['lane']}'")
    if entry["direction"] not in DIRECTIONS:
        problems.append(f"unknown direction '{entry['direction']}'")
    if not re.fullmatch(r"p\.\d+", entry["design"]):
        problems.append("design must be a page reference like 'p.15'")

    floor = entry.get("min_action")
    if floor is not None:
        if floor not in FLOOR_ACTIONS:
            problems.append(f"min_action must be one of {sorted(FLOOR_ACTIONS)}")
        if entry["lane"] not in FLOOR_LANES:
            problems.append("only authority and authenticity rules may set a min_action")
        if entry["direction"] != "risk":
            problems.append("a rule that sets a floor is a risk")
    return problems + _template_problems(entry["template"])


def _template_problems(template: Any) -> list[str]:
    if not isinstance(template, str) or not template.strip():
        return ["template must be a non-empty sentence"]
    problems = []
    for _, field, spec, conversion in string.Formatter().parse(template):
        if field == "":
            problems.append("placeholders must be named, e.g. {amount}")
        elif field is not None and (spec or conversion or not field.isidentifier()):
            problems.append(f"placeholder {{{field}}} must be a plain name (format values first)")
    sample = {name: "x" * 20 for name in placeholders(template)}  # a generous stand-in
    if not problems and len(template.format(**sample)) > MAX_TEXT_LENGTH:
        problems.append(f"the sentence can exceed {MAX_TEXT_LENGTH} characters")
    return problems


# --- Checking that a sentence came from the catalogue --------------------------------------


@cache
def _template_regex(template: str) -> re.Pattern[str]:
    """A pattern that matches the template with any text in its blanks."""
    parts = []
    for literal, field, _, _ in string.Formatter().parse(template):
        parts.append(re.escape(literal))
        if field is not None:
            parts.append("(.+?)")
    return re.compile("".join(parts))


def matches_template(text: str, section: str) -> bool:
    """True if `text` is one of the section's templates with its blanks filled in.

    Used for decision lines and counterfactuals, which carry no params of their own.
    """
    templates = load_catalogue()[section].values()
    return any(_template_regex(template).fullmatch(text) for template in templates)


# --- Checking evidence against the catalogue -----------------------------------------------


def item_problems(item: dict[str, Any]) -> list[str]:
    """Everything wrong with an evidence item, compared with its catalogue entry."""
    entry = load_catalogue()["codes"].get(item["code"])
    if entry is None:
        return [f"code {item['code']} is not in the reason-code catalogue"]

    problems = []
    if item["lane"] != entry["lane"]:
        problems.append(f"{item['code']} belongs to the {entry['lane']} lane")
    if item["min_action"] != entry.get("min_action"):
        problems.append(f"{item['code']} carries min_action {entry.get('min_action')!r}")

    points, direction = item["points"], entry["direction"]
    if direction == "risk" and points > 0:
        problems.append(f"{item['code']} is a risk, so it can't add points")
    elif direction == "support" and points < 0:
        problems.append(f"{item['code']} is supporting evidence, so it can't remove points")
    elif direction == "info" and points != 0:
        problems.append(f"{item['code']} is information only, so it's worth 0 points")

    try:
        expected = render(entry["template"], item.get("params"))
    except ValueError as error:
        problems.append(f"{item['code']}: {error}")
    else:
        if item["text"] != expected:
            problems.append(f"{item['code']} text must be the catalogue sentence: {expected!r}")
    return problems
