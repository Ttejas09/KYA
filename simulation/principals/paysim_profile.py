"""PaySim shapes: the only numbers KYA takes from PaySim (PLAN 1.12, design p.18, p.25).

PaySim's money is an unnamed "local currency" from an African mobile-money service, so we
keep shapes, never levels: piece (c) of step 1.12 rescales them to Indian rupees. The four
shapes PLAN 1.12 asks for:

1. Amounts: how spread out PAYMENT and TRANSFER amounts are, as the 0th..100th percentiles of
   legitimate rows. A percentile table can be sampled directly (pick a random percentile,
   read off the amount), so no curve is assumed.
2. Hours: how many legitimate PAYMENT and TRANSFER rows fall in each hour of the day, and the
   same for fraud. A step is one hour; we take hour = (step - 1) mod 24, so step 1 is
   00:00-01:00 (PaySim doesn't say; the resulting night-time trough is shown in the report).
3. Senders per receiver: for each account that receives a legitimate TRANSFER, how many
   different accounts sent it one: the normal picture that mule accounts stand out from.
   Merchants are left out: in PaySim almost every merchant id appears in a single payment,
   so their count is always 1 and says nothing.
4. Fraud: how large fraud transfers are, and how soon the matching cash-out follows.

What we never read: the four balance columns (the dataset's author says they "must not be
used": fraud is cancelled, so balances don't add up) and isFlaggedFraud. isFraud is read only
to keep fraud rows out of the legitimate shapes and to describe fraud's own shape; nothing is
ever trained on it (assumption B12).

Counts are stored as whole numbers, so the profile is exact; amounts are rounded to paise.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

PROFILE_FILE = Path(__file__).with_name("paysim_profile.json")
PROFILE_VERSION = 1
# Only these columns are ever loaded: no balances, no isFlaggedFraud.
COLUMNS = ["step", "type", "amount", "nameOrig", "nameDest", "isFraud"]
SHAPED_TYPES = ("PAYMENT", "TRANSFER")  # the two kinds of payment KYA's customers make
PERCENTILES = [p / 100 for p in range(101)]


def read_paysim(csv_path: Path) -> pd.DataFrame:
    """The PaySim CSV, with only the columns we use, in the file's own row order."""
    return pd.read_csv(csv_path, usecols=COLUMNS)


def amount_shape(amounts: pd.Series) -> dict[str, Any]:
    """Count, mean, median and the 0th..100th percentiles (linear interpolation)."""
    return {
        "count": int(amounts.size),
        "mean": round(float(amounts.mean()), 2),
        "median": round(float(amounts.median()), 2),
        "percentiles": [round(float(v), 2) for v in amounts.quantile(PERCENTILES)],
    }


def hour_counts(steps: pd.Series) -> list[int]:
    """Rows in each hour of the day, 00:00 first, with hour = (step - 1) mod 24."""
    hours = (steps - 1) % 24
    counts = hours.value_counts()
    return [int(counts.get(hour, 0)) for hour in range(24)]


def senders_per_receiver(transfers: pd.DataFrame) -> dict[str, Any]:
    """How many distinct senders each transfer receiver has, as a histogram {k: receivers}."""
    distinct = transfers.groupby("nameDest")["nameOrig"].nunique()
    histogram = distinct.value_counts().sort_index()
    return {
        "receivers": int(distinct.size),
        "histogram": {str(int(k)): int(n) for k, n in histogram.items()},
    }


def fraud_cash_out(df: pd.DataFrame) -> dict[str, Any]:
    """Pair each fraud TRANSFER with the first later fraud CASH_OUT of the same amount.

    PaySim's fraudster empties an account with a transfer, then cashes the same amount out.
    The cash-out's sender is never the transfer's receiver in this dataset, so the pairing
    goes by amount and row order. The gap is measured in steps (hours).
    """
    fraud = df[df["isFraud"] == 1]
    # Every fraud cash-out's row position, grouped by amount, in file order.
    cash_outs: dict[float, list[tuple[int, int]]] = {}
    for position, row in zip(fraud.index, fraud.itertuples(index=False), strict=True):
        if row.type == "CASH_OUT":
            cash_outs.setdefault(row.amount, []).append((position, row.step))

    gaps: dict[int, int] = {}
    next_row = unmatched = 0
    for position, row in zip(fraud.index, fraud.itertuples(index=False), strict=True):
        if row.type != "TRANSFER":
            continue
        later = [c for c in cash_outs.get(row.amount, []) if c[0] > position]
        if not later:
            unmatched += 1
            continue
        cash_out_position, cash_out_step = later[0]
        gap = int(cash_out_step - row.step)
        gaps[gap] = gaps.get(gap, 0) + 1
        if cash_out_position == position + 1:  # the very next row of the file
            next_row += 1
    return {
        "transfers": int((fraud["type"] == "TRANSFER").sum()),
        "paired": sum(gaps.values()),
        "unmatched": unmatched,
        "cash_out_in_the_next_row": int(next_row),
        "gap_in_steps": {str(gap): n for gap, n in sorted(gaps.items())},
    }


def extract_profile(df: pd.DataFrame, source: dict[str, Any]) -> dict[str, Any]:
    """Every shape KYA uses, from the whole dataset in one pass per shape."""
    legitimate = df[df["isFraud"] == 0]
    fraud = df[df["isFraud"] == 1]
    return {
        "about": {
            "profile_version": PROFILE_VERSION,
            "what": "Shapes derived from PaySim for KYA (PLAN 1.12). Amounts are in PaySim's "
            "unnamed local currency; KYA rescales them to rupees.",
            "licence": "CC BY-SA 4.0, as the source dataset (share-alike); attribution below",
            "source_dataset": source["dataset"],
            "source_csv_sha256": source["csv"]["sha256"],
            "citation": source["citation"],
            "hour_definition": "hour = (step - 1) mod 24; step 1 is 00:00-01:00",
            "never_read": "oldbalanceOrg, newbalanceOrig, oldbalanceDest, newbalanceDest, "
            "isFlaggedFraud",
        },
        "rows": {
            "total": int(len(df)),
            "steps": [int(df["step"].min()), int(df["step"].max())],
            "by_type": {t: int(n) for t, n in df["type"].value_counts().sort_index().items()},
            "fraud_by_type": {
                t: int(n) for t, n in fraud["type"].value_counts().sort_index().items()
            },
        },
        "amounts": {
            kind: amount_shape(legitimate.loc[legitimate["type"] == kind, "amount"])
            for kind in SHAPED_TYPES
        },
        "hour_counts": {
            **{
                kind: hour_counts(legitimate.loc[legitimate["type"] == kind, "step"])
                for kind in SHAPED_TYPES
            },
            "fraud": hour_counts(fraud["step"]),
        },
        "senders_per_transfer_receiver": senders_per_receiver(
            legitimate[legitimate["type"] == "TRANSFER"]
        ),
        "fraud": {
            "transfer_amounts": amount_shape(fraud.loc[fraud["type"] == "TRANSFER", "amount"]),
            "cash_out": fraud_cash_out(df),
        },
    }


def profile_text(profile: dict[str, Any]) -> str:
    """The profile as committed: indented JSON, UTF-8, LF line endings on every laptop."""
    return json.dumps(profile, indent=1, ensure_ascii=False) + "\n"


def write_profile(profile: dict[str, Any], path: Path = PROFILE_FILE) -> None:
    path.write_text(profile_text(profile), encoding="utf-8", newline="\n")
