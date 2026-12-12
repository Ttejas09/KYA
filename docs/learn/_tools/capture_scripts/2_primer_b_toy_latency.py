# Toy example (not our code): made-up timings for 100 decisions, summed up four ways, with the
# same percentile method as our latency harness. The books' own script; it writes nothing.
import random
import statistics

rng = random.Random(5)
timings = [rng.lognormvariate(0.5, 0.3) for _ in range(95)]  # most decisions: about 1.7 ms
timings += [rng.uniform(6, 9) for _ in range(4)] + [97.0]  # a slow few, and one bad moment


def summary(values):
    cuts = statistics.quantiles(values, n=100, method="inclusive")
    return (
        f"mean {statistics.fmean(values):5.2f}  p50 {statistics.median(values):4.2f}"
        f"  p95 {cuts[94]:4.2f}  p99 {cuts[98]:5.2f}  max {max(values):5.1f}  (ms)"
    )


print("100 decisions:          ", summary(timings))
print("one more 97 ms outlier: ", summary(timings[:-2] + [97.0, 97.0]))
