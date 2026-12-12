# Toy example (not our code): freeze a policy by pinning the SHA-256 of its text.
# Books' own script for chapter 1.11. Standard library only; writes nothing.
import hashlib

policy = "def decide(amount):\n    return 'step_up' if amount > 10_000 else 'allow'\n"
PINNED = hashlib.sha256(policy.encode("utf-8")).hexdigest()  # written into the test, once


def still_frozen(text):
    lf = text.replace("\r\n", "\n")  # a Windows checkout may show CRLF; the pin is on LF
    return hashlib.sha256(lf.encode("utf-8")).hexdigest() == PINNED


print("pinned:", PINNED[:16], "...")
print("the same text:                  ", still_frozen(policy))
print("the same text, CRLF line endings:", still_frozen(policy.replace("\n", "\r\n")))
print("one comment added:              ", still_frozen(policy + "# tidied\n"))
print("the threshold moved to 9,999:   ", still_frozen(policy.replace("10_000", "9_999")))
