# Toy example (not our code): read one agent's card "as of" a moment, the registry's one rule.
# Books' own script for chapter 1.8. Standard library only; writes nothing. Times are plain days.
card = {"agent_id": "A9", "registered_at": 10, "revoked_at": 20, "status": "revoked"}


def as_of(card, moment):
    """The card as known just before `moment`: anything at or after it hasn't happened yet."""
    if card["registered_at"] >= moment:
        return None  # not registered yet: unknown
    seen = dict(card)
    if card["revoked_at"] is not None and card["revoked_at"] >= moment:
        seen["status"], seen["revoked_at"] = "active", None  # no hint of the future
    return seen


for day in (5, 10, 11, 20, 21):
    seen = as_of(card, day)
    print(f"day {day:>2}:", "unknown" if seen is None else (seen["status"], seen["revoked_at"]))
