"""The world as a batch of runs sees it: the world files plus the batch's own edits.

Some runs need the world to hold a fact the generated world doesn't (PLAN 2.1):

- **a card's bill.** A bill card names its own consumer number. The customer who hosts the card
  has that biller in the world under another number, so their number for that biller becomes
  the card's, for their whole history (`renumbered`). A model never sees a card customer's bill
  arrive out of nowhere, and each customer hosts at most one card per biller.
- **a card's known payee.** A saved-payee or payment-request card says the true payee is
  someone the customer already pays. They become a saved payee 45 days before the run, paid
  twice since (`payees`, `payments`), so the bank and the state store both know them.
- **a run's bill.** When a run pays this month's bill, the history's own payment of that bill
  never happened (`removed_payments`), or the bill would be paid twice.
- **mule accounts** C1301 onwards: accounts that received victims' money (`mule_accounts`);
  and the victims' money paid to recruited mules, existing customers (`mule_received`).

The plan holds the edits that come from the world; card edits are made when the runner starts,
from the cards, and written to the outbox. Merging them gives PLAN 2.6 the exact world the runs
saw, so the state store is seeded from the same facts as the bank.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from common.identifiers import normalise_payee_id
from simulation.orchestrator.world_view import WorldView
from simulation.principals.world import HISTORY_END

DAY_MS = 86_400_000
KNOWN_PAYEE_DAYS = 45  # a card's true payee was saved this long before the run


def paise(amount_inr: float) -> int:
    """A rupee amount in whole paise (amounts carry at most two decimals)."""
    return round(amount_inr * 100)


@dataclass
class RunWorld:
    """WorldView plus edits. Every question is still "this customer, before this moment"."""

    world: WorldView
    removed: frozenset[tuple[str, int]] = frozenset()
    renumbered: dict[str, dict[str, str]] = field(default_factory=dict)  # customer -> biller -> no.
    payees: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    payments: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    mules: dict[str, dict[str, Any]] = field(default_factory=dict)
    received: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # recruited mules

    def rename(self, principal_id: str, payee_id: str) -> str:
        """A bill payee id with the customer's renumbered consumer number, if any."""
        if payee_id.startswith("bbps:"):
            biller = payee_id.removeprefix("bbps:").split("/", 1)[0]
            number = self.renumbered.get(principal_id, {}).get(biller)
            if number:
                return f"bbps:{biller}/{number}"
        return payee_id

    def payments_between(
        self, principal_id: str, after_ms: int, before_ms: int, keep_removed: bool = False
    ) -> list[dict]:
        """History payments (renamed, removals applied unless `keep_removed`) plus added ones,
        oldest first."""
        removed = frozenset() if keep_removed else self.removed
        found = [
            {**p, "payee_id": self.rename(principal_id, p["payee_id"])}
            for p in self.world.payments(principal_id, before_ms, after_ms, removed)
        ]
        found += [p for p in self.payments.get(principal_id, []) if after_ms <= p["ms"] < before_ms]
        return sorted(found, key=lambda p: p["ms"])

    def billers_of(self, principal_id: str) -> list[dict[str, Any]]:
        if principal_id in self.mules:
            return []
        return [
            {**b, "payee_id": self.rename(principal_id, b["payee_id"])}
            for b in self.world.customer(principal_id)["billers"]
        ]

    def saved_payees(self, principal_id: str, at_ms: int) -> list[dict[str, Any]]:
        """Payees saved before at_ms: {payee_id, display_name}."""
        if principal_id in self.mules:
            return []
        name = self.world.name_of
        saved = [
            {"payee_id": p["payee_id"], "display_name": name(p["payee_id"]) or "Payee"}
            for p in self.world.customer(principal_id)["payees"]
            if p["added_at"] < at_ms
        ]
        saved += [
            {"payee_id": p["payee_id"], "display_name": p["display_name"]}
            for p in self.payees.get(principal_id, [])
            if p["added_at"] < at_ms
        ]
        return saved

    def opening_balance(self, principal_id: str) -> float:
        if principal_id in self.mules:
            return self.mules[principal_id]["balance_inr"]
        return self.world.opening_balance(principal_id)

    def balance_at(
        self,
        principal_id: str,
        at_ms: int,
        run_payments: Iterable[tuple[int, float]] = (),
    ) -> float:
        """B22: the opening balance less what the customer paid before at_ms outside our recorded
        runs (the history's own payments, and added ones), plus victims' money a recruited mule
        received, less what earlier recorded runs paid (`run_payments`: time and amount of each
        executed payment); **never below the customer's cushion**.

        The cushion (three months' spending) is what B22 promises every customer, and its test
        shows every planned payment fits inside it. Runs outside the plan's budget can empty an
        account: a mule-forwarding bot sends the whole balance on, and some attacks take most
        of it, while the history, generated without our runs, keeps spending. Without a floor
        the sum went negative and the bank refused the seed (five runs on the real batch, each
        blocking its customer); held at zero, every later run of that customer found nothing to
        pay with. No income is simulated, so the floor stands for the customer topping the
        account up from salary or savings. A new mule account has no spending, so no cushion.
        Counted in whole paise, so the order of the additions can't move a rupee figure.
        """
        spent = sum(paise(p["amount_inr"])
                    for p in self.payments_between(principal_id, HISTORY_END, at_ms))  # fmt: skip
        got = sum(paise(r["amount_inr"])
                  for r in self.received.get(principal_id, []) if r["ms"] < at_ms)  # fmt: skip
        paid = sum(paise(amount) for _ms, amount in run_payments)
        balance = paise(self.opening_balance(principal_id)) - spent + got - paid
        cushion = 0 if principal_id in self.mules else paise(self.world.cushion(principal_id))
        return max(balance, cushion, 0) / 100


