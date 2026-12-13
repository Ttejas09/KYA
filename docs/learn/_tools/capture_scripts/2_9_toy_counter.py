# Toy example (not our code): one mandate's daily counter. A payment is counted when it is
# decided (unless blocked), then corrected when its visit ends, and never counted twice.
counter = {"count": 0, "counted": set()}


def decide(payment, action):
    if action != "block" and payment not in counter["counted"]:
        counter["count"] += 1
        counter["counted"].add(payment)
    print(f"decide  {payment} ({action:<7}): count {counter['count']}")


def observe(payment, outcome):
    moved = outcome in ("executed", "pending")  # money that moved or may still move
    if moved and payment not in counter["counted"]:
        counter["count"] += 1
        counter["counted"].add(payment)
    elif not moved and payment in counter["counted"]:
        counter["count"] -= 1
        counter["counted"].discard(payment)
    print(f"observe {payment} ({outcome:<8}): count {counter['count']}")


decide("e1", "hold")
decide("e2", "step_up")
observe("e1", "pending")
observe("e1", "pending")  # the same visit observed twice: nothing changes
observe("e2", "declined")  # the step-up was never confirmed: taken back off
decide("e3", "block")  # a blocked payment spends nothing
