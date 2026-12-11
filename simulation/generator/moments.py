"""When each fact a copy depends on last changed (PLAN 3.20): `read_moments(data_dir)`.

A copy goes just before its parent. For the state store to show the copy exactly what it showed
the parent, nothing the scorer reads about that customer, payee or agent may change between the
copy and the parent. So the copy must start after the latest such change before the parent:

- **customer:** a phone key added or revoked, a payee or biller saved, the account opened, a
  history session ending (the profile updater writes then), a card set-up's payee or past payment,
  money a recruited mule received, and every recorded session of theirs ending (its after-session
  updates are written then);
- **payee:** the payee's account opening (people, mule accounts, sign-ups);
- **agent:** its registration and its revocation (design p.14: a revoked agent is blocked, so a
  copy may never cross one), found by the agent's id or by any of its keys' thumbprints (a
  revoked key's signature check names only the key).

A customer a sign-up run opened has no state before that run, so the run's copies (the same
sign-up again) are not fenced in by it. The mandate's own times (issued, valid from, expires) are
read from the parent's log, in copies.py. These are the same facts jobs/state_seed writes into
the store (simulation/ may not import jobs/, so they are read here from the same files).
"""

from __future__ import annotations

import bisect
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from common.identifiers import account_payee, normalise_payee_id, upi_payee
from simulation.dataset.sources import read_jsonl


@dataclass
class Moments:
    """Sorted moments (ms) at which something about a customer, payee or agent changed."""

    customer: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    payee: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    agent: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    # Each registered key's thumbprint: its agent. A failed signature check names only the key.
    agent_of_key: dict[str, str] = field(default_factory=dict)
    # Customers a run opened (sign-ups): run id. Their account opening is the run's own doing.
    opened_by_run: dict[str, str] = field(default_factory=dict)
    # Each recorded session's customers and end, so a unit can leave its own sessions out.
    session_ends: dict[str, list[tuple[int, str]]] = field(
        default_factory=lambda: defaultdict(list)
    )

    def sort(self) -> None:
        for table in (self.customer, self.payee, self.agent, self.session_ends):
            for key in table:
                table[key].sort()


def latest_before(times: list[int], moment: int) -> int | None:
    """The latest time strictly before `moment`, or None. `times` is sorted."""
    at = bisect.bisect_left(times, moment)
    return times[at - 1] if at else None


def session_span(log_path: Path) -> tuple[set[str], int, int]:
    """A recorded session's customers (principal ids on its events), first and last moment."""
    principals, first, last = set(), None, None
    for line in log_path.read_text(encoding="utf-8").split("\n"):
        if not line:
            continue
        event = json.loads(line)
        if event.get("principal_id"):
            principals.add(event["principal_id"])
        ms = event["timestamp_ms"]
        first = ms if first is None else min(first, ms)
        last = ms if last is None else max(last, ms)
    if first is None:
        raise ValueError(f"{log_path.name}: an empty log")
    return principals, first, last


def world_moments(moments: Moments, world: Path) -> None:
    for customer in json.loads((world / "customers.json").read_text("utf-8")):
        times = moments.customer[customer["principal_id"]]
        for device in customer["devices"]:
            times.append(device["added_at"])
            if device["revoked_at"] is not None:
                times.append(device["revoked_at"])
        times += [p["added_at"] for p in customer["payees"]]
        times += [b["added_at"] for b in customer["billers"]]
        times.append(customer["account_opened_at"])
        for own in (customer["upi_id"], customer["account"]):
            moments.payee[normalise_payee_id(own)].append(customer["account_opened_at"])
    for person in json.loads((world / "payees.json").read_text("utf-8"))["people"]:
        moments.payee[normalise_payee_id(person["payee_id"])].append(person["account_opened_at"])
    for visit in read_jsonl(world / "history.jsonl"):
        moments.customer[visit["principal_id"]].append(visit["end_ms"])


def run_moments(moments: Moments, data_dir: Path) -> None:
    run_world = data_dir / "state" / "run_world.json"
    if run_world.is_file():
        edits = json.loads(run_world.read_text("utf-8"))
        cards, plan = edits.get("cards", {}), edits.get("plan", {})
        for pid, payees in cards.get("payees", {}).items():
            moments.customer[pid] += [p["added_at"] for p in payees]
        for pid, payments in cards.get("payments", {}).items():
            moments.customer[pid] += [p["ms"] for p in payments]
        for received in plan.get("mule_received", []):
            moments.customer[received["principal_id"]].append(received["ms"])
        for mule in plan.get("mule_accounts", []):
            moments.customer[mule["principal_id"]].append(mule["account_opened_at"])
            for own in (mule["upi_id"], mule["account"]):
                moments.payee[normalise_payee_id(own)].append(mule["account_opened_at"])
    runs = data_dir / "runs.jsonl"
    for run in read_jsonl(runs) if runs.is_file() else []:
        for new in run.get("new_customers", []):
            moments.opened_by_run[new["customer_id"]] = run["run_id"]
            moments.customer[new["customer_id"]].append(run["at_ms"])
            moments.payee[upi_payee(new["upi_id"])].append(run["at_ms"])
            moments.payee[account_payee(new["account_no"], new["ifsc"])].append(run["at_ms"])


def registry_moments(moments: Moments, registry: Path) -> None:
    for card in json.loads(registry.read_text("utf-8")):
        for key in card["keys"]:
            moments.agent_of_key[key["kid"]] = card["agent_id"]
        moments.agent[card["agent_id"]].append(card["registered_at"])
        if card["revoked_at"] is not None:
            moments.agent[card["agent_id"]].append(card["revoked_at"])


def account_opened(data_dir: Path) -> dict[str, int]:
    """When each customer's account opened: the world's, the mule accounts, the sign-ups."""
    world = data_dir / "state" / "world"
    out = {
        c["principal_id"]: c["account_opened_at"]
        for c in json.loads((world / "customers.json").read_text("utf-8"))
    }
    run_world = data_dir / "state" / "run_world.json"
    if run_world.is_file():
        for mule in (
            json.loads(run_world.read_text("utf-8")).get("plan", {}).get("mule_accounts", [])
        ):
            out[mule["principal_id"]] = mule["account_opened_at"]
    runs = data_dir / "runs.jsonl"
    for run in read_jsonl(runs) if runs.is_file() else []:
        for new in run.get("new_customers", []):
            out[new["customer_id"]] = run["at_ms"]
    return out


def read_moments(data_dir: Path) -> Moments:
    """Every moment a copy must not be placed across, from the world, the runs and the logs."""
    moments = Moments()
    world_moments(moments, data_dir / "state" / "world")
    run_moments(moments, data_dir)
    registry_moments(moments, data_dir / "state" / "agent_registry.json")
    # Every recorded session, dropped ones included: it happened, and the store saw it end.
    for log_path in sorted((data_dir / "raw").glob("S-*.jsonl")):
        principals, _, end = session_span(log_path)
        session_id = log_path.name.removesuffix(".jsonl")
        for pid in principals:
            moments.session_ends[pid].append((end, session_id))
    moments.sort()
    return moments
