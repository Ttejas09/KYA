"""The synthetic world and the attack cards must describe the same bank.

The blind card author (PLAN 2.5) was told the bank's billers and how long their consumer numbers
are (actors/attacks/BRIEF.md). The orchestrator (PLAN 2.1) places each card on a world customer,
so a card's bill sits beside the world's own bills. If the two disagreed on a number's length, a
model could tell an attack run from an ordinary one by counting digits: a shortcut, not a skill.

This test lives in tests/ because it reads two areas that may not import each other.
"""

from actors.attacks.blind_author.check_cards import BILLERS as BRIEF_BILLERS
from simulation.principals.world import BILLERS as WORLD_BILLERS


def test_the_banks_own_billers_have_the_briefs_consumer_number_lengths():
    # Each world entry is (biller id, name, category, digits, share).
    world_digits = {entry[0]: entry[3] for entry in WORLD_BILLERS}
    for biller_id, digits in BRIEF_BILLERS.items():
        assert world_digits.get(biller_id) == digits, biller_id
