"""The memory updater: what one finished visit adds to the bank's cross-session memory (item 8).

Design p.19, PLAN 3.15, contracts/STATE_STORE.md. Some fraud only shows across sessions: twenty
customers paying one new account in a day, a phone opening account after account, a script
running the same visit a hundred times, money arriving and leaving at once. No single log shows
it, so after each visit (in time order, never from labels: invariant 6) this updater turns what
the bank saw into timed writes, all at the visit's end. The engine reads them back through
`common/state_items.py` (`payee_memory`, `device_memory`, `principal_memory`), always as of its
own moment, so a count "in the last 24 hours" is right whenever it is read: the writes go into
hour buckets and the read adds up the hours before it.

What it remembers:
- **distinct payers per payee**, per hour: a HyperLogLog sketch (Apache DataSketches) per payee
  and hour, read back and updated in the store, so a restart loses nothing. Every payment the
  customer *submitted* counts, whatever KYA decided: a mule KYA blocked is still being paid;
- **payment counts** per payee and per bill consumer number (whichever biller), per hour: one
  count-min sketch per hour for every key, kept here in memory; the store gets each touched
  key's estimate. Count-min over-counts, never under-counts;
- **sign-ups per device and network fingerprint**: the moment of each sign-up form sent;
- **near-identical sessions**: each visit's shape as a MinHash (datasketch) in a banded index in
  the store (common/near_copies.py), which the engine queries with the visit it is deciding;
- **money in, then out**: an executed payment into a customer's own account (`account_owners`)
  credits that customer, with the payer, so their next payment out can be read against it.

Memory starts empty at the runs' window: the six-month history isn't replayed into it (the
lead's choice, PLAN 3.15), so the live service and every replay build it
from observed visits only.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import datasketches

from common import state_items as si
from common.identifiers import account_payee, normalise_payee_id, upi_payee
from common.near_copies import near_copy_writes, visit_minhash
from common.state_store import Write

SIGNUP_PAGE = "/signup"
CM_HASHES, CM_BUCKETS, CM_SEED = 4, 2048, 7  # about 0.13% of the hour's payments, 98% of the time
KEEP_COUNT_HOURS = 48  # older count-min hours are never touched again by a visit ending now

Written = Callable[..., Any]  # store.written(item, key, field, default)


def nothing_written(item: str, key: str, field: str, default: Any = None) -> Any:
    return default


@dataclass
class MemoryUpdater:
    """One per store (the service, or one replay). Visits must arrive in the order they ended."""

    owners: dict[str, str] = field(default_factory=dict)  # own account payee id -> customer id
    _counts: dict[int, Any] = field(default_factory=dict)  # hour -> count-min sketch
    _seen: set = field(default_factory=set)  # visits already observed: a second /observe is a no-op

    def writes(self, log: list[dict[str, Any]], written: Written = nothing_written) -> list[Write]:
        events = sorted(log, key=lambda e: e["timestamp_ms"])
        if not events or events[0]["session_id"] in self._seen:
            return []
        sid, end = events[0]["session_id"], events[-1]["timestamp_ms"]
        self._seen.add(sid)
        out: list[Write] = []
        sketches: dict[tuple[str, str], str] = {}  # this visit's updated HLL buckets

        def write(key: str, name: str, op: str, value: Any) -> None:
            out.append(Write(end, "memory", key, name, op, value, sid))

        outcomes = {
            e["payment_outcome"]["transaction_event_id"]: e["payment_outcome"]["status"]
            for e in events
            if e["event_type"] == "payment_outcome"
        }
        for e in events:
            if e["event_type"] != "transaction" or not e.get("principal_id"):
                continue
            payer, payee = e["principal_id"], _normalised(e["transaction"]["payee_id"])
            hour = si.hour_of(e["timestamp_ms"])
            key, name = f"payee:{payee}", f"{si.PAYERS_HLL}/{hour}"
            before = sketches.get((key, name)) or written("memory", key, name)
            sketches[(key, name)] = si.hll_text([payer], before)
            for counted in [key] + ([f"consumer:{c}"] if (c := consumer_number(payee)) else []):
                write(counted, f"{si.PAYMENT_COUNT}/{hour}", "set", self._count(counted, hour))
            owner = self.owners.get(payee)
            if outcomes.get(e["event_id"]) == "executed" and owner and owner != payer:
                credited = f"principal:{owner}"
                write(credited, f"{si.CREDIT_PAISE}/{hour}", "add", si.paise(_amount(e)))
                write(credited, f"{si.CREDIT_PAYERS}/{hour}", "include", payer)
                write(credited, f"{si.FIRST_CREDIT}/{hour}", "min", e["timestamp_ms"])
        for (key, name), text in sketches.items():
            write(key, name, "set", text)

        fingerprints = [f"device:{d}" for d in _first(events, "device", "device_hash")]
        fingerprints += [f"network:{n}" for n in _first(events, "client", "network_hash")]
        for e in events:
            if e["event_type"] == "form_submit" and e.get("page") == SIGNUP_PAGE:
                for key in fingerprints:
                    write(key, si.SIGNUP_MS, "append", e["timestamp_ms"])
        cut = decided_part(events)  # the part the scorer saw, so the two shapes compare
        if (values := visit_minhash(cut)) is not None:
            out += near_copy_writes(sid, end, values)
        return out

    def _count(self, key: str, hour: int) -> int:
        if hour not in self._counts:
            self._counts[hour] = datasketches.count_min_sketch(CM_HASHES, CM_BUCKETS, CM_SEED)
            for old in [h for h in self._counts if h < hour - KEEP_COUNT_HOURS]:
                del self._counts[old]
        self._counts[hour].update(key)
        return round(self._counts[hour].get_estimate(key))


def decided_part(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The visit up to its last payment (the engine's decision point), or all of it."""
    last = max((n for n, e in enumerate(events) if e["event_type"] == "transaction"), default=None)
    return events if last is None else events[: last + 1]


