"""Book 1, chapter 1.1: the eight small-order points behind the five y values our code refuses.

The books' own script: read-only. For each y in SMALL_ORDER_Y (common/ed25519.py) it finds the
curve points with that y from the curve equation -x^2 + y^2 = 1 + d x^2 y^2 (RFC 8032 5.1), then
adds each point to itself until it reaches the neutral point (0, 1): that count is its order.
"""

import sys

from common.ed25519 import _ORDER_8_Y, FIELD_PRIME, SMALL_ORDER_Y

sys.stdout.reconfigure(encoding="utf-8")
p = FIELD_PRIME
d = -121665 * pow(121666, -1, p) % p


def points_with_y(y):
    x2 = (y * y - 1) * pow(d * y * y + 1, -1, p) % p
    x = pow(x2, (p + 3) // 8, p)
    if x * x % p != x2:
        x = x * pow(2, (p - 1) // 4, p) % p
    assert x * x % p == x2, "this y is on the curve"
    return sorted({(x, y), ((p - x) % p, y)})  # one point when x = 0


def add(a, b):
    (x1, y1), (x2, y2) = a, b
    t = d * x1 * x2 * y1 * y2 % p
    return (
        (x1 * y2 + y1 * x2) * pow(1 + t, -1, p) % p,
        (y1 * y2 + x1 * x2) * pow(1 - t, -1, p) % p,
    )


def order(point):
    total, n = point, 1
    while total != (0, 1):
        total, n = add(total, point), n + 1
    return n


NAMES = {1: "1", p - 1: "p - 1", 0: "0", _ORDER_8_Y: "Y8", p - _ORDER_8_Y: "p - Y8"}
count = 0
for y in sorted(SMALL_ORDER_Y, key=lambda y: order(points_with_y(y)[0])):
    points = points_with_y(y)
    count += len(points)
    orders = ", ".join(str(n) for n in sorted({order(point) for point in points}))
    start = f"0x{y:064x}"[:14] + "..."
    print(f"y = {NAMES[y]:7} (y = {start})  {len(points)} point(s) of order {orders}")
print(f"in all: {count} points, {len(SMALL_ORDER_Y)} different y values")
