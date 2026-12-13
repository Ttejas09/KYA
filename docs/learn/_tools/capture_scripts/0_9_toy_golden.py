# Toy example (not our code): a golden session written by a script, and a check for stale files.
# The books' own script. It writes nothing; run it with any Python 3.
import json
import random


def build(seed):
    rng = random.Random(seed)  # a fixed seed gives the same "random" pauses every time
    clock, events = 0, []
    for n, action in enumerate(["open /bills", "fill consumer number", "pay ₹1,840"], 1):
        clock += rng.randint(800, 3000)  # milliseconds between actions
        events.append({"event_id": f"e{n:03d}", "t_ms": clock, "action": action})
    return json.dumps(events, indent=2, ensure_ascii=False) + "\n"


saved = build(seed=101)  # the text the writer saves to disk
edited = saved.replace("1,840", "1,850")  # someone then edits the saved file by hand
print("rebuild, same seed, against the saved file:", build(seed=101) == saved)
print("rebuild, same seed, against the edited file:", build(seed=101) == edited)
print("rebuild, new seed, against the saved file:", build(seed=102) == saved)
