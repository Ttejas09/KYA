# Toy example (not our code): AUC as "the chance a random copy looks more copy-like than a random
# real session". The score here is one made-up feature. The books' own script; it writes nothing.
import random

from sklearn.metrics import roc_auc_score

rng = random.Random(11)
real = [rng.gauss(600, 150) for _ in range(300)]  # say, each real session's median gap in ms
good = [rng.gauss(600, 150) for _ in range(300)]  # copies drawn the same way
bad = [rng.gauss(700, 150) for _ in range(300)]  # copies that came out a little slower


def pairs(copies):  # every (copy, real) pair: does the copy score higher?
    wins = sum((c > r) + 0.5 * (c == r) for c in copies for r in real)
    return wins / (len(copies) * len(real))


for name, copies in (("good copies", good), ("bad copies", bad)):
    sk = roc_auc_score([0] * len(real) + [1] * len(copies), real + copies)
    print(f"{name}: pairs won {pairs(copies):.3f}, scikit-learn's AUC {sk:.3f}")
