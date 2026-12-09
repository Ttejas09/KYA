"""Payment rails for the mock bank: UPI-style, BBPS-style, and generic."""

from bank.rails.rails import (
    RAIL_SPECS,
    PaymentResult,
    RailSpec,
    execute_payment,
    format_payee_id,
    is_valid_payee_id,
    lookup_payee_name,
)

__all__ = [
    "RAIL_SPECS",
    "PaymentResult",
    "RailSpec",
    "execute_payment",
    "format_payee_id",
    "is_valid_payee_id",
    "lookup_payee_name",
]
