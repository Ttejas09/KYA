"""What the pinned world holds: the six months of history it was made for (read-only).

The books' own script. It builds the world and its history in memory from the fixed seed
(simulation/principals/world.py, history.py) and counts what docs/decisions/synthetic-world.md
reports under "What came out", for sessions that start before 1 Nov 2026. That record's table
was read from an earlier world (digest 694b0beb...); these are the pinned world's own numbers.
"""

import collections
import json
import statistics
import sys

from simulation.principals.history import build_history
from simulation.principals.paysim_profile import PROFILE_FILE
from simulation.principals.rupees import KINDS, national_mix, rupee_average
from simulation.principals.world import HISTORY_END, build_world

sys.stdout.reconfigure(encoding="utf-8")

world = build_world()
history, one_offs = build_history(world)
window = [s for s in history if s["start_ms"] < HISTORY_END]
paid = [p for s in window for p in s["payments"]]
browsing = sum(not s["payments"] for s in window)
by_agent = sum(bool(s["agent_id"]) for s in window)
print(
    f"sessions {len(window):,}  payments {len(paid):,}  no payment {browsing:,}",
    f" by an agent {by_agent:,}",
)

print("kind      payments  share   mean (Rs)  official  median (Rs)")
by_kind = collections.defaultdict(list)
for p in paid:
    by_kind[p["kind"]].append(p["amount_inr"])
for kind in KINDS:
    amounts = by_kind[kind]
    share, mean, median = (
        len(amounts) / len(paid),
        statistics.mean(amounts),
        statistics.median(amounts),
    )
    print(
        f"{kind:<9} {len(amounts):>8,} {share:>6.1%} {mean:>11,.0f}"
        f" {rupee_average(kind):>9,.0f} {median:>12,.0f}"
    )

chosen = {k: len(by_kind[k]) for k in national_mix()}
total = sum(chosen.values())
print(
    "chosen freely:",
    ", ".join(f"{k} {n / total:.1%} (India {national_mix()[k]:.1%})" for k, n in chosen.items()),
)

usual = {p["payee_id"] for c in world.customers for p in c["payees"]}
payers = collections.defaultdict(set)
for s in window:
    for p in s["payments"]:
        if p["payee_id"] in usual:
            payers[p["payee_id"]].add(s["principal_id"])
ours = collections.Counter(len(v) for v in payers.values())
histogram = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))["senders_per_transfer_receiver"]
theirs = {int(k): v for k, v in histogram["histogram"].items()}
print(
    f"usual payees paid {len(payers)}: payers 1-4 ours",
    " / ".join(f"{ours[n] / len(payers):.1%}" for n in (1, 2, 3, 4)),
    "| PaySim",
    " / ".join(f"{theirs[n] / histogram['receivers']:.1%}" for n in (1, 2, 3, 4)),
)
print(f"people paid once (whole timeline): {len(one_offs):,}")

customers = world.customers
change = sum(any(d["revoked_at"] for d in c["devices"]) for c in customers)
two = sum(
    len(c["devices"]) == 2 and not any(d["revoked_at"] for d in c["devices"]) for c in customers
)
agents = collections.Counter(len(c["agents"]) for c in customers)
late = sum(a["adopted_at"] >= HISTORY_END for c in customers for a in c["agents"])
print(f"customers changing phone {change}, keeping two devices {two}")
print("customers using 1 / 2 / 3 agents:", " / ".join(str(agents[n]) for n in (1, 2, 3)))
print(f"agent take-ups after 1 Nov: {late}")
