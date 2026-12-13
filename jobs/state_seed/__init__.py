"""The store's seed: the synthetic world and the agent registry, as writes at their own times.

How it works: the world files (data/state/world/, `python kya.py world write`) describe what was
true over the whole timeline, 1 May to 31 Dec 2026. Loading them as one snapshot would show an
early decision facts from later on. So every record becomes a write stamped with the moment it
became true (contracts/STATE_STORE.md), and the store lets each one in only when time gets there:
- item 1, device keys: added at `added_at`, removed at `revoked_at`;
- item 2, profile: when the record starts (`first_day`), then every history session through the
  profile updater, at the moment it ended;
- item 3, saved payees and registered billers, each at its `added_at`;
- item 4, the directory of shops and billers (they have no date: known from the start);
- item 5, each agent card registered at `registered_at`, and a revoked card again at
  `revoked_at`, so nothing before the revocation can see it coming;
- item 7, when each account opened (customers, the people they pay, mule accounts, sign-ups).

**The runs' edits** (`Edits`): once `python kya.py merge` has written data/state/run_world.json
and data/runs.jsonl, the world the runs saw differs from the generated one in a few facts
(simulation/orchestrator/edits.py): a bill card's customer pays that biller under the card's
consumer number for their whole history; a bill a run paid was never paid by the history; a
card's true payee was saved and paid before the run; mule accounts and sign-ups opened. The seed
applies the same edits, so the store and every run's bank start from the same facts.

**A later batch** (B2, decisions/batch-b2.md) is merged into its own folder (data/b2) and was
recorded on top of B1's edits: `world_writes(..., later=[data/b2])` folds its edits after B1's
(`fold_edits`), as the runner did for B2's banks. B2 never renumbers a bill B1 already did.

Training, evaluation and the live service all seed the store from here, so all three see the
same past. Not yet here: the volunteers' sessions' own edits (data/labels/humans/sessions.jsonl)
and the money recruited mules received (`mule_received`, cross-session memory, PLAN 3.15).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from common import state_items as si
from common.agent_registry import read_registry
from common.identifiers import account_payee, normalise_payee_id, upi_payee
from common.state_store import Write
from jobs.payee_history import payee_history_writes
from jobs.payee_history import seed_writes as payee_seed_writes
from jobs.profile_update import payment_writes, profile_writes

FOREVER = 0  # facts with no date of their own are known from the start of time


@dataclass
class Edits:
    """The runs' edits to the world (empty when nothing has been merged yet)."""

    renumbered: dict[str, dict[str, str]] = field(default_factory=dict)  # customer -> biller -> no.
    removed: set[tuple[str, int]] = field(default_factory=set)  # (history session id, payment ms)
    payees: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # saved by card set-up
    payments: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # paid by card set-up
    accounts: list[tuple[str, int]] = field(default_factory=list)  # (payee id, opened ms)

    def rename(self, principal_id: str, payee_id: str) -> str:
        """A bill payee id under the customer's renumbered consumer number, if any."""
        if payee_id.startswith("bbps:"):
            biller = payee_id.removeprefix("bbps:").split("/", 1)[0]
            number = self.renumbered.get(principal_id, {}).get(biller)
            if number:
                return normalise_payee_id(f"bbps:{biller}/{number}")
        return payee_id


