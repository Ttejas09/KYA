# Toy example (not our code): Indian digit grouping, the shortest way to write it.
# The books' own script. Our real filter is indian_amount() in bank/app/display.py.


def indian(n: int) -> str:
    s = str(n)
    head, tail = s[:-3], s[-3:]  # the last three digits stay together
    pairs = []
    while head:
        pairs.insert(0, head[-2:])  # everything before them goes in pairs
        head = head[:-2]
    return ",".join([*pairs, tail]) if pairs else tail


for amount in (1840, 84500, 150000, 10000000):
    print(f"{amount:>9}  western {amount:>12,}   indian {indian(amount):>12}")
