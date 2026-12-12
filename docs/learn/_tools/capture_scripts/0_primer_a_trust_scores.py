"""Our own trust_score() (common/decision_math.py) at five fraud probabilities.

The books' own script, read-only: it imports the function from the pinned commit and prints
what it returns. Nothing is written anywhere.
"""

from common.decision_math import trust_score

print("p_fraud  trust_score(p_fraud)")
for p in [0.5, 0.93, 0.07, 0.2, 0.01]:
    print(f"{p:<7}  {trust_score(p)}")