def read_edits(data_dir: Path) -> Edits:
    """The edits in data/state/run_world.json and the sign-ups in data/runs.jsonl."""
    edits = Edits()
    world_file = data_dir / "state" / "run_world.json"
    if world_file.is_file():
        run_world = json.loads(world_file.read_text("utf-8"))
        plan, cards = run_world.get("plan", {}), run_world.get("cards", {})
        edits.renumbered = cards.get("renumbered", {})
        edits.removed = {(sid, ms) for sid, ms in plan.get("removed_payments", [])}
        edits.payees = cards.get("payees", {})
        edits.payments = cards.get("payments", {})
        for mule in plan.get("mule_accounts", []):
            for own in (mule["upi_id"], mule["account"]):
                edits.accounts.append((normalise_payee_id(own), mule["account_opened_at"]))
    runs_file = data_dir / "runs.jsonl"
    if runs_file.is_file():
        for line in runs_file.read_text("utf-8").split("\n"):
            if not line:
                continue
            run = json.loads(line)
            for new in run.get("new_customers", []):
                # A sign-up's account opened during its run: known from the run's start on.
                edits.accounts.append((upi_payee(new["upi_id"]), run["at_ms"]))
                edits.accounts.append((account_payee(new["account_no"], new["ifsc"]), run["at_ms"]))
    return edits


def fold_edits(earlier: Edits, later: Edits) -> Edits:
    """A later batch's edits on top of an earlier one's: lists add up, renumbered bills merge
    per customer (a later batch never renumbers a bill an earlier one did, so nothing clashes)."""

    def add_lists(a: dict[str, list], b: dict[str, list]) -> dict[str, list]:
        return {k: a.get(k, []) + b.get(k, []) for k in a.keys() | b.keys()}

    renumbered = {k: dict(v) for k, v in earlier.renumbered.items()}
    for customer, bills in later.renumbered.items():
        renumbered.setdefault(customer, {}).update(bills)
    return Edits(
        renumbered=renumbered,
        removed=earlier.removed | later.removed,
        payees=add_lists(earlier.payees, later.payees),
        payments=add_lists(earlier.payments, later.payments),
        accounts=earlier.accounts + later.accounts,
    )


def run_plan(data_dirs: list[Path]) -> dict[str, Any]:
    """The plan part of each folder's run_world.json, mule lists added up (item 7, 11 seeds)."""
    plan: dict[str, Any] = {}
    for data_dir in data_dirs:
        run_world = data_dir / "state" / "run_world.json"
        more = (
            json.loads(run_world.read_text("utf-8")).get("plan", {}) if run_world.is_file() else {}
        )
        for name, value in more.items():
            plan[name] = plan.get(name, []) + value if isinstance(value, list) else value
    return plan


def first_day_ms(world: Path) -> int:
    """Midnight India time on the history's first day (simulation's HISTORY_START)."""
    return _manifest_day_ms(world, "first_day")


def runs_start_ms(world: Path) -> int:
    """Midnight India time on the runs' first day: the earliest moment the scorer serves."""
    return _manifest_day_ms(world, "runs_start")


def _manifest_day_ms(world: Path, name: str) -> int:
    manifest = json.loads((world / "manifest.json").read_text("utf-8"))
    day = datetime.fromisoformat(manifest[name]).replace(tzinfo=si.IST)
    return int(day.timestamp() * 1000)


def customer_writes(customer: dict[str, Any], since_ms: int, edits: Edits) -> list[Write]:
    pid, src = customer["principal_id"], "world/customers.json"

    def write(ms: int, item: str, key: str, name: str, op: str, value: Any) -> Write:
        return Write(ms, item, key, name, op, value, src)

    # When the bank's record of this customer's habits starts (profile_of's HISTORY_START).
    out = [write(since_ms, "profile", pid, si.SINCE, "set", since_ms)]
    # Item 1: each phone's key, trusted from when it was added until it was revoked.
    for device in customer["devices"]:
        x = device["key"]["x"]
        out.append(write(device["added_at"], "principal_keys", pid, si.KEYS, "include", x))
        if device["revoked_at"] is not None:
            out.append(write(device["revoked_at"], "principal_keys", pid, si.KEYS, "exclude", x))
    # Item 3: saved payees (the world's and a card set-up's) and billers, each from its time.
    for payee in customer["payees"] + edits.payees.get(pid, []):
        payee_id = normalise_payee_id(payee["payee_id"])
        out.append(write(payee["added_at"], "beneficiaries", pid, si.SAVED, "include", payee_id))
    for biller in customer["billers"]:
        payee_id = edits.rename(pid, biller["payee_id"])
        out.append(write(biller["added_at"], "beneficiaries", pid, si.BILLERS, "include", payee_id))
    # Item 7: the customer's own accounts, as payees other customers may pay.
    opened = customer["account_opened_at"]
    for own in (customer["upi_id"], customer["account"]):
        out.append(write(opened, "payee_history", own, si.ACCOUNT_OPENED, "set", opened))
    # Item 2: a card set-up's past payments to the card's true payee (no session of their own).
    for p in edits.payments.get(pid, []):
        out += payment_writes(pid, p, p["ms"], p["session_id"])
    return out


