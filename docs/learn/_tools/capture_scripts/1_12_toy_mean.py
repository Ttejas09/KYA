# Toy example (not our code): why a sampler's mean is not the data's mean.
# 1,000 made-up amounts with a long tail, a percentile table read by straight lines, and a scale.
import random

amounts = sorted([10] * 990 + [100] * 9 + [10_000])  # one huge amount, like PaySim's top 1%


def percentile(p):  # the p-th percentile, read by straight lines between ranks
    rank = p / 100 * (len(amounts) - 1)
    low = int(rank)
    high = min(low + 1, len(amounts) - 1)
    return amounts[low] + (rank - low) * (amounts[high] - amounts[low])


table = [percentile(p) for p in range(101)]  # the 0th to the 100th, like paysim_profile.json


def draw(rng):  # pick a point from 0 to 100 and read the table by straight lines
    point = rng.random() * 100
    i = min(int(point), 99)
    return table[i] + (point - i) * (table[i + 1] - table[i])


data_mean = sum(amounts) / len(amounts)
# Every segment is drawn equally often, and its draws average its middle.
drawn_mean = sum((a + b) / 2 for a, b in zip(table, table[1:], strict=False)) / 100
rng = random.Random(7)
sampled = sum(draw(rng) for _ in range(200_000)) / 200_000
print(f"data mean {data_mean:.2f}")
print(f"drawn mean, exact {drawn_mean:.2f}; mean of 200,000 draws {sampled:.2f}")
last = (table[99] + table[100]) / 200  # the top 1% segment's share of the drawn mean
print(f"the last segment, {table[99]:.1f} to {table[100]:.1f}, adds {last:.2f} to it")
target = 50  # an "official average" we want the draws to have
wrong = drawn_mean * target / data_mean
print(f"scale by the data mean:  {target / data_mean:.4f} -> draws average {wrong:.2f}")
print(f"scale by the drawn mean: {target / drawn_mean:.4f} -> draws average {target:.2f}")
