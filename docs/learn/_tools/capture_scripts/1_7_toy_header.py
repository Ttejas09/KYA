# Toy example (not our code): carry a JSON object in a plain-ASCII header, strictly.
# Books' own script for chapter 1.7. Standard library only; writes nothing.
import base64
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")


def to_header(obj):  # compact UTF-8 JSON, then base64url without padding
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return base64.urlsafe_b64encode(text.encode("utf-8")).rstrip(b"=").decode("ascii")


def from_header(value):
    raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    obj = json.loads(raw.decode("utf-8"))  # Python's reader is lenient
    json.dumps(obj, allow_nan=False)  # strict JSON can't write NaN or infinity back
    return obj


value = to_header({"purpose_text": "बिजली ₹1,840"})
print("header is plain ASCII:", value.isascii(), value)
print("round trip:", from_header(value))
sneaky = base64.urlsafe_b64encode(b'{"max_amount_per_txn": 1e400}').decode().rstrip("=")
print("Python reads 1e400 as:", json.loads(b'{"x": 1e400}')["x"])
try:
    from_header(sneaky)
except ValueError as error:
    print("but strict JSON refuses to write it back:", error)