def directory_writes(payees: dict[str, Any], edits: Edits) -> list[Write]:
    src, out = "world/payees.json", []
    opened = [(p["payee_id"], p["account_opened_at"]) for p in payees["people"]] + edits.accounts
    for payee_id, ms in opened:
        out.append(Write(ms, "payee_history", payee_id, si.ACCOUNT_OPENED, "set", ms, src))
    for shop in payees["shops"]:
        for name, value in ((si.PAYEE_TYPE, "merchant"), (si.CATEGORY, shop["merchant_category"])):
            out.append(Write(FOREVER, "payee_directory", shop["payee_id"], name, "set", value, src))
    for biller in payees["billers"]:
        key = f"bbps:{biller['biller_id']}"
        for name, value in ((si.PAYEE_TYPE, "biller"), (si.CATEGORY, biller["category"])):
            out.append(Write(FOREVER, "payee_directory", key, name, "set", value, src))
    return out


def registry_writes(path: Path) -> list[Write]:
    """Item 5: each card as known after registration, and again after any revocation."""
    read_registry(path)  # refuses a broken file (weak keys, one key on two agents ...)
    return si.card_writes(json.loads(Path(path).read_text("utf-8")), "agent_registry.json")


def history_writes(world: Path, edits: Edits) -> list[Write]:
    """Item 2: every history session through the profile updater (the same one live uses),
    without the bills a run paid instead, and under any renumbered consumer number."""
    out = []
    with open(world / "history.jsonl", encoding="utf-8", newline="") as history:
        for line in history.read().split("\n"):
            if not line:
                continue
            visit = json.loads(line)
            pid, sid = visit["principal_id"], visit["session_id"]
            visit["payments"] = [
                {**p, "payee_id": edits.rename(pid, p["payee_id"])}
                for p in visit["payments"]
                if (sid, p["ms"]) not in edits.removed
            ]
            out += profile_writes(visit)
            out += payee_history_writes(visit)  # item 7: who paid whom, and when
    return out


def world_writes(
    state_dir: Path, data_dir: Path | None = None, later: tuple[Path, ...] = ()
) -> list[Write]:
    """Every seed write for the store: the world and the registry in `state_dir`, plus the runs'
    edits merged into `data_dir` (default: the folder holding `state_dir`), then each `later`
    batch's folder on top (module docstring)."""
    world = state_dir / "world"
    data_dirs = [data_dir if data_dir is not None else state_dir.parent, *later]
    edits = read_edits(data_dirs[0])
    for more in data_dirs[1:]:
        edits = fold_edits(edits, read_edits(more))
    since = first_day_ms(world)
    out = []
    for customer in json.loads((world / "customers.json").read_text("utf-8")):
        out += customer_writes(customer, since, edits)
    out += directory_writes(json.loads((world / "payees.json").read_text("utf-8")), edits)
    out += registry_writes(state_dir / "agent_registry.json")
    out += history_writes(world, edits)
    # Items 7 and 11: account holders, money mules received, the simulated watchlist.
    plan = {"plan": run_plan(data_dirs)}
    out += payee_seed_writes(json.loads((world / "customers.json").read_text("utf-8")), plan)
    return out
