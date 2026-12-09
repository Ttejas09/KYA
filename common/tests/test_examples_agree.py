"""The example files in contracts/examples tell ONE consistent story.

Agent A0007 is registered with one key. The customer's mandate names that key. The gateway
saw that key sign the session's requests, and the label describes that same session.
Golden sessions (PLAN 0.9) will build on this, so a mismatch here would spread.
"""

from __future__ import annotations

import json

from common.contracts import CONTRACTS_DIR
from common.ed25519 import mandate_signature_valid, public_jwk, synthetic_key
from common.jwk import jwk_thumbprint

EXAMPLES = CONTRACTS_DIR / "examples"


def load(name: str):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def test_one_agent_one_key_everywhere():
    card = load("agent_card.example.json")
    mandate = load("mandate.example.json")
    session = load("all_event_types.json")
    identity = next(e for e in session if e["event_type"] == "agent_identity")

    key = card["keys"][0]
    assert jwk_thumbprint(key) == key["kid"]
    assert mandate["agent_id"] == card["agent_id"] == identity["agent_id"]
    assert mandate["agent_key_thumbprint"] == key["kid"]
    assert identity["agent_identity"]["key_thumbprint"] == key["kid"]


def test_label_describes_the_example_session():
    session = load("all_event_types.json")
    label = next(lab for lab in load("labels.example.json") if lab["session_id"] == "S-000001")
    payment = next(e for e in session if e["event_type"] == "transaction")["transaction"]

    assert label["session_id"] == session[0]["session_id"]
    assert label["rail"] == payment["rail"]
    assert label["segments"][0]["from_ms"] == session[0]["timestamp_ms"]


def test_the_customer_really_signed_the_example_mandate():
    # C0042's device key is the synthetic key "principal C0042" (common/ed25519.py). The copy
    # attached to the example payment is checked against this file in test_mandate_contract.py.
    mandate = load("mandate.example.json")
    customer_key = public_jwk(synthetic_key(f"principal {mandate['principal_id']}"))
    assert mandate["principal_key_id"] == customer_key["kid"]
    assert mandate_signature_valid(mandate, customer_key)
