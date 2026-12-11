"""The mandate compiled into rule functions (engine/mandate_rules.py), and its cache.

The cache is keyed on the signed document, never the mandate's id: a forgery that borrows a
genuine id and is seen first must not leave its own rules behind for the genuine mandate.
"""

from __future__ import annotations

import json

from common import state_items as si
from common.ed25519 import sign_mandate, synthetic_key
from engine import mandate_rules
from engine.evidence import CATALOGUE
from engine.mandate_rules import RULES, compiled
from engine.tests.test_goldens import GOLDEN

FOLDER = next(f for f in GOLDEN if f.name.startswith("G02"))
LOG = json.loads((FOLDER / "log.json").read_text("utf-8"))
GENUINE = [e for e in LOG if e["event_type"] == "transaction"][-1]["agent_mandate"]


def test_every_rule_is_an_authority_code_with_a_floor():
    for code, _rule in RULES:
        entry = CATALOGUE["codes"][code]
        assert entry["lane"] == "authority" and entry.get("min_action"), code


def test_a_forgery_seen_first_never_lends_its_rules_to_the_genuine_mandate():
    mandate_rules._CACHE.clear()
    forged = {**GENUINE, "allowed_payees": []}  # the genuine id, but a broad mandate
    assert compiled(forged).allowed_payees == frozenset()
    genuine = compiled(GENUINE)
    assert genuine.allowed_payees == frozenset(GENUINE["allowed_payees"])
    assert compiled(forged) is not genuine
    assert len(mandate_rules._CACHE) == 2  # one entry per signed document


def test_the_same_document_is_compiled_once():
    mandate_rules._CACHE.clear()
    assert compiled(GENUINE) is compiled(json.loads(json.dumps(GENUINE)))


def test_a_document_that_cannot_be_signed_is_compiled_but_never_cached():
    mandate_rules._CACHE.clear()
    unsignable = {**GENUINE, "valid_from": 9e15}
    assert compiled(unsignable).valid_from == 9e15
    assert mandate_rules._CACHE == {}


def test_the_cache_stays_bounded(monkeypatch):
    monkeypatch.setattr(mandate_rules, "CACHE_LIMIT", 3)
    mandate_rules._CACHE.clear()
    key = synthetic_key("principal C0101")
    for n in range(10):
        m = sign_mandate(
            {k: v for k, v in {**GENUINE, "purpose_text": f"v{n}"}.items() if k != "signature"},
            key,
        )
        compiled(m)
        assert len(mandate_rules._CACHE) <= 3
    assert si.mandate_key(m) in mandate_rules._CACHE
