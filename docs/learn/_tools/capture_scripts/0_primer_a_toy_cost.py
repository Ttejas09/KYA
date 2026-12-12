# Toy example (not our code): insure a parcel or not, by expected cost.
# The books' own script. Our real costs are expected_costs() in common/decision_math.py.
import sys

sys.stdout.reconfigure(encoding="utf-8")
p_lost = 0.05  # one parcel in 20 goes missing
premium = 30  # insurance costs ₹30 and pays back the whole value

for value in [200, 600, 1000]:
    costs = {"risk it": p_lost * value, "insure": premium}  # chance x loss, or a sure fee
    cheapest = min(costs, key=lambda k: (costs[k], k != "insure"))  # a tie goes to insure
    print(f"parcel ₹{value}: risk it {costs['risk it']:.1f}, insure {premium:.1f} -> {cheapest}")
