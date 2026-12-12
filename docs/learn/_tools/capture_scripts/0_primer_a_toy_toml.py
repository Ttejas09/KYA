# Toy example (not our code): two catalogue-like entries in TOML, read with Python's tomllib.
# The books' own script. Our real catalogue is contracts/reason_codes.toml.
import sys
import tomllib

sys.stdout.reconfigure(encoding="utf-8")
text = """
version = "0.1"

[codes.AMOUNT_ABOVE_LIMIT]
lane = "authority"
min_action = "block"
template = "Payment of ₹{amount} is above the limit of ₹{limit}"

[codes.KNOWN_DEVICE]
lane = "context"
template = "Payment from a device this customer has used before"
"""
catalogue = tomllib.loads(text)  # TOML text in, a plain Python dict out
print(type(catalogue).__name__, sorted(catalogue["codes"]))
entry = catalogue["codes"]["AMOUNT_ABOVE_LIMIT"]
print(entry["lane"], entry["min_action"])
print(entry["template"].format(amount="9,500", limit="5,000"))
print(catalogue["codes"]["KNOWN_DEVICE"].get("min_action"))  # absent key: None
