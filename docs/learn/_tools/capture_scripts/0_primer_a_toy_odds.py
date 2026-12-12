# Toy example (not our code): from a probability to odds, to doublings, to points.
# The books' own script. Our real function is trust_score() in common/decision_math.py.
import math

print("p fraud  odds legit:fraud  doublings  50 + 5 x doublings")
for p in [0.5, 1 / 3, 0.2, 1 / 9, 0.8]:
    odds = (1 - p) / p  # how many legitimate cases for each fraud
    doublings = math.log2(odds)  # how many times the odds doubled from 1:1
    print(f"{p:7.3f}  {odds:10.3f} : 1  {doublings:9.3f}  {50 + 5 * doublings:12.1f}")
