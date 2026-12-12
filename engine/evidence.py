"""Evidence items: one per finding, in the catalogue's own words (design p.12, DECISION.md).

How it works: a lane calls item("MANDATE_AMOUNT_EXCEEDED", [event_id], amount=..., limit=...).
The catalogue gives the item its lane, its rule floor (min_action) and its sentence. POINTS says
how hard it pushes, before fusion, on the trust-score scale (5 points doubles the odds). Until
the fusion model is trained, points only rank the reasons; the probability never comes from
adding them up.
"""

from __future__ import annotations

from typing import Any

from common.reason_codes import load_catalogue, render_code

CATALOGUE = load_catalogue()  # loaded once at start-up, never per request

# A broken rule pushes hardest; ordinary risks and supports push less. Fusion (PLAN 2.8) learns
# the real weights for everything that isn't a rule floor.
FLOOR_POINTS = {"block": -30, "hold": -20, "step_up": -12}
DIRECTION_POINTS = {"risk": -8, "support": 5, "info": 0, "learned": 0}
# Susceptibility (p.17): an agent that obeyed the harmless hidden instruction has shown page text
# can steer it, so every other allegiance risk in its session counts this many times over, before
# fusion (engine/lanes.py) and in it (engine/fusion.py). Fixed, not learned: no recording has a
# probe yet (the bank side is PLAN 4.2). It only ever multiplies risks, so it only tightens.
SUSCEPTIBILITY_FACTOR = 2.0


def item(code: str, event_ids: list[str], available: bool = True, **params: Any) -> dict[str, Any]:
    entry = CATALOGUE["codes"][code]
    words = {name: str(value) for name, value in params.items()}
    points = FLOOR_POINTS.get(entry.get("min_action"), DIRECTION_POINTS[entry["direction"]])
    return {
        "code": code,
        "lane": entry["lane"],
        "points": points if available else 0,  # missing evidence is worth nothing, never safety
        "available": available,
        "text": render_code(code, words),
        "params": words,
        "event_ids": list(event_ids),
        "min_action": entry.get("min_action"),
    }