def consumer_number(payee_id: str) -> str | None:
    """A bill payee's consumer number (`bbps:<biller>/<number>`), whichever biller it is under."""
    if payee_id.startswith("bbps:") and "/" in payee_id:
        return payee_id.split("/", 1)[1]
    return None


def account_owners(state_dir: Path, data_dir: Path | None = None) -> dict[str, str]:
    """Which customer owns each account and UPI id a payment can be sent to: the world's
    customers, the runs' mule accounts and sign-ups. Facts of the bank's own ledger, not labels."""
    data_dir = data_dir if data_dir is not None else state_dir.parent
    owners: dict[str, str] = {}
    customers = state_dir / "world" / "customers.json"
    if customers.is_file():
        for c in json.loads(customers.read_text("utf-8")):
            for own in (c["upi_id"], c["account"]):
                owners[_normalised(own)] = c["principal_id"]
    run_world = data_dir / "state" / "run_world.json"
    if run_world.is_file():
        plan = json.loads(run_world.read_text("utf-8")).get("plan", {})
        for mule in plan.get("mule_accounts", []):
            for own in (mule["upi_id"], mule["account"]):
                owners[_normalised(own)] = mule["principal_id"]
    runs = data_dir / "runs.jsonl"
    if runs.is_file():
        for line in runs.read_text("utf-8").split("\n"):
            for new in json.loads(line).get("new_customers", []) if line else []:
                owners[upi_payee(new["upi_id"])] = new["customer_id"]
                owners[account_payee(new["account_no"], new["ifsc"])] = new["customer_id"]
    return owners


def _first(events: list[dict[str, Any]], part: str, name: str) -> list[str]:
    for e in events:
        value = e.get(part, {}).get(name) if isinstance(e.get(part), dict) else None
        if isinstance(value, str) and value:
            return [value]
    return []


def _amount(event: dict[str, Any]) -> float:
    return float(event["transaction"]["amount"])


def _normalised(payee_id: str) -> str:
    try:
        return normalise_payee_id(payee_id)
    except ValueError:
        return payee_id
