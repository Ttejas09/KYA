# Toy example (not our code): turn key presses into timing, and keep no record of the keys.
# Someone types "cat" into an amount box, slips ("car"), deletes the r and types t.
presses = [  # (key, pressed at ms, released at ms): what a browser sees for a moment
    ("c", 0, 95),
    ("a", 180, 260),
    ("r", 330, 410),
    ("Backspace", 900, 980),
    ("t", 1150, 1240),
]


def timing_only(presses):
    rows, last_up = [], None
    for key, down, up in presses:
        rows.append(
            {
                "dwell_ms": up - down,  # how long the key was held
                "flight_ms": None if last_up is None else down - last_up,  # gap since the last
                "backspace": key == "Backspace",  # the one fact about a key that is kept
            }
        )
        last_up = up
    return rows  # no "key" anywhere: it can't be leaked because it was never stored


for row in timing_only(presses):
    print(row)
print("keys stored:", sum("key" in row for row in timing_only(presses)))
