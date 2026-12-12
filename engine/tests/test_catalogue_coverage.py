"""PLAN 2.13: every reason code in the catalogue can come out of the engine, except the few
named below, each waiting on a known step. A code added to the catalogue but never wired
fails here, and so does an exception that has since been wired (keep the list honest)."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

NOT_EMITTED_YET = {
    # The live probes: the bank's side is PLAN 4.2.
    "HONEYPOT_FILLED": "4.2 probes",
    "STALE_SELECTOR_USED": "4.2 probes",
    "STAKE_BLIND_TIMING": "4.2 probes",
    # The hot list (store item 12) exists only in the campaign-immunity study.
    "PAYEE_ON_HOT_LIST": "campaign-immunity study (4.x)",
    # A log the engine can't read is refused (the service's 400), never scored.
    "LOG_INVALID": "runtime refusal, not a decision",
}


def catalogue_codes() -> set[str]:
    text = (ROOT / "contracts" / "reason_codes.toml").read_text("utf-8")
    return set(tomllib.loads(text)["codes"])


def engine_source() -> str:
    return "".join(p.read_text("utf-8") for p in (ROOT / "engine").glob("*.py"))


def test_every_catalogue_code_is_emitted_by_the_engine_or_named_as_waiting():
    source = engine_source()
    missing = {c for c in catalogue_codes() if f'"{c}"' not in source}
    assert missing == set(NOT_EMITTED_YET), (
        f"unwired: {sorted(missing - set(NOT_EMITTED_YET))}; "
        f"wired now, drop from the list: {sorted(set(NOT_EMITTED_YET) - missing)}"
    )


def test_the_waiting_codes_are_real_catalogue_codes():
    assert set(NOT_EMITTED_YET) <= catalogue_codes()
