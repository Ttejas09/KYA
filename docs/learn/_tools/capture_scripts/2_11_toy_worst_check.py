# Toy example (not our code): which signature check speaks for a payment, and the floor it sets.
"""The books' own toy for chapter 2.11. It keeps two ideas of the authenticity lane: the worst
check in a visit speaks for its payment (failed, then absent, then verified), and software paying
with no mandate gets a step-up. It leaves out the registry re-check and the key-against-mandate
check, which the real lane also makes.
"""

RANK = {"failed": 0, "absent": 1, "verified": 2}


def speaking_check(checks):
    if not checks:
        return None
    worst = min(RANK[verdict] for _, verdict in checks)
    return [c for c in checks if RANK[c[1]] == worst][-1]  # the latest of the worst


def floor(checks, has_mandate, software_driving):
    check = speaking_check(checks)
    if check and check[1] == "failed":
        return "block"
    if has_mandate:  # a mandate must be presented by the signed agent it names
        return "block" if check is None or check[1] == "absent" else None
    return "step_up" if checks or software_driving else None


visits = {
    "login verified, pay verified": [("login", "verified"), ("pay", "verified")],
    "forged login, pay verified": [("login", "failed"), ("pay", "verified")],
    "login verified, pay unsigned": [("login", "verified"), ("pay", "absent")],
    "no checks at all": [],
}
print(f"{'visit':30} {'speaks':20} {'mandate':8} {'none+software':14} none+person")
for name, checks in visits.items():
    speaks = "-" if not checks else "/".join(speaking_check(checks))
    cells = [floor(checks, True, True), floor(checks, False, True), floor(checks, False, False)]
    print(f"{name:30} {speaks:20} {cells[0]!s:8} {cells[1]!s:14} {cells[2]}")
