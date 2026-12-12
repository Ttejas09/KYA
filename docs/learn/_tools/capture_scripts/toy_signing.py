# Toy example (not our code): sign a request line, verify it, catch a tamper and a replay.
# Run it with the project's Python (it needs the cryptography package).
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

agent_key = Ed25519PrivateKey.generate()  # the agent keeps this secret
public = agent_key.public_key()  # the bank holds only this
seen_nonces = set()


def base(method, path, body, nonce):
    return f"{method} {path}\n{body}\nnonce={nonce}".encode()


def gateway(method, path, body, nonce, signature):
    try:
        public.verify(signature, base(method, path, body, nonce))
    except InvalidSignature:
        return "bad_signature"
    if nonce in seen_nonces:
        return "replayed_nonce"
    seen_nonces.add(nonce)  # only a verified request uses up its nonce
    return "verified"


sig = agent_key.sign(base("POST", "/transfer", "amount_inr=500", "n1"))
print(gateway("POST", "/transfer", "amount_inr=500", "n1", sig))  # verified
print(gateway("POST", "/transfer", "amount_inr=50000", "n1", sig))  # bad_signature
print(gateway("POST", "/transfer", "amount_inr=500", "n1", sig))  # replayed_nonce
