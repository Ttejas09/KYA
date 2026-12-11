"""The synthetic world as the orchestrator reads it (PLAN 2.1, from the files PLAN 1.12 writes).

The world files are byte-identical on every laptop (`python kya.py world write`), so two laptops
running parts of one plan see the same customers. load_world() refuses files that don't match
their own manifest, and the plan records the world's digest, so a runner on a laptop with a stale
world stops before it records anything.

Everything here is a question about one customer before one moment, because a run happens at a
moment on the simulated timeline and the bank must look exactly as it would then.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from simulation.principals.world import HISTORY_END, RUNS_END
from simulation.principals.world_files import WORLD_DIR, world_digest

WORLD_FILES = ("customers.json", "payees.json", "history.jsonl", "profiles.json", "manifest.json")
# B22: a customer's balance on 1 Nov covers what they will spend in November and December outside
# our runs, plus three months of their usual spending. No income is simulated (1.12), so the
# balance falls through the runs window and ends near three months' spending: never overdrawn by
# the customer's own history, and different between customers the way their spending is.
OPENING_MONTHS_OF_SPENDING = 3
HISTORY_MONTHS = 6  # May to October: the months the opening balance is averaged over


@dataclass
class WorldView:
    """The world files, indexed. `sessions` holds each customer's history, in start order."""

    customers: dict[str, dict[str, Any]]
    people: dict[str, dict[str, Any]]
    shops: dict[str, dict[str, Any]]
    billers: dict[str, dict[str, Any]]
    sessions: dict[str, list[dict[str, Any]]]
    digest: str

    def customer(self, principal_id: str) -> dict[str, Any]:
        return self.customers[principal_id]

    def payments(
        self,
        principal_id: str,
        before_ms: int,
        after_ms: int = 0,
        removed: frozenset[tuple[str, int]] = frozenset(),
    ) -> list[dict[str, Any]]:
        """The customer's history payments made in [after_ms, before_ms), oldest first.

        `removed` names payments (session id, time) a run took the place of: when a run pays
        this month's bill, the history's own payment of that bill never happened (edits.py).
        """
        found = []
        for session in self.sessions.get(principal_id, []):
            if session["start_ms"] >= before_ms:
                break
            for payment in session["payments"]:
                key = (session["session_id"], payment["ms"])
                if after_ms <= payment["ms"] < before_ms and key not in removed:
                    found.append({**payment, "session_id": session["session_id"]})
        return found

    def opening_balance(self, principal_id: str) -> float:
        """The balance on 1 Nov (B22): the runs window's own spending plus three months' worth."""
        before = sum(p["amount_inr"] for p in self.payments(principal_id, HISTORY_END))
        during = sum(p["amount_inr"] for p in self.payments(principal_id, RUNS_END, HISTORY_END))
        return round(during + OPENING_MONTHS_OF_SPENDING * before / HISTORY_MONTHS, 2)

    def cushion(self, principal_id: str) -> float:
        """B22: three months of the customer's average monthly spending (May to October)."""
        before = sum(p["amount_inr"] for p in self.payments(principal_id, HISTORY_END))
        return round(OPENING_MONTHS_OF_SPENDING * before / HISTORY_MONTHS, 2)

    def name_of(self, payee_id: str) -> str | None:
        """The name an account is registered in, as a name lookup would answer it."""
        for table in (self.people, self.shops):
            if payee_id in table:
                return table[payee_id]["display_name"]
        return self._customer_names.get(payee_id)

    @cached_property
    def _customer_names(self) -> dict[str, str]:
        names = {}
        for customer in self.customers.values():
            names[customer["upi_id"]] = customer["name"]
            names[customer["account"]] = customer["name"]
            for bill in customer["billers"]:
                names[bill["payee_id"]] = customer["name"]
        return names

    def customer_names(self) -> dict[str, str]:
        """Each customer's own accounts and bills, under the customer's name (a fresh copy)."""
        return dict(self._customer_names)


HUMAN_CUSTOMER_COUNT = 40  # 50-100 volunteer sessions at 2-3 cards each: up to ~40 people
HUMAN_BILLER = "citypower"  # card H02 pays a CityPower bill


def human_customers(world: WorldView) -> list[str]:
    """The customers kept for volunteers (PLAN 2.2): the last 40 who pay a CityPower bill.

    The run plan never uses them. A volunteer's session happens on the real clock, outside the
    plan, so if a planned run also acted for the same customer, the two banks would disagree
    about that customer's payees and balance.
    """
    payers = [
        cid
        for cid in sorted(world.customers)
        if any(b["biller_id"] == HUMAN_BILLER for b in world.customers[cid]["billers"])
    ]
    return payers[-HUMAN_CUSTOMER_COUNT:]


def username(customer: dict[str, Any]) -> str:
    """The customer's login: their UPI handle's local part, e.g. kiran.kamath1001."""
    return customer["upi_id"].removeprefix("upi:").split("@", 1)[0]


def password(customer: dict[str, Any]) -> str:
    """A synthetic password (no real person has one). Bots that 'stole' it are given it."""
    return f"synthetic-pass-{customer['principal_id'].removeprefix('C')}"


def read_world_texts(world_dir: Path = WORLD_DIR) -> dict[str, str]:
    """The world files' exact text. Raises if any is missing (run `python kya.py world write`)."""
    texts = {}
    for name in WORLD_FILES:
        path = world_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"{path} is missing: run `python kya.py world write`")
        texts[name] = path.read_bytes().decode("utf-8")
    return texts


def load_world(world_dir: Path = WORLD_DIR) -> WorldView:
    """Read and index the world, after checking each file against its manifest."""
    texts = read_world_texts(world_dir)
    manifest = json.loads(texts["manifest.json"])
    for name, expected in manifest["sha256"].items():
        if hashlib.sha256(texts[name].encode("utf-8")).hexdigest() != expected:
            raise ValueError(f"{name} doesn't match its manifest: run `python kya.py world write`")

    payees = json.loads(texts["payees.json"])
    sessions: dict[str, list[dict[str, Any]]] = {}
    for line in texts["history.jsonl"].split("\n"):
        if line:
            session = json.loads(line)
            sessions.setdefault(session["principal_id"], []).append(session)
    for history in sessions.values():
        history.sort(key=lambda s: (s["start_ms"], s["session_id"]))
    return WorldView(
        customers={c["principal_id"]: c for c in json.loads(texts["customers.json"])},
        people={p["payee_id"]: p for p in payees["people"]},
        shops={s["payee_id"]: s for s in payees["shops"]},
        billers={b["biller_id"]: b for b in payees["billers"]},
        sessions=sessions,
        digest=world_digest(texts),
    )
