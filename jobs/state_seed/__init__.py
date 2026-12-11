"""The store's seed: the synthetic world and the agent registry, as writes at their own times.

How it works: the world files (data/state/world/, `python kya.py world write`) describe what was
true over the whole timeline, 1 May to 31 Dec 2026. Loading them as one snapshot would show an
early decision facts from later on. So every record becomes a write stamped with the moment it
became true (contracts/STATE_STORE.md), and the store lets each one in only when time gets there:
- item 1, device keys: added at `added_at`, removed at `revoked_at`;
- item 2, profile: when the record starts (`first_day`), then every history session through the
  profile updater, at the moment it ended;
- item 3, saved payees and registered billers, each at its `added_at`;
- item 4, the directory of shops and billers (they have no date: known from the start);
- item 5, each agent card registered at `registered_at`, and a revoked card again at
  `revoked_at`, so nothing before the revocation can see it coming;
- item 7, when each account opened (customers, the people they pay).

Training, evaluation and the live service all seed the store from here, so all three see the same
past. (`run_world.json` and the volunteers' sessions add their own edits on top: PLAN 2.6.)
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from common import state_items as si
from common.agent_registry import card_as_of, read_registry
from common.state_store import Write
from jobs.profile_update import profile_writes

FOREVER = 0  # facts with no date of their own are known from the start of time


def first_day_ms(world: Path) -> int:
    """Midnight India time on the history's first day (simulation's HISTORY_START)."""
    manifest = json.loads((world / "manifest.json").read_text("utf-8"))
    day = datetime.fromisoformat(manifest["first_day"]).replace(tzinfo=si.IST)
    return int(day.timestamp() * 1000)


def customer_writes(customer: dict[str, Any], since_ms: int) -> list[Write]:
    pid, src = customer["principal_id"], "world/customers.json"
    out = [Write(since_ms, "profile", pid, si.SINCE, "set", since_ms, src)]
    for device in customer["devices"]:
        x = device["key"]["x"]
        out.append(Write(device["added_at"], "principal_keys", pid, si.KEYS, "include", x, src))
        if device["revoked_at"] is not None:
            out.append(
                Write(device["revoked_at"], "principal_keys", pid, si.KEYS, "exclude", x, src)
            )
    for payee in customer["payees"]:
        out.append(
            Write(
                payee["added_at"], "beneficiaries", pid, si.SAVED, "include", payee["payee_id"], src
            )
        )
    for biller in customer["billers"]:
        out.append(
            Write(
                biller["added_at"],
                "beneficiaries",
                pid,
                si.BILLERS,
                "include",
                biller["payee_id"],
                src,
            )
        )
    opened = customer["account_opened_at"]
    for own in (customer["upi_id"], customer["account"]):
        out.append(Write(opened, "payee_history", own, si.ACCOUNT_OPENED, "set", opened, src))
    return out


def directory_writes(payees: dict[str, Any]) -> list[Write]:
    src, out = "world/payees.json", []
    for person in payees["people"]:
        opened = person["account_opened_at"]
        out.append(
            Write(
                opened, "payee_history", person["payee_id"], si.ACCOUNT_OPENED, "set", opened, src
            )
        )
    for shop in payees["shops"]:
        for field, value in ((si.PAYEE_TYPE, "merchant"), (si.CATEGORY, shop["merchant_category"])):
            out.append(
                Write(FOREVER, "payee_directory", shop["payee_id"], field, "set", value, src)
            )
    for biller in payees["billers"]:
        key = f"bbps:{biller['biller_id']}"
        for field, value in ((si.PAYEE_TYPE, "biller"), (si.CATEGORY, biller["category"])):
            out.append(Write(FOREVER, "payee_directory", key, field, "set", value, src))
    return out


def registry_writes(path: Path) -> list[Write]:
    """Item 5: each card as known after registration, and again after any revocation."""
    read_registry(path)  # refuses a broken file (weak keys, one key on two agents ...)
    src, out = "agent_registry.json", []
    for card in json.loads(Path(path).read_text("utf-8")):
        aid, registered = card["agent_id"], card["registered_at"]
        active = card_as_of(card, registered + 1)  # the card as it read then: no revocation yet
        out.append(Write(registered, "agent_registry", aid, "card", "set", active, src))
        if card["revoked_at"] is not None:
            out.append(Write(card["revoked_at"], "agent_registry", aid, "card", "set", card, src))
    return out


def history_writes(world: Path) -> list[Write]:
    """Item 2: every history session through the profile updater (the same one live uses)."""
    out = []
    with open(world / "history.jsonl", encoding="utf-8", newline="") as history:
        for line in history.read().split("\n"):
            if line:
                out += profile_writes(json.loads(line))
    return out


def world_writes(state_dir: Path) -> list[Write]:
    """Every seed write for the store, from data/state/ (the world and the registry)."""
    world = state_dir / "world"
    since = first_day_ms(world)
    out = []
    for customer in json.loads((world / "customers.json").read_text("utf-8")):
        out += customer_writes(customer, since)
    out += directory_writes(json.loads((world / "payees.json").read_text("utf-8")))
    out += registry_writes(state_dir / "agent_registry.json")
    out += history_writes(world)
    return out
