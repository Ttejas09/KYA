# Toy example (not our code): a clock that starts at a chosen moment and then ticks at real speed.
# The books' own script (Book 2, primer "Simulated clocks"). The "real" clock here is a list of
# made-up readings, so the output is the same on every run. Nothing is written.
from datetime import datetime, timedelta, timezone

INDIA = timezone(timedelta(hours=5, minutes=30))


class ToyClock:
    def __init__(self, real_now_ms, start_ms=None):
        self.real_now_ms = real_now_ms  # a function giving the real time in ms
        # Simulated minus real: fixed once, at start. None means "just use real time".
        self.offset_ms = 0 if start_ms is None else start_ms - real_now_ms()

    def now_ms(self):
        return self.real_now_ms() + self.offset_ms


readings = iter([1_765_000_000_000, 1_765_000_000_000, 1_765_000_000_850])  # 850 ms apart
clock = ToyClock(lambda: next(readings), start_ms=1_793_503_800_000)  # 1 Nov 2026, 09:00 IST

first, second = clock.now_ms(), clock.now_ms()
for label, ms in (("first click ", first), ("second click", second)):
    print(label, datetime.fromtimestamp(ms / 1000, INDIA).isoformat(timespec="milliseconds"))
print("gap between clicks:", second - first, "ms (the real gap, unchanged)")
