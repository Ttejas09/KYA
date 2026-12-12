"""The payee history updater: one finished visit -> store item 7 writes (design p.18-19, PLAN 3.13).

How it works: it takes the same "visit" shape as the profile updater (jobs/profile_update: who
paid, when the visit ended, the payments that moved money) and, for each payment, records what
the bank saw happen to the payee:
- when it was first and last paid (first seen; dormant-then-active is read against the last);
- who paid it, each payer once with their first payment (distinct payers, and how fast that
  number grows);
- for a person's account (upi:, acct:), each moment money arrived;
- for the payer, each moment money left their own account ("principal:<id>"), so a payee held at
  our bank shows how soon what it received went out again (pass-through speed).

Every write is stamped with the moment the visit ended, so a visit never sees itself and a
decision sees only visits that had ended before it (contracts/STATE_STORE.md). All operations are
min / max / append, so the same visits in any order give the same store. Only executed payments
count: the visit shape already leaves out held, declined and blocked ones.
"""

from __future__ import annotations

import hashlib
from typing import Any

from common import state_items as si
from common.identifiers import normalise_payee_id
from common.state_store import Write

PERSON_SCHEMES = ("upi:", "acct:")  # accounts that can pass money on; shops and bills can't


def payee_history_writes(visit: dict[str, Any]) -> list[Write]:
    pid, end, src = visit["principal_id"], visit["end_ms"], visit["session_id"]
    out = []
    for p in visit["payments"]:
        payee, ms = p["payee_id"], p.get("ms", end)

        def write(key: str, field: str, op: str, value: Any) -> Write:
            return Write(end, "payee_history", key, field, op, value, src)

        out += [
            write(payee, si.FIRST_PAID, "min", ms),
            write(payee, si.LAST_PAID, "max", ms),
            write(payee, f"{si.PAYER_FIRST}/{pid}", "min", ms),
            write(f"principal:{pid}", si.PAID_OUT, "append", ms),
        ]
        if payee.startswith(PERSON_SCHEMES):
            out.append(write(payee, si.PAID_IN, "append", ms))
    return out


# --- the seed: holders, money mules received, the simulated watchlist (items 7 and 11) ---------
WATCHLIST_SHARE = 1 / 3  # a registry learns of only some mule accounts ...
LISTING_DELAY_DAYS = (7, 30)  # ... and only days after they started (complaints take time)
DAY_MS = 86_400_000


def _fraction(text: str) -> float:
    """A number in [0, 1) fixed by the text: the same on every laptop and every replay."""
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], "big") / 2**32


def seed_writes(customers: list[dict[str, Any]], run_world: dict[str, Any]) -> list[Write]:
    """What the bank itself knew about accounts held with it, as writes at their own times:
    - each customer's own UPI id and account belong to them (`holder`), from the opening;
    - the money recruited mules received before their runs (`mule_received`: credits the bank
      saw arrive), as payments into their accounts;
    - the simulated mule watchlist (item 11; design p.18): a seeded third of the mule accounts,
      each listed days after its first sign of mule activity. Not every mule is listed, and none
      before it was active, so the list is a lagging external feed, never a copy of the answer.
    """
    src, out = "world/customers.json", []
    plan = run_world.get("plan", {})
    # (a mule account without its holder named can't be tied to anyone: left out)
    mules = [c for c in plan.get("mule_accounts", []) if "principal_id" in c]
    accounts = [*customers, *mules]
    own = {
        c["principal_id"]: (normalise_payee_id(c["upi_id"]), normalise_payee_id(c["account"]))
        for c in accounts
    }
    for c in accounts:
        for payee in own[c["principal_id"]]:
            opened = c["account_opened_at"]
            out.append(
                Write(opened, "payee_history", payee, si.HOLDER, "set", c["principal_id"], src)
            )
    first_active: dict[str, int] = {}
    for c in mules:  # a new mule account is in use from its opening
        first_active[c["principal_id"]] = c["account_opened_at"]
    src = "run_world.json"
    for got in plan.get("mule_received", []):
        pid, ms = got["principal_id"], got["ms"]
        first_active[pid] = min(first_active.get(pid, ms), ms)
        for payee in own.get(pid, ()):
            out += [
                Write(ms, "payee_history", payee, si.FIRST_PAID, "min", ms, src),
                Write(ms, "payee_history", payee, si.LAST_PAID, "max", ms, src),
                Write(ms, "payee_history", payee, si.PAID_IN, "append", ms, src),
            ]
    for pid, start in sorted(first_active.items()):
        if _fraction(f"watchlist:{pid}") >= WATCHLIST_SHARE:
            continue
        low, high = LISTING_DELAY_DAYS
        listed = start + round((low + _fraction(f"listed:{pid}") * (high - low)) * DAY_MS)
        for payee in own.get(pid, ()):
            out.append(Write(listed, "mule_watchlist", payee, si.LISTED, "set", listed, src))
    return out
