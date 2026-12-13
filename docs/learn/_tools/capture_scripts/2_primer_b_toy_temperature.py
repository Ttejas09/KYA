# Toy example (not our code): temperature scaling. Turn three class probabilities back into log
# scores, divide by T, and turn them into probabilities again. The books' own script.
import math

probs = [0.90, 0.07, 0.03]  # a model's answer for one session: person, bot, agent
for t in (0.5, 1.0, 2.0, 8.0):
    logits = [math.log(p) / t for p in probs]
    top = max(logits)
    weights = [math.exp(v - top) for v in logits]
    scaled = [w / sum(weights) for w in weights]
    best = ["person", "bot", "agent"][scaled.index(max(scaled))]
    print(f"T = {t:<3}  " + "  ".join(f"{p:.3f}" for p in scaled) + f"  most likely: {best}")
