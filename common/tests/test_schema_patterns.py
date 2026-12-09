"""Schema patterns mean what JSON Schema says they mean (common/contracts.py).

jsonschema runs "pattern" with Python's re, where a final $ also matches just before a final
newline. JSON Schema's $ (ECMA-262) means the end of the text, so our validator uses that.
"""

from __future__ import annotations

import copy
import json

import pytest

from common.contracts import CONTRACTS_DIR, end_of_text_only, event_problems, mandate_problems
from common.reason_codes import CODE_PATTERN

SCHEMAS = sorted(CONTRACTS_DIR.glob("*.schema.json"))
EXAMPLES = CONTRACTS_DIR / "examples"


def patterns_in(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "pattern" and isinstance(value, str):
                yield value
            else:
                yield from patterns_in(value)
    elif isinstance(node, list):
        for item in node:
            yield from patterns_in(item)


@pytest.mark.parametrize("path", SCHEMAS, ids=lambda path: path.name)
def test_every_pattern_has_at_most_one_dollar_at_its_end(path):
    # end_of_text_only relies on this; a $ in the middle would need a real regex rewrite.
    for pattern in patterns_in(json.loads(path.read_text("utf-8"))):
        assert "$" not in pattern[:-1], pattern


def test_a_final_dollar_becomes_end_of_text():
    assert end_of_text_only("^[A-Z]{3}$") == r"^[A-Z]{3}\Z"
    assert end_of_text_only("^/") == "^/"
    assert end_of_text_only(r"^costs \$") == r"^costs \$"  # an escaped $ is a dollar sign


def test_a_payee_id_with_a_trailing_newline_is_refused():
    session = json.loads((EXAMPLES / "all_event_types.json").read_text("utf-8"))
    payment = copy.deepcopy(next(e for e in session if e["event_type"] == "transaction"))
    assert event_problems(payment, tier="extended") == []
    payment["transaction"]["payee_id"] += "\n"
    assert event_problems(payment, tier="extended")


def test_a_mandate_key_id_with_a_trailing_newline_is_refused():
    mandate = json.loads((EXAMPLES / "mandate.example.json").read_text("utf-8"))
    assert mandate_problems(mandate) == []
    mandate["principal_key_id"] += "\n"
    assert mandate_problems(mandate)


def test_reason_code_names_have_no_trailing_newline():
    assert CODE_PATTERN.fullmatch("AGENT_SIGNATURE_VERIFIED")
    assert not CODE_PATTERN.fullmatch("AGENT_SIGNATURE_VERIFIED\n")
