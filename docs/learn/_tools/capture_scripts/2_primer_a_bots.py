"""What a naive and a stealth bot present, and what each kind of bot leaves in a log.

The books' own script, read-only (Book 2, primer "How bots drive a browser"). Part 1 calls our
real bot settings (actors/bots/tasks.py) for a naive and a stealth bot. Part 2 counts the event
types in the four bot goldens, G08 to G11, with the framework from each golden's label. The
goldens are scripted by simulation/golden/scenarios.py to look like these bots, not recorded
bot runs. No bot and no browser runs here, and nothing is written.
"""

import json
import random
import sys
from collections import Counter
from pathlib import Path

from actors.bots.tasks import BotSettings

sys.stdout.reconfigure(encoding="utf-8")

print("Part 1: what the bot presents (actors/bots/tasks.py)")
for settings in (BotSettings(stealth=False), BotSettings(stealth=True, seed=7)):
    kind = "stealth" if settings.stealth else "naive"
    viewport = settings.resolved_viewport(random.Random(settings.seed))
    agent = settings.resolved_user_agent("(the framework's own headless default)", "159.0.8154.6")
    print(f"  {kind:7} window {viewport[0]}x{viewport[1]}  headless {settings.headless}")
    print(f"          user agent {agent}")

print()
print("Part 2: what the bank logs (bot goldens G08 to G11)")
for folder in sorted(Path("contracts/golden").glob("G[01][0-9]_*")):
    if folder.name[:3] not in ("G08", "G09", "G10", "G11"):
        continue
    events = json.loads((folder / "log.json").read_text("utf-8"))
    label = json.loads((folder / "label.json").read_text("utf-8"))
    kinds = Counter(e["event_type"] for e in events)
    flags = {e["client"].get("automation_flag") for e in events if e.get("client")}
    print(
        f"  {folder.name[:3]} {label['framework']:10} {len(events):3} events  keystrokes "
        f"{kinds['keystroke']:2}  clicks {kinds['click']:2}  automation_flag {sorted(flags)}"
    )
