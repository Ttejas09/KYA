"""Payment rail definitions and execution for the mock bank (design p.25).

Three rails:
- upi: UPI-style instant rail with name lookup.
- bbps: BBPS-style bill-payment rail with biller + consumer number lookup.
- generic: Account + IFSC transfer rail with NO name lookup.

Every transaction carries `rail` and `payee_type` (`person`, `merchant`, `biller`).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from common.identifiers import (
    account_payee,
    biller_payee,
    merchant_payee,
    normalise_payee_id,
    upi_payee,
)

if TYPE_CHECKING:
    from bank.app.store import BankStore, TransactionRecord

RailName = Literal["upi", "bbps", "generic"]
PayeeType = Literal["person", "merchant", "biller"]
ActionType = Literal["transfer", "merchant_payment", "bill_payment", "request_payment"]

PAYEE_ID_RE = re.compile(r"(upi|acct|bbps|merchant):\S+")


@dataclass(frozen=True)
class RailSpec:
    rail: RailName
    label: str
    supports_name_lookup: bool
    description: str


RAIL_SPECS: dict[RailName, RailSpec] = {
    "upi": RailSpec(
        rail="upi",
        label="UPI-style",
        supports_name_lookup=True,
        description="Instant VPA transfer with verified name lookup.",
    ),
    "bbps": RailSpec(
        rail="bbps",
        label="BBPS-style",
        supports_name_lookup=True,
        description="Bharat Bill Payment System with biller and consumer lookup.",
    ),
    "generic": RailSpec(
        rail="generic",
        label="Generic (Account + IFSC)",
        supports_name_lookup=False,
        description="Bank account transfer with no name lookup.",
    ),
}

# Synthetic directory used by the UPI and BBPS name-lookup simulation.
# Generic rail intentionally has no directory lookup (design p.25).
SYNTHETIC_DIRECTORY: dict[str, str] = {
    "upi:meera.sharma@okfake": "Meera Sharma",
    "upi:rohan.verma@okfake": "Rohan Verma",
    "upi:kavita.nair@okfake": "Kavita Nair",
    "upi:arjun.patel@okfake": "Arjun Patel",
    "upi:suresh.k@okfake": "Suresh Kumar",
    "upi:chai.corner@okfake": "Demo Chai Corner Supply",
    "upi:metro.electronics@okfake": "Demo Metro Electronics",
    "upi:fresh.mart@okfake": "Demo FreshMart Groceries",
    "bbps:citypower/900112233": "Aarav Mehta (CityPower)",
    "bbps:metronet_demo/44005566": "Aarav Mehta (MetroNet Demo)",
    "bbps:aakash_gas_demo/77889900": "Priya Nair (Aakash Demo Gas)",
}


@dataclass(frozen=True)
class PaymentResult:
    ok: bool
    message: str
    transaction: TransactionRecord | None = None


def is_valid_payee_id(payee_id: str) -> bool:
    """True when payee_id matches the contract's scheme:value pattern (no whitespace)."""
    return bool(PAYEE_ID_RE.fullmatch(payee_id)) and len(payee_id) <= 160


def format_payee_id(
    rail: RailName,
    payee_type: PayeeType,
    identifier: str,
    ifsc: str = "",
    biller_id: str = "",
) -> str:
    """The payee's one normalised id (contracts/EVENTS.md), built by common/identifiers.py.

    Raises ValueError when the typed value can't be a payee (a UPI id with no "@", an IFSC of
    the wrong shape), so the form can say so instead of saving a broken id. Spaces people type
    inside account or consumer numbers are removed, so "5010 0012 3456" is accepted.
    """
    if payee_type == "merchant" and rail == "generic":
        return merchant_payee(identifier)
    if rail == "upi":
        return upi_payee(identifier)
    if rail == "bbps":
        return biller_payee(biller_id, identifier)
    return account_payee(identifier, ifsc)


def lookup_payee_name(
    rail: RailName, payee_id: str, directory: Mapping[str, str] = SYNTHETIC_DIRECTORY
) -> str | None:
    """Simulate rail name lookup. Returns None for the generic rail.

    directory is the bank's own (the seed's, contract 1.11.0); the demo directory above is the
    default for the demo seed and for tests.
    """
    spec = RAIL_SPECS.get(rail)
    if spec is None or not spec.supports_name_lookup:
        return None
    try:
        return directory.get(normalise_payee_id(payee_id))
    except ValueError:
        return None


def execute_payment(
    store: BankStore,
    customer_id: str,
    rail: RailName,
    payee_type: PayeeType,
    payee_id: str,
    payee_name: str,
    amount_inr: float,
    action: ActionType,
    merchant_category: str | None = None,
    note: str = "",
    outcome_status: str = "executed",
) -> PaymentResult:
    """Validate and execute a synthetic payment on the chosen rail."""
    if rail not in RAIL_SPECS:
        return PaymentResult(ok=False, message=f"Unsupported rail: {rail}")
    if not is_valid_payee_id(payee_id):
        return PaymentResult(ok=False, message="Invalid payee identifier format.")

    customer = store.customers.get(customer_id)
    if customer is None:
        return PaymentResult(ok=False, message="Customer not found.")

    rounded = round(amount_inr, 2)
    # NaN slips past "<= 0" (every comparison with NaN is false) and would turn the balance into
    # NaN, after which every balance check passes; infinity can't be paid either.
    if not math.isfinite(rounded) or rounded <= 0:
        return PaymentResult(ok=False, message="Amount must be greater than ₹0.")

    if customer.balance_inr < rounded:
        return PaymentResult(
            ok=False,
            message=f"Insufficient balance (available ₹{customer.balance_inr:,.2f}).",
        )

    customer.balance_inr = round(customer.balance_inr - rounded, 2)
    tx = store.record_transaction(
        customer_id=customer_id,
        action=action,
        rail=rail,
        payee_type=payee_type,
        payee_id=payee_id,
        payee_name=payee_name,
        amount_inr=rounded,
        merchant_category=merchant_category,
        note=note,
        outcome_status=outcome_status,
    )
    return PaymentResult(
        ok=True,
        message=f"Paid ₹{rounded:,.2f} to {payee_name} via {RAIL_SPECS[rail].label}.",
        transaction=tx,
    )