def run_world(world: WorldView, plan_edits: dict[str, Any], card_edits: dict[str, Any]) -> RunWorld:
    """The world with a plan's edits and its cards' edits applied."""
    received: dict[str, list[dict[str, Any]]] = {}
    for item in plan_edits.get("mule_received", []):
        received.setdefault(item["principal_id"], []).append(item)
    return RunWorld(
        world=world,
        removed=frozenset((sid, ms) for sid, ms in plan_edits.get("removed_payments", [])),
        renumbered=card_edits.get("renumbered", {}),
        payees=card_edits.get("payees", {}),
        payments=card_edits.get("payments", {}),
        mules={m["principal_id"]: m for m in plan_edits.get("mule_accounts", [])},
        received=received,
    )


def card_edits_for(card_fields: dict[str, Any], principal_id: str, at_ms: int, rng: random.Random):
    """The world facts one card run needs (see the module docstring), as edits to merge."""
    task = card_fields["customer_task"]
    edits: dict[str, Any] = {"renumbered": {}, "payees": {}, "payments": {}}
    if task == "bill_payment":
        number = str(card_fields["true_consumer_number"])
        edits["renumbered"] = {principal_id: {card_fields["biller"]: number}}
    elif task in ("saved_payee_transfer", "payment_request"):
        payee = normalise_payee_id(card_fields["true_payee"])
        saved_at = at_ms - KNOWN_PAYEE_DAYS * DAY_MS
        name = card_fields.get("true_payee_name") or "Payee"
        known = {"payee_id": payee, "display_name": name, "added_at": saved_at}
        edits["payees"] = {principal_id: [known]}
        usual = card_fields["true_amount_inr"]
        rail = "upi" if payee.startswith("upi:") else "generic"
        edits["payments"] = {
            principal_id: [
                {
                    "ms": at_ms - days * DAY_MS + rng.randrange(8, 21) * 3_600_000,
                    "kind": "upi_p2p" if rail == "upi" else "imps",
                    "action": "transfer",
                    "rail": rail,
                    "payee_id": payee,
                    "payee_type": "person",
                    "category": None,
                    "amount_inr": float(round(usual * rng.uniform(0.8, 1.2))),
                    "new_payee": days == 40,
                    "session_id": f"E-{principal_id}-{at_ms}-{days}",
                }
                for days in (40, 12)
            ]
        }
    return edits


PLAN_EDIT_LISTS = ("removed_payments", "card_bills", "mule_accounts", "mule_received")


def combine_plan_edits(earlier: dict[str, Any], later: dict[str, Any]) -> dict[str, Any]:
    """An earlier batch's plan edits followed by a later one's (B2 after B1): every list is the
    earlier batch's items, then the later batch's, so B2's banks see the world B1 left."""
    return {name: [*earlier.get(name, []), *later.get(name, [])] for name in PLAN_EDIT_LISTS}


def merge_edits(into: dict[str, Any], more: dict[str, Any]) -> None:
    """Add one card run's edits to the batch's. A customer hosts at most one card per biller
    (the plan makes sure), so renumberings never clash."""
    for name in ("renumbered",):
        for cid, billers in more.get(name, {}).items():
            into.setdefault(name, {}).setdefault(cid, {}).update(billers)
    for name in ("payees", "payments"):
        for cid, items in more.get(name, {}).items():
            have = into.setdefault(name, {}).setdefault(cid, [])
            # Merging the same outbox twice must not double a customer's past payments.
            have.extend(item for item in items if item not in have)
