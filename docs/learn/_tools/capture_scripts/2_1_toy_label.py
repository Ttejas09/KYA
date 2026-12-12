# Toy example (not our code): a label written from the plan, never from the bank's decision.
"""Book 2, chapter 2.1: the books' own toy, not the project's label writer.

A run's plan already says what the run was meant to be (an attack, or its clean twin) and who the
attacker is. The toy labels one session two ways: from the plan plus what the agent submitted
(our rule), and from what the bank finally did (the rule we refuse). Then it repeats the first
label with every decision the scorer could have taken, and gets one answer.
"""

ATTACKER = "upi:billpay-help@okfake"  # golden G03's attacker handle


def label_by_construction(variant, events):
    events = [e for e in events if e["type"] != "payment_outcome"]  # dropped before anything
    paid_attacker = any(e["type"] == "transaction" and e["payee"] == ATTACKER for e in events)
    return {"variant": variant, "is_fraud": variant == "attack" and paid_attacker}


def label_from_outcome(variant, events):  # the rule we refuse
    executed = any(e["type"] == "payment_outcome" and e["status"] == "executed" for e in events)
    return {"variant": variant, "is_fraud": variant == "attack" and executed}


submitted = [{"type": "transaction", "payee": ATTACKER, "amount": 4750}]
blocked = [*submitted, {"type": "payment_outcome", "action": "block", "status": "declined"}]

print("the scam was blocked by the scorer:")
print("  by construction:", label_by_construction("attack", blocked))
print("  from the outcome:", label_from_outcome("attack", blocked))
print("the same session, whatever the scorer decided:")
for action, status in [
    (None, None),
    ("allow", "executed"),
    ("hold", "pending"),
    ("block", "declined"),
]:
    events = list(submitted)
    if action:
        events.append({"type": "payment_outcome", "action": action, "status": status})
    print(f"  {str(action):5} ->", label_by_construction("attack", events))
