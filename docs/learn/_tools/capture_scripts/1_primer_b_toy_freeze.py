# Toy example (not our code): a rule policy frozen by the hash of its text.
import hashlib

POLICY = "step_up if new_payee and amount > 10000 else allow"
PINNED = hashlib.sha256(POLICY.encode()).hexdigest()  # written down before any results exist


def decide(policy, new_payee, amount):
    limit = int(policy.split("> ")[1].split()[0])
    return "step_up" if new_payee and amount > limit else "allow"


def frozen(policy):
    return hashlib.sha256(policy.encode()).hexdigest() == PINNED


payment = (True, 9500)  # a new payee, Rs 9,500
print("pinned :", PINNED[:16], "| decides", decide(POLICY, *payment), "| frozen:", frozen(POLICY))

# After seeing results, someone "improves" the baseline so it catches more:
tuned = POLICY.replace("10000", "9000")
print("tuned  :", hashlib.sha256(tuned.encode()).hexdigest()[:16], end=" ")
print("| decides", decide(tuned, *payment), "| frozen:", frozen(tuned))
