# Toy example (not our code): why a device id is hashed with a secret salt (HMAC), not plainly.
# The device id and both salts are made up for this page; the project's real salt is never used.
# The output's shape, a prefix and 12 hex characters, copies what bank/app/logger.py writes.

import hashlib
import hmac

device_id = "toy-laptop-serial-0042"


def plain(value: str) -> str:
    return "dh_" + hashlib.sha256(value.encode()).hexdigest()[:12]


def salted(salt: bytes, value: str) -> str:
    return "dh_" + hmac.new(salt, value.encode(), hashlib.sha256).hexdigest()[:12]


print("plain SHA-256, anyone can recompute it:")
print("  the device       ", plain(device_id))
print("  a guess, the same", plain("toy-laptop-serial-0042"))
print("HMAC with salt A, kept secret by the bank:")
print("  visit 1          ", salted(b"made-up salt A", device_id))
print("  visit 2          ", salted(b"made-up salt A", device_id))
print("HMAC with salt B, another deployment:")
print("  the same device  ", salted(b"made-up salt B", device_id))
