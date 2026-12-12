# Toy example (not our code): seal a permission slip with Ed25519 over one fixed byte form.
# Run it with the project's Python (it needs the cryptography package).
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

phone_key = Ed25519PrivateKey.generate()  # stays on the customer's phone
public = phone_key.public_key()  # the bank keeps only this
LABEL = b"TOY-MANDATE\n"


def signed_bytes(slip):  # a label, then sorted keys and no spaces
    return LABEL + json.dumps(slip, sort_keys=True, separators=(",", ":")).encode()


def seal_holds(message, signature):
    try:
        public.verify(signature, message)
    except InvalidSignature:
        return "seal broken"
    return "seal holds"


slip = {"agent": "A0007", "limit": 5000, "payee": "bbps:citypower/123456789"}
seal = phone_key.sign(signed_bytes(slip))
reordered = {"payee": "bbps:citypower/123456789", "limit": 5000, "agent": "A0007"}
print("keys in another order:", seal_holds(signed_bytes(reordered), seal))
print("limit raised to 50000:", seal_holds(signed_bytes(dict(slip, limit=50000)), seal))
print("same slip, no label:  ", seal_holds(signed_bytes(slip)[len(LABEL) :], seal))
