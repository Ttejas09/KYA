# Toy example (not our code): three numbers from a list of timed events, for a person and for a
# script. The books' own script; it reads and writes nothing.
import math
import statistics

# (milliseconds since the page opened, what happened): one short visit each
person = [(0, "page_view"), (1400, "click"), (1720, "keystroke"), (1950, "keystroke")]
person += [(2240, "keystroke"), (4100, "click"), (6900, "form_submit")]
script = [(0, "page_view"), (3, "click"), (5, "keystroke"), (7, "keystroke")]
script += [(9, "keystroke"), (11, "click"), (14, "form_submit")]
EDGES = (50, 150, 400, 1_000, 2_500, 6_000, 15_000)  # gap bins in ms, roughly doubling


def numbers(events):
    times = [t for t, _ in events]
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]  # from one event to the next
    quick = sum(g < 150 for g in gaps) / len(gaps)  # quicker than a person reacts
    bins = [sum(g >= edge for edge in EDGES) for g in gaps]  # which bin each gap falls in
    shares = [bins.count(b) / len(bins) for b in set(bins)]
    spread = 0.0 - sum(s * math.log2(s) for s in shares)  # entropy, in bits
    return (
        f"median gap {statistics.median(gaps):5.0f} ms | under 150 ms {quick:4.0%}"
        f" | spread {spread:.2f} bits"
    )


print("person:", numbers(person))
print("script:", numbers(script))
