"""Rupee amounts for each kind of payment: PaySim's shape, India's official average (PLAN 1.12).

The lead asked (2026-12-11) that histories cover every kind of payment, not just UPI, each
anchored on its own official Indian average. How an amount is drawn:
1. Each kind borrows a PaySim shape: transfers to people use PaySim's TRANSFER percentiles,
   payments to merchants and billers use its PAYMENT percentiles (paysim_profile.json).
2. A draw picks a random point between the 0th and 100th percentile and reads the amount off the
   table by straight-line interpolation (the same rule the provenance report describes).
3. The draw is multiplied by one scale per kind, chosen so that the mean of everything this rule
   can draw equals the kind's official FY2024-25 average exactly. We match the mean, because the
   official figure is value / count, which is a mean.
   PaySim's own mean would not do: interpolating its top 1% (10,000,000 up to 92,445,516.64)
   makes the drawn TRANSFER mean 1,280,666 against the data's 906,229, so scaling by the data's
   mean would overshoot every rupee average by 41%.
4. A customer's spending level multiplies the draw; levels average 1 across customers, so the
   population still matches the official average (world.py).

Sources (all read by a research agent on 2026-12-11; each average recomputed from the raw
figures in rupee_average(), and pinned by simulation/tests/test_world.py):
- RBI Payment System Indicators, April 2025, FY 2024-25 column (rbi.org.in PSIUserView Id=47):
  UPI 18,58,660.25 lakh / Rs 2,60,56,955 crore; IMPS 56,249.68 lakh / Rs 71,39,110 crore;
  NEFT 96,198.05 lakh / Rs 4,43,61,464 crore. February and March 2025 (Id=46) give the
  April-January UPI totals: 15,14,583.24 lakh / Rs 2,13,83,251 crore.
- PIB 2106794 (27 Feb 2025): "In FY 24-25 (till Jan, 2025), the P2M transactions contribute
  62.35% and P2P transactions contribute 37.65% of the overall UPI volume."
- PIB 2114335 (24 Mar 2025): UPI P2M value "reaching Rs 59.3 lakh crore" by January 2025.
- NPCI Retail Payments Statistics, F.Y-2024-25: BBPS 2,540.68 Mn / Rs 10,136.50 Bn.
The person-to-person and merchant split exists only for April 2024 to January 2025; using it for
the whole year is assumption B19 (docs/decisions/assumptions.md).
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from functools import cache

from simulation.principals.paysim_profile import PROFILE_FILE

# Volumes in lakh transactions, values in Rs crore: average in rupees = value / volume * 100.
UPI_APR_JAN_LAKH = 1_858_660.25 - 161_061.93 - 183_015.08  # FY total minus Feb and Mar 2025
UPI_APR_JAN_CRORE = 26_056_955 - 2_196_482 - 2_477_222
P2M_SHARE_OF_UPI = 0.6235  # PIB 2106794; P2P is the rest, 0.3765
P2M_CRORE = 5_930_000  # Rs 59.3 lakh crore (PIB 2114335)


@dataclass(frozen=True)
class PaymentKind:
    """One kind of payment a customer of our bank can make."""

    kind: str
    paysim_type: str  # which PaySim shape it borrows
    volume_lakh: float  # official count (lakh transactions) behind its average
    value_crore: float  # official value (Rs crore) behind its average
    action: str  # the transaction event's action (contracts/EVENTS.md)
    rail: str  # the transaction event's rail: upi, bbps or generic
    payee_type: str
    whole_rupees: bool  # people type round sums; shops and bills charge paise
    source: str


KINDS: dict[str, PaymentKind] = {
    k.kind: k
    for k in (
        PaymentKind(
            "upi_p2p",
            "TRANSFER",
            (1 - P2M_SHARE_OF_UPI) * UPI_APR_JAN_LAKH,
            UPI_APR_JAN_CRORE - P2M_CRORE,
            "transfer",
            "upi",
            "person",
            True,
            "RBI PSI Apr-Jan FY2024-25 x PIB 2106794 share; value less PIB 2114335 P2M",
        ),
        PaymentKind(
            "upi_p2m",
            "PAYMENT",
            P2M_SHARE_OF_UPI * UPI_APR_JAN_LAKH,
            P2M_CRORE,
            "merchant_payment",
            "upi",
            "merchant",
            False,
            "RBI PSI Apr-Jan FY2024-25 x PIB 2106794 share; PIB 2114335 value",
        ),
        PaymentKind(
            "imps",
            "TRANSFER",
            56_249.68,
            7_139_110,
            "transfer",
            "generic",
            "person",
            True,
            "RBI PSI FY2024-25 (rbi.org.in PSIUserView Id=47), row 2.3 IMPS",
        ),
        PaymentKind(
            "neft",
            "TRANSFER",
            96_198.05,
            44_361_464,
            "transfer",
            "generic",
            "person",
            True,
            "RBI PSI FY2024-25 (rbi.org.in PSIUserView Id=47), row 2.5 NEFT",
        ),
        PaymentKind(
            "bbps",
            "PAYMENT",
            25_406.8,  # 2,540.68 Mn
            1_013_650,  # Rs 10,136.50 Bn
            "bill_payment",
            "bbps",
            "biller",
            False,
            "NPCI Retail Payments Statistics F.Y-2024-25, row 8 BBPS",
        ),
    )
}

# How often each kind is used, by full-year FY2024-25 count (lakh), for the payments a customer
# chooses freely. Bills are not here: they follow each customer's own billers, month by month.
# UPI is split with the April-January shares (B19). UPI is 92% of these kinds' count.
FULL_YEAR_UPI_LAKH = 1_858_660.25
COUNT_LAKH = {
    "upi_p2p": (1 - P2M_SHARE_OF_UPI) * FULL_YEAR_UPI_LAKH,
    "upi_p2m": P2M_SHARE_OF_UPI * FULL_YEAR_UPI_LAKH,
    "imps": 56_249.68,
    "neft": 96_198.05,
}


def rupee_average(kind: str) -> float:
    """The kind's official average in rupees: value / count."""
    k = KINDS[kind]
    return k.value_crore / k.volume_lakh * 100


def national_mix() -> dict[str, float]:
    """Each freely chosen kind's share of the count (sums to 1)."""
    total = sum(COUNT_LAKH.values())
    return {kind: count / total for kind, count in COUNT_LAKH.items()}


@cache
def paysim_percentiles(paysim_type: str) -> tuple[float, ...]:
    profile = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
    return tuple(profile["amounts"][paysim_type]["percentiles"])


def drawn_mean(percentiles: tuple[float, ...]) -> float:
    """The exact mean of draws made by interpolating between neighbouring percentiles."""
    return (
        sum((low + high) / 2 for low, high in zip(percentiles[:-1], percentiles[1:], strict=True))
        / 100
    )


@cache
def scale(kind: str) -> float:
    """Rupees per PaySim unit for this kind, so that the mean draw is the official average."""
    return rupee_average(kind) / drawn_mean(paysim_percentiles(KINDS[kind].paysim_type))


def draw_amount(kind: str, rng: random.Random, level: float = 1.0) -> float:
    """One payment of this kind in rupees, for a customer with this spending level."""
    percentiles = paysim_percentiles(KINDS[kind].paysim_type)
    point = rng.random() * 100  # where in the table, from the 0th to the 100th percentile
    i = min(int(point), 99)
    paysim_amount = percentiles[i] + (point - i) * (percentiles[i + 1] - percentiles[i])
    rupees = paysim_amount * scale(kind) * level
    if KINDS[kind].whole_rupees:
        return float(max(1, round(rupees)))
    return max(1.0, round(rupees, 2))
