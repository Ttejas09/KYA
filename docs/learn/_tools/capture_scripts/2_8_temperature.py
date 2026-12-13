"""Book 2, chapter 2.8: what dividing by a temperature does, with the engine's own function.

engine/actor_model.py `calibrated` turns model A's three probabilities back into log scores,
divides them by T and renormalises. The input below is made up (0.90, 0.07, 0.03); the function
is ours. The books' own script; reads nothing, writes nothing.
"""

import sys

import numpy as np

from engine.actor_model import calibrated

sys.stdout.reconfigure(encoding="utf-8")
raw = np.array([0.90, 0.07, 0.03])  # human, scripted_bot, llm_agent
for t in (0.24, 1.0, 2.0, 8.0):
    out = calibrated(raw, t)
    shown = ", ".join(f"{v:.3f}" for v in out)
    print(f"T = {t:<4}: {shown}   most likely: class {int(out.argmax())}")
