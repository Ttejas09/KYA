"""The five rupee anchors and the scale behind each, from rupees.py at the pinned commit.

The books' own script (read-only). For each kind of payment it prints the official count and
value that simulation/principals/rupees.py quotes, the average they give (value / count), the
PaySim shape the kind borrows and the scale that turns a PaySim draw into rupees. Then, for
the two PaySim shapes, the data's own mean beside the exact mean of draws made by reading the
percentile table with straight lines: the gap that decided what scale() divides by.
"""

import json
import sys

from simulation.principals.paysim_profile import PROFILE_FILE
from simulation.principals.rupees import (
    KINDS,
    drawn_mean,
    national_mix,
    paysim_percentiles,
    rupee_average,
    scale,
)

sys.stdout.reconfigure(encoding="utf-8")

print("kind      count (lakh)   value (Rs crore)   average (Rs)  shape     scale")
for name, kind in KINDS.items():
    print(
        f"{name:<9} {kind.volume_lakh:>12,.2f} {kind.value_crore:>18,.0f}"
        f" {rupee_average(name):>14,.2f}  {kind.paysim_type:<9} {scale(name):.6f}"
    )

print()
profile = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
for shape in ("TRANSFER", "PAYMENT"):
    data = profile["amounts"][shape]["mean"]
    drawn = drawn_mean(paysim_percentiles(shape))
    print(
        f"{shape:<9} data mean {data:>14,.2f}   mean of the draws {drawn:>14,.2f}"
        f"   ratio {drawn / data:.4f}"
    )

print()
mix = national_mix()
print("share of payments chosen freely:", ", ".join(f"{k} {v:.4f}" for k, v in mix.items()))
print(f"UPI's share of that count: {mix['upi_p2p'] + mix['upi_p2m']:.4f}")
