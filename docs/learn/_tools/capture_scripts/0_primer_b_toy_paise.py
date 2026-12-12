# Toy example (not our code): a function and two tests for it. 0_primer_b_pytest.py copies this
# file to a temporary folder as test_paise.py and runs pytest on it; the second test fails.
def rupees_to_paise(rupees):
    return int(rupees * 100)


def test_whole_rupees():
    assert rupees_to_paise(500) == 50000


def test_rupees_and_paise():
    assert rupees_to_paise(19.99) == 1999
