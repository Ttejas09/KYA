"""Toy example (not our code). Book 1, chapter 1.2-1.6: why the bank cleans and salts what it logs.

The books' own script. Part 1 cleans one browser event the way an allowlist does: only payee and
amount fields keep their text, and the pressed key is dropped. Part 2 shows why an address is
hashed with a secret salt (HMAC) and not with plain SHA-256: anyone holding the log can try every
address in a small range against the plain hash, but not against the salted one.
"""

import hashlib
import hmac
import sys

KEEP_TEXT_FOR = {"transfer-amount", "payee-identifier"}  # the toy's allowlist
TOY_SALT = b"toy salt, printed here, so not a secret"


def clean(event: dict) -> dict:
    kept = dict(event)
    kept.pop("key", None)  # which key was pressed is never kept
    if kept.get("element_id") not in KEEP_TEXT_FOR:
        kept["value"] = None  # anything but a payee or an amount loses its text
    return kept


def plain(address: str) -> str:
    return hashlib.sha256(address.encode()).hexdigest()[:12]


def salted(address: str, salt: bytes) -> str:
    return "nh_" + hmac.new(salt, address.encode(), hashlib.sha256).hexdigest()[:12]


def guess(logged: str, hasher) -> str | None:
    """Try all 256 addresses of one small network against a hash found in a log."""
    for last in range(256):
        candidate = f"10.0.0.{last}"
        if hasher(candidate) == logged:
            return candidate
    return None


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print("Part 1: the allowlist")
    for event in (
        {"element_id": "login-password", "value": "hunter2", "key": "2"},
        {"element_id": "transfer-amount", "value": "500", "key": "0"},
    ):
        print(f"  sent    {event}")
        print(f"  written {clean(event)}")

    address = "10.0.0.42"
    print("\nPart 2: hashing the customer's address", address)
    plain_logged = plain(address)
    salted_logged = salted(address, TOY_SALT)
    print(f"  plain SHA-256 in the log: {plain_logged}")
    print(f"    reversed by trying 256 addresses: {guess(plain_logged, plain)}")
    print(f"  salted HMAC in the log:   {salted_logged}")
    no_salt = guess(salted_logged, lambda a: salted(a, b"a guess at the salt"))
    print(f"    reversed without the salt: {no_salt}")
    print(f"  same address, same salt, same hash: {salted(address, TOY_SALT) == salted_logged}")


if __name__ == "__main__":
    main()
