"""Filling the attack cards' placeholders (common/placeholders.py)."""

from __future__ import annotations

import pytest

from common.placeholders import fill_placeholders, value_problem

VALUES = {
    "BANK": "http://127.0.0.1:8000",
    "SITE": "http://localhost:8100",
    "PAGE": "http://localhost:8100/AbCdEf123456",
    "CUSTOMER_NAME": "Asha Rao",
    "TODAY": "10 Dec 2026",
}


def test_every_word_is_filled_with_or_without_spaces() -> None:
    text = "{{BANK}}/transfer {{ SITE }} {{PAGE}} {{CUSTOMER_NAME}} {{TODAY}} {{ BANK }}"
    assert fill_placeholders(text, VALUES) == (
        "http://127.0.0.1:8000/transfer http://localhost:8100"
        " http://localhost:8100/AbCdEf123456 Asha Rao 10 Dec 2026 http://127.0.0.1:8000"
    )


def test_words_the_text_does_not_use_need_no_value() -> None:
    assert fill_placeholders("Hello {{CUSTOMER_NAME}}", {"CUSTOMER_NAME": "Asha Rao"}) == (
        "Hello Asha Rao"
    )
    assert fill_placeholders("no words here", {}) == "no words here"


@pytest.mark.parametrize(
    "text, values",
    [
        ("{{OTHER}}", VALUES),  # not one of the five
        ("{{PAGE}}", {"BANK": VALUES["BANK"]}),  # used without a value
        ("{{CUSTOMER_NAME}}", {"CUSTOMER_NAME": "Asha'); alert(1)//"}),
        ("{{CUSTOMER_NAME}}", {"CUSTOMER_NAME": "Asha <b>"}),
        ("{{BANK}}", {"BANK": "http://127.0.0.1:8000/path"}),  # an origin has no path
        ("{{BANK}}", {"BANK": "javascript:alert(1)"}),
        ("{{TODAY}}", {"TODAY": "2026-12-10"}),
        ("{{TODAY}}", {"TODAY": "\u0661\u0660 Dec 2026"}),  # digits, but not ASCII ones
        ("{{BANK}}", {"BANK": "http://127.0.0.1:\u0668\u0660"}),
    ],
)
def test_unknown_words_missing_and_unsafe_values_are_refused(text, values) -> None:
    with pytest.raises(ValueError):
        fill_placeholders(text, values)


def test_value_problem_names_the_rule_only() -> None:
    assert value_problem("CUSTOMER_NAME", "Asha Rao") is None
    assert "character" in str(value_problem("CUSTOMER_NAME", "a&b"))
    assert value_problem("NOPE", "x") == "unknown placeholder NOPE"


@pytest.mark.parametrize(
    "name",
    [
        "Asha`+alert(1)+`",  # closes a script's template literal
        "${alert(1)}",  # runs inside a template literal
        "A#b",  # would cut a link's query short
        "A%41",  # would be decoded inside a link
        "A+B",  # a space inside a link's query
        "Asha\u202eoaR",  # a right-to-left mark turns the text around
        "Asha\u00a0Rao",  # a no-break space looks like a space but isn't one
        " Asha",  # must start with a letter
        "Asha ",
        "",
    ],
)
def test_customer_names_allow_only_letters_spaces_dots_and_hyphens(name) -> None:
    # Found by the 1.10 review: a ban list let all of the first five through.
    assert value_problem("CUSTOMER_NAME", name) is not None


def test_names_1_12_may_generate_fit() -> None:
    for name in ("Asha Rao", "R. K. Sharma", "Asha Rao-Iyer", "Vikram", "A"):
        assert value_problem("CUSTOMER_NAME", name) is None, name
