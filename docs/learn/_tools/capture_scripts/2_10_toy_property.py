# Toy example (not our code): an example test and a property test, on a rule with a bug.
# Run it with the project's Python (it needs the hypothesis package, in the dev extra).
from hypothesis import given, settings
from hypothesis import strategies as st


def floor_for(limit, amount):
    """Should block any payment above the limit. The bug: it lets up to ₹100 over through."""
    return "block" if amount > limit + 100 else "allow"


def test_one_example():  # the case we thought of
    assert floor_for(limit=5_000, amount=9_000) == "block"


@settings(derandomize=True, database=None)  # the same cases every run, nothing saved
@given(limit=st.integers(1, 200_000), over=st.integers(1, 400_000))
def test_every_breach_blocks(limit, over):  # the claim itself: any limit, any amount above it
    assert floor_for(limit, limit + over) == "block"


test_one_example()
print("example test: passed")
try:
    test_every_breach_blocks()
except AssertionError as failure:
    print("property test: failed")
    print("\n".join(getattr(failure, "__notes__", [])))
