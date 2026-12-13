"""Real features: our own base_features() on two goldens, a person paying a bill (G01) and a
balance-scraping bot (G11), each cut at its decision point the way the scorer cuts it.

The books' own script: it reads two golden logs from contracts/golden/ and writes nothing.
"""

import json
import sys
from pathlib import Path

from engine.actor_features import BASE_FEATURES, base_features
from engine.score import decision_point

sys.stdout.reconfigure(encoding="utf-8")
SHOW = (
    "events",
    "gap_median_ms",
    "short_gap_share",
    "gap_entropy_bits",
    "think_before_click_share",
    "ms_per_keystroke",
    "automation_flag",
)
GOLDEN = Path("contracts/golden")
values = {}
for name in ("G01_human_bill_payment", "G11_balance_scraping"):
    log = json.loads((GOLDEN / name / "log.json").read_text(encoding="utf-8"))
    values[name[:3]] = base_features(decision_point(log))


def shown(value):
    return "None" if value is None else f"{value:.3g}"


print(f"{len(BASE_FEATURES)} features per visit; seven of them:")
print(f"{'feature':26}{'G01 person':>12}{'G11 bot':>10}")
for feature in SHOW:
    print(f"{feature:26}{shown(values['G01'][feature]):>12}{shown(values['G11'][feature]):>10}")
