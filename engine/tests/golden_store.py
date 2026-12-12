"""A state store holding what each golden session declares (its `store_facts`), for the tests.

How it works: a golden's expected.json lists the facts it assumes the bank already knew, such
as "C0101's median bill is ₹1,800" or "this payee had 7 distinct payers in 24 hours". Each
fact becomes a write into a real `StateStore`, in the layout of common/state_items.py, and the
agent registry's cards go in at their own times. The test then scores the golden with a view
as of its decision moment, exactly as the service does.

Facts are known "from the start of time" (0 ms), except an account's age, which is turned into
an opening moment that many days before the decision. Usual hours ("18:00-22:00") become five
past sessions in each of those hours; agents used become one past session each. Facts the
built lanes don't read (a balance) are left out.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common import state_items as si
from common.agent_registry import read_registry
from common.ed25519 import public_jwk, synthetic_key
from common.jwk import jwk_thumbprint
from common.near_copies import near_copy_writes, visit_minhash
from common.state_store import StateStore, StateView, Write
from engine.score import decision_point, decision_time

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_FILE = ROOT / "data" / "state" / "agent_registry.json"
DAY_MS = 86_400_000
SRC = "golden store_facts"


def golden_writes(facts: dict[str, Any], at_ms: int) -> list[Write]:
    out: list[Write] = []

    def put(item: str, key: str, field: str, op: str, value: Any, ms: int = 0) -> None:
        out.append(Write(ms, item, key, field, op, value, SRC))

    for key, fact in facts.items():
        if key.startswith("C"):  # a customer
            if "device_key" in fact:  # the goldens record the key's thumbprint
                jwk = public_jwk(synthetic_key(f"principal {key}"))
                assert jwk_thumbprint(jwk) == fact["device_key"]
                put("principal_keys", key, si.KEYS, "include", jwk["x"])
            for device in fact.get("known_devices", []):
                put("profile", key, si.DEVICE_HASHES, "include", device)
            if "usual_hours_ist" in fact:  # "18:00-22:00": sessions started from 18 to 21
                start, end = (int(t.split(":")[0]) for t in fact["usual_hours_ist"].split("-"))
                hours = range(start, end) if start < end else [*range(start, 24), *range(end)]
                for hour in hours:
                    put("profile", key, f"{si.HOUR}/{hour}", "add", 5)
                put("profile", key, si.SESSIONS, "add", 5 * len(hours))
            for agent in fact.get("agents_used", []):
                put("profile", key, f"{si.AGENT_SESSIONS}/{agent}", "add", 1)
            for biller in fact.get("registered_billers", []):
                put("beneficiaries", key, si.BILLERS, "include", biller)
            for name, kind in (
                ("median_bill_inr", "utilities"),
                ("median_transfer_inr", "transfer"),
            ):
                if fact.get(name):
                    put("profile", key, f"{si.AMOUNTS}/{kind}", "append", fact[name])
            if "received_last_50_min_inr" in fact:  # money passing straight through (item 8)
                # As the memory updater writes it: each payer's credit in its hour's buckets,
                # the first one 50 minutes before the decision.
                memory, payers = f"principal:{key}", fact["distinct_payers_last_50_min"]
                total = si.paise(fact["received_last_50_min_inr"])
                for n in range(payers):
                    moment = at_ms - 50 * 60_000 + n * 60_000
                    share = total // payers + (total % payers if n == 0 else 0)
                    hour = si.hour_of(moment)
                    put("memory", memory, f"{si.CREDIT_PAISE}/{hour}", "add", share)
                    put("memory", memory, f"{si.CREDIT_PAYERS}/{hour}", "include", f"P{n}")
                    put("memory", memory, f"{si.FIRST_CREDIT}/{hour}", "min", moment)
        elif key.startswith("A"):  # an agent's reputation (item 9)
            put("reputation", key, "sessions", "set", fact.get("sessions", 1))
            put("reputation", key, "incidents", "set", fact.get("incidents", 0))
        elif key.startswith("dh_"):  # a device's cross-session memory (item 8)
            device = f"device:{key}"
            for n in range(fact.get("signups_last_3h", 0)):  # sign-ups 15 minutes apart
                put("memory", device, si.SIGNUP_MS, "append", at_ms - (n + 1) * 15 * 60_000)
        else:  # a payee
            if "account_age_days" in fact:
                opened = at_ms - fact["account_age_days"] * DAY_MS
                put("payee_history", key, si.ACCOUNT_OPENED, "set", opened, ms=opened)
            if "distinct_payers_24h" in fact:  # that many payers, in the hour before
                payers = [f"P{n}" for n in range(fact["distinct_payers_24h"])]
                bucket = f"{si.PAYERS_HLL}/{si.hour_of(at_ms) - 1}"
                put("memory", f"payee:{key}", bucket, "set", si.hll_text(payers))
    return out


def golden_view(
    facts: dict[str, Any], log: list[dict[str, Any]], extra: list[Write] = ()
) -> StateView:
    """A fresh store with the golden's facts and the registry, viewed at its decision moment.
    `extra` adds writes of a test's own (a counter, a broken record) before that moment."""
    at_ms = decision_time(log)
    read_registry(REGISTRY_FILE)  # the same checks the bank and the service make
    store = StateStore()
    store.schedule(si.card_writes(json.loads(REGISTRY_FILE.read_text("utf-8")), "registry"))
    store.schedule(golden_writes(facts, at_ms))
    # A device fact of N near-identical sessions: N earlier visits of this visit's own shape,
    # ended in the hour before (the near-copy index matches on the visit, common/near_copies.py).
    copies = max([f.get("near_identical_sessions", 0) for f in facts.values()] + [0])
    values = visit_minhash(decision_point(log)) if copies else None
    for n in range(copies if values else 0):
        store.schedule(near_copy_writes(f"GOLDEN-COPY-{n}", at_ms - (n + 1) * 600_000, values))
    store.schedule(extra)
    return store.view(at_ms)
