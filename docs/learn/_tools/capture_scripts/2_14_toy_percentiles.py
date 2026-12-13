# Toy example (not our code): p50, p95, p99 and the worst of 100 made-up decision times.
# It uses the same percentile rule as our harness: statistics.quantiles(n=100, method="inclusive").
import statistics

timings = [1.0 + (i % 10) / 10 for i in range(94)]  # 94 ordinary decisions, 1.0 to 1.9 ms
timings += [4.0, 4.2, 4.4, 4.6, 4.8]  # five slower ones, say long visits
timings += [97.0]  # one pause on a busy laptop

cuts = statistics.quantiles(timings, n=100, method="inclusive")
print(f"decisions {len(timings)}")
print(f"mean {statistics.mean(timings):6.2f} ms")
print(f"p50  {statistics.median(timings):6.2f} ms")
print(f"p95  {cuts[94]:6.2f} ms")
print(f"p99  {cuts[98]:6.2f} ms")
print(f"max  {max(timings):6.2f} ms")
