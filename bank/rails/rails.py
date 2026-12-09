"""Payment rail definitions and execution for the mock bank (design p.25).

Three rails:
- upi: UPI-style instant rail with name lookup.
- bbps: BBPS-style bill-payment rail with biller + consumer number lookup.
- generic: Account + IFSC transfer rail with NO name lookup.

Every transaction carries `rail` and `payee_type` (`person`, `merchant`, `biller`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from bank.app.store import BankStore, TransactionRecord

RailName = Literal["upi", "bbps", "generic"]
PayeeType = Literal["person", "merchant", "biller"]
ActionType = Literal["transfer", "merchant_payment", "bill_payment", "request_payment"]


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
    "upi:meera.sharma@okbank": "Meera Sharma",
    "upi:rohan.verma@okbank": "Rohan Verma",
    "upi:kavita.nair@okbank": "Kavita Nair",
    "upi:arjun.patel@okbank": "Arjun Patel",
    "upi:chai.corner@okbank": "Chai Corner Merchant",
    "upi:metro.electronics@okbank": "Metro Electronics",
    "upi:fresh.mart@okbank": "FreshMart Groceries",
    "bbps:bescom/900112233": "Aarav Mehta (BESCOM)",
    "bbps:jiofiber/44005566": "Aarav Mehta (JioFiber)",
    "bbps:igl/77889900": "Priya Nair (IGL Gas)",
}


@dataclass(frozen=True)
class PaymentResult:
    ok: bool
    message: str
    transaction: TransactionRecord | None = None


def format_payee_id(
    rail: RailName,
    payee_type: PayeeType,
    identifier: str,
    ifsc: str = "",
    biller_id: str = "",
) -> str:
    """Return a normalised payee_id matching contracts/event.base.schema.json."""
    clean_id = identifier.strip()
    if payee_type == "merchant" and rail == "generic":
        return f"merchant:{clean_id.lower()}"
    if rail == "upi":
        return f"upi:{clean_id.lower()}"
    if rail == "bbps":
        biller = biller_id.strip().lower()
        return f"bbps:{biller}/{clean_id}"
    clean_ifsc = ifsc.strip().upper()
    return f"acct:{clean_id}@{clean_ifsc}"


def lookup_payee_name(rail: RailName, payee_id: str) -> str | None:
    """Simulate rail name lookup. Returns None for the generic rail."""
    spec = RAIL_SPECS.get(rail)
    if spec is None or not spec.supports_name_lookup:
        return None
    return SYNTHETIC_DIRECTORY.get(payee_id.lower())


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
) -> PaymentResult:
    """Validate and execute a synthetic payment on the chosen rail."""
    if rail not in RAIL_SPECS:
        return PaymentResult(ok=False, message=f"Unsupported rail: {rail}")

    customer = store.customers.get(customer_id)
    if customer is None:
        return PaymentResult(ok=False, message="Customer not found.")

    rounded = round(amount_inr, 2)
    if rounded <= 0:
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
    )
    return PaymentResult(
        ok=True,
        message=f"Paid ₹{rounded:,.2f} to {payee_name} via {RAIL_SPECS[rail].label}.",
        transaction=tx,
    )
