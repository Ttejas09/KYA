"""Payee identifiers: one spelling for every payee (design p.11, p.16).

Payee origin (p.16) traces each payee in a payment back to the earliest event where it
appeared, and compares it with the mandate's bound payees and the customer's records. That only
works if a payee is always spelled the same way, however someone typed it. So every payee id is
written as scheme:value, and built only by these functions:

| Scheme   | Example                         | Rule                                               |
|----------|---------------------------------|----------------------------------------------------|
| upi      | upi:ramesh@okfake               | the UPI ID, lower-cased (p.16)                     |
| acct     | acct:50100012345678@FAKE0000123 | account digits joined to the IFSC, upper-cased     |
| bbps     | bbps:citypower/123456789        | biller id lower-cased / consumer number upper-cased |
| merchant | merchant:m-0042                 | the merchant id, lower-cased                       |

The casing rule: names people type online (UPI IDs, our biller and merchant ids) are lower case;
codes printed on paper (IFSC, consumer numbers) are upper case, as banks and bills print them.
Spaces around a value are always trimmed. Spaces inside a value are removed only from account
and consumer numbers (and hyphens from account numbers), because people type numbers in groups
and the digits stay in order. Anywhere else a space inside is refused: joining "ramesh k@bank"
into "rameshk@bank" could silently turn one payee into a different one. Anything that can't be a
payee raises ValueError, so a malformed id never quietly matches, or fails to match, a real one.
"""

from __future__ import annotations

import re

# Our rule for synthetic data, not NPCI's full grammar: a handle, "@", then the provider.
_UPI_ID = re.compile(r"[a-z0-9._-]+@[a-z0-9.-]+")
# RBI NEFT FAQ, question 4: 11 characters; 4 letters for the bank, "0", 6 for the branch.
_IFSC = re.compile(r"[A-Z]{4}0[A-Z0-9]{6}")
_ACCOUNT_NUMBER = re.compile(r"[0-9]+")
_BILLER_ID = re.compile(r"[a-z0-9_-]+")
_CONSUMER_NUMBER = re.compile(r"[A-Z0-9-]+")
_MERCHANT_ID = re.compile(r"[a-z0-9._-]+")


def _trimmed(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError("a payee identifier part must be text")
    return text.strip()


def _number_without_spaces(text: str) -> str:
    """For numbers people type in groups ("5010 0012 3456"): the digits stay in order."""
    return "".join(_trimmed(text).split())


def _checked(value: str, shape: re.Pattern[str], what: str) -> str:
    if not shape.fullmatch(value):
        raise ValueError(f"not a valid {what}: {value!r}")
    return value


def upi_payee(upi_id: str) -> str:
    """upi:<UPI ID>, lower-cased: "Ramesh@OKFake " -> "upi:ramesh@okfake"."""
    return "upi:" + _checked(_trimmed(upi_id).lower(), _UPI_ID, "UPI ID")


def account_payee(account_number: str, ifsc: str) -> str:
    """acct:<account number>@<IFSC>: "5010 0012-345678", "fake0000123" -> "acct:...@FAKE0000123"."""
    number = _number_without_spaces(account_number).replace("-", "")
    code = _trimmed(ifsc).upper()
    return (
        f"acct:{_checked(number, _ACCOUNT_NUMBER, 'account number')}"
        f"@{_checked(code, _IFSC, 'IFSC')}"
    )


def biller_payee(biller_id: str, consumer_number: str) -> str:
    """bbps:<biller>/<consumer number>: "CityPower", "123 456 789" -> "bbps:citypower/123456789"."""
    biller = _checked(_trimmed(biller_id).lower(), _BILLER_ID, "biller id")
    consumer = _number_without_spaces(consumer_number).upper()
    consumer = _checked(consumer, _CONSUMER_NUMBER, "consumer number")
    return f"bbps:{biller}/{consumer}"


def merchant_payee(merchant_id: str) -> str:
    """merchant:<merchant id>, lower-cased."""
    return "merchant:" + _checked(_trimmed(merchant_id).lower(), _MERCHANT_ID, "merchant id")


def normalise_payee_id(payee_id: str) -> str:
    """Rewrite an existing scheme:value id in its one normalised spelling.

    For ids that arrive already joined, e.g. a mandate's allowed_payees or a payee id in a log.
    Normalising a normalised id changes nothing.
    """
    scheme, separator, value = _trimmed(payee_id).partition(":")
    if not separator:
        raise ValueError(f"a payee id is scheme:value, got {payee_id!r}")
    scheme = scheme.lower()
    if scheme == "upi":
        return upi_payee(value)
    if scheme == "acct":
        number, at, ifsc = value.rpartition("@")
        if not at:
            raise ValueError(f"an account payee id is acct:<number>@<IFSC>, got {payee_id!r}")
        return account_payee(number, ifsc)
    if scheme == "bbps":
        biller, slash, consumer = value.partition("/")
        if not slash:
            raise ValueError(f"a biller payee id is bbps:<biller>/<consumer>, got {payee_id!r}")
        return biller_payee(biller, consumer)
    if scheme == "merchant":
        return merchant_payee(value)
    raise ValueError(f"unknown payee scheme {scheme!r}: use upi, acct, bbps or merchant")
