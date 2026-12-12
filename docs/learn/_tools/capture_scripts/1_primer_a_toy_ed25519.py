# Toy example (not our code): sign with Ed25519, verify, then change one byte and verify again.
# It uses the cryptography library directly. The key is made from a fixed phrase, so the output
# repeats; it protects nothing. Only the public key and the signature's length are printed.

import hashlib
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.stdout.reconfigure(encoding="utf-8")


def toy_key(phrase: bytes) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(phrase).digest())


private_key = toy_key(b"a toy key for the book, never a real one")
public_key = private_key.public_key()
print("public key, 32 bytes:", public_key.public_bytes(Encoding.Raw, PublicFormat.Raw).hex())

message = "pay ₹1,840 to bbps:citypower/123456789".encode()
signature = private_key.sign(message)
print("signature:", len(signature), "bytes")
print("signed twice, the same signature:", private_key.sign(message) == signature)


def check(label: str, key, data: bytes, sig: bytes) -> None:
    try:
        key.verify(sig, data)
        answer = "accepted"
    except InvalidSignature:
        answer = "refused"
    print(f"  {label:42} {answer}")


print("verify:")
check("the message as signed", public_key, message, signature)
check(
    "one character changed (₹1,840 to ₹9,840)",
    public_key,
    message.replace(b"1,840", b"9,840"),
    signature,
)
flipped = bytes([signature[0] ^ 1]) + signature[1:]
check("one bit of the signature flipped", public_key, message, flipped)
other = toy_key(b"another toy key").public_key()
check("checked with someone else's public key", other, message, signature)
