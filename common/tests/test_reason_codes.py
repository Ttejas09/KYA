"""The reason-code catalogue (contracts/reason_codes.toml, design p.21) and its helpers."""

from __future__ import annotations

import copy

import pytest

from common.contracts import AGENT_CHALLENGE_CODE
from common.reason_codes import (
    catalogue_problems,
    format_inr,
    load_catalogue,
    placeholders,
    render,
    render_code,
)

CATALOGUE = load_catalogue()
CODES = CATALOGUE["codes"]


def test_the_catalogue_is_valid():
    assert catalogue_problems() == []


# --- Traceability: the design's rule tables, code by code ------------------------------------

# Design p.15-16, "Checks and their minimum actions".
AUTHORITY_TABLE = {
    "MANDATE_ABSENT": "step_up",  # agent acting with no mandate
    "MANDATE_SIGNATURE_INVALID": "block",
    "MANDATE_PRINCIPAL_MISMATCH": "block",  # principal differs from the account
    "MANDATE_EXPIRED": "step_up",  # expired ...
    "MANDATE_NOT_YET_VALID": "step_up",  # ... or not yet valid
    "MANDATE_ACTION_NOT_PERMITTED": "block",
    "MANDATE_CURRENCY_MISMATCH": "block",
    "MANDATE_AMOUNT_EXCEEDED": "block",
    "MANDATE_PAYEE_NOT_ALLOWED": "block",
    "MANDATE_CATEGORY_NOT_ALLOWED": "block",
    "MANDATE_PERIOD_LIMIT_EXCEEDED": "hold",
    "MANDATE_DAILY_COUNT_EXCEEDED": "hold",
    "MANDATE_STEP_UP_THRESHOLD": "step_up",
}

# Design p.14, "Checks".
AUTHENTICITY_TABLE = {
    "AGENT_SIGNATURE_INVALID": "block",  # request signature doesn't verify (forged identity)
    "AGENT_KEY_MISMATCH": "block",  # stolen mandate used by another agent
    "AGENT_SIGNATURE_STALE": "block",  # timestamps not fresh ...
    "AGENT_SIGNATURE_REPLAYED": "block",  # ... or reused (replay)
}


@pytest.mark.parametrize("code, floor", sorted({**AUTHORITY_TABLE, **AUTHENTICITY_TABLE}.items()))
def test_every_rule_in_the_design_has_its_minimum_action(code, floor):
    assert CODES[code]["min_action"] == floor


def test_only_authority_and_authenticity_rules_set_floors():
    for code, entry in CODES.items():
        if "min_action" in entry:
            assert entry["lane"] in ("authority", "authenticity"), code


@pytest.mark.parametrize(
    "code", ["SCORING_DEGRADED", "LOG_WINDOWED", "BROAD_MANDATE", AGENT_CHALLENGE_CODE]
)
def test_codes_the_design_names_exist(code):
    assert code in CODES


def test_being_an_agent_is_never_a_penalty_by_itself():
    """Design p.12: the actor class feeds policy, not the score."""
    for code in ("ACTOR_HUMAN", "ACTOR_SCRIPTED_BOT", "ACTOR_LLM_AGENT"):
        assert CODES[code]["direction"] == "info"


def test_unavailable_name_check_is_information_not_safety():
    assert CODES["NAME_LOOKUP_UNAVAILABLE"]["direction"] == "info"


# --- Filling in templates ---------------------------------------------------------------------


def test_render_fills_every_blank():
    text = render_code("MANDATE_AMOUNT_EXCEEDED", {"amount": "9,500", "limit": "5,000"})
    assert text == "Payment of ₹9,500 is above the mandate's limit of ₹5,000 per payment"


@pytest.mark.parametrize(
    "params", [{}, {"amount": "9,500"}, {"amount": "1", "limit": "2", "x": "3"}]
)
def test_missing_or_extra_params_are_errors(params):
    with pytest.raises(ValueError):
        render_code("MANDATE_AMOUNT_EXCEEDED", params)


@pytest.mark.parametrize("section", ["decision_lines", "counterfactuals"])
def test_every_decision_line_and_counterfactual_renders(section):
    for template in CATALOGUE[section].values():
        assert render(template, {name: "x" for name in placeholders(template)})


@pytest.mark.parametrize(
    "amount, text",
    [
        (0, "0"),
        (999, "999"),
        (1_000, "1,000"),
        (9_500, "9,500"),
        (1_50_000, "1,50,000"),
        (22.5, "22.50"),
        (9_072.5, "9,072.50"),
        (1_23_45_678.5, "1,23,45,678.50"),
    ],
)
def test_rupees_use_indian_digit_grouping(amount, text):
    assert format_inr(amount) == text


# --- The catalogue check catches mistakes -------------------------------------------------


def broken(code: str, **changes) -> dict:
    catalogue = copy.deepcopy(CATALOGUE)
    catalogue["codes"][code].update(changes)
    return catalogue


@pytest.mark.parametrize(
    "catalogue",
    [
        broken("GOAL_DRIFT", min_action="block"),  # allegiance can't set a floor
        broken("MANDATE_AMOUNT_EXCEEDED", direction="support"),  # a floor rule is a risk
        broken("KNOWN_DEVICE", direction="sideways"),
        broken("KNOWN_DEVICE", lane="vibes"),
        broken("KNOWN_DEVICE", design="somewhere"),
        broken("KNOWN_DEVICE", template="Amount {0} is odd"),  # unnamed placeholder
        broken("KNOWN_DEVICE", template="Amount {amount:,} is odd"),  # format before filling
        broken("KNOWN_DEVICE", template="x" * 301),  # too long for a reason
        broken("KNOWN_DEVICE", owner="me"),  # unknown key
    ],
)
def test_catalogue_check_catches_mistakes(catalogue):
    assert catalogue_problems(catalogue)
