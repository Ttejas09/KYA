"""Display helpers for the bank's templates: how money, dates and ids look on screen.

These only change what a person reads. Stored values, form values, log events and the
scorer never see this formatting (FRONTEND_UPGRADE.md rule 12 allows small display helpers).
"""

from __future__ import annotations

import math
from datetime import datetime

from jinja2 import Environment

# How the badges name each rail. "generic" is the store's word for an account + IFSC
# transfer, so the screen says that instead.
RAIL_LABELS = {"upi": "UPI", "bbps": "BBPS", "generic": "Account + IFSC"}


def indian_amount(amount: float) -> str:
    """84500 -> '84,500.00'; 150000 -> '1,50,000.00' (Indian digit grouping, two decimals).

    Indian grouping puts a comma after the last three digits, then after every two. The
    rupee sign and the plus or minus are added by the template, so the number can sit
    inside "₹…" or "−₹…" without doubling up.
    """
    if not math.isfinite(amount):
        # A NaN or infinite balance is a bug elsewhere (CONTEXT §6); show it, don't crash.
        return str(amount)
    whole, paise = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join([head, *pairs, tail])
    sign = "-" if amount < 0 else ""
    return f"{sign}{whole}.{paise}"


def bank_date(text: str, part: str = "both") -> str:
    """Dates the way Indian banks print them: the day before the month, never 12/08/2026.

    '2026-12-08 18:15' -> '08 Dec 2026, 18:15' (part="day" gives '08 Dec 2026', part="time"
    gives '18:15'); a plain date '2026-12-20' -> '20 Dec 2026'. Anything else, like a chat's
    '18:15', is shown as it is.
    """
    for pattern, has_time in (("%Y-%m-%d %H:%M", True), ("%Y-%m-%d", False)):
        try:
            moment = datetime.strptime(text, pattern)
        except (TypeError, ValueError):
            continue
        day = moment.strftime("%d %b %Y")
        time = moment.strftime("%H:%M") if has_time else ""
        if part == "time":
            return time
        if part == "day" or not time:
            return day
        return f"{day}, {time}"
    return text


def grouped_digits(number: str) -> str:
    """'500010000101' -> '5000 1000 0101': account numbers in blocks of four, as on a cheque."""
    if not number.isdigit():
        return number
    return " ".join(number[i : i + 4] for i in range(0, len(number), 4))


def rail_label(rail: str) -> str:
    """The badge text for a rail: 'upi' -> 'UPI', 'generic' -> 'Account + IFSC'."""
    return RAIL_LABELS.get(rail, rail.upper())


def initials(name: str) -> str:
    """'Meera Sharma' -> 'MS'; 'Demo FreshMart Groceries' -> 'DG'. For the round name badges."""
    words = [w for w in name.split() if w[:1].isalnum()]
    if not words:
        return "?"
    first, last = words[0][0], words[-1][0] if len(words) > 1 else ""
    return (first + last).upper()


def humanise(word: str) -> str:
    """'home_appliances' -> 'Home appliances' (seed categories are written as ids)."""
    return word.replace("_", " ").capitalize()


def register(env: Environment) -> None:
    """Make the helpers available in every template as filters."""
    env.filters["inr"] = indian_amount
    env.filters["bank_date"] = bank_date
    env.filters["grouped"] = grouped_digits
    env.filters["rail_label"] = rail_label
    env.filters["initials"] = initials
    env.filters["humanise"] = humanise
