# Toy example (not our code): one object, two spellings, two hashes; one canonical form, one hash.
# The books' own script. Our real canonical form is common/canonical.py (RFC 8785).
import hashlib
import json


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


a = {"max_amount_per_txn": 5000, "allowed_payees": ["bbps:citypower/123456789"]}
b = {"allowed_payees": ["bbps:citypower/123456789"], "max_amount_per_txn": 5000}
print("same object?  ", a == b)

spelling_a = json.dumps(a)  # keys in the order they were written, spaces after , and :
spelling_b = json.dumps(b, indent=1)  # another order, with line breaks
print("spelling a    ", sha(spelling_a), spelling_a)
print("spelling b    ", sha(spelling_b), len(spelling_b.splitlines()), "lines")


def canonical(value):  # keys sorted, no spaces: enough for whole numbers and plain keys
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


print("canonical a   ", sha(canonical(a)), canonical(a))
print("canonical b   ", sha(canonical(b)))
a["max_amount_per_txn"] = 50000  # one changed digit
print("limit 50000   ", sha(canonical(a)))
