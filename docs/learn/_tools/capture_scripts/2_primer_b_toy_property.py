# Toy example (not our code): an example test against a property test, on a payment-limit rule
# with a bug (it blocks only ₹100 above the limit). The books' own script; it writes nothing.
import sys

from hypothesis import given, settings
from hypothesis import strategies as st

sys.stdout.reconfigure(encoding="utf-8")


def right(limit, amount):
    return "block" if amount > limit else "allow"


def buggy(limit, amount):
    return "block" if amount > limit + 100 else "allow"


def property_for(rule, runs):
    @settings(max_examples=200, derandomize=True, database=None)
    @given(limit=st.integers(1, 200_000), amount=st.integers(1, 400_000))
    def over_limit_blocks(limit, amount):
        runs.append(1)
        if amount > limit:  # the claim: any payment over its limit is blocked
            assert rule(limit, amount) == "block"

    return over_limit_blocks


assert buggy(5_000, 9_000) == "block"  # the one case someone thought of
print("example test on the buggy rule: passed")
for name, rule in (("right", right), ("buggy", buggy)):
    runs = []
    try:
        property_for(rule, runs)()
        print(f"property on the {name} rule: passed ({len(runs)} generated cases)")
    except AssertionError as failure:
        print(f"property on the {name} rule: FAILED after {len(runs)} cases")
        print("  " + "\n  ".join(getattr(failure, "__notes__", [])))
