"""Book 1, primers: agent A0007's key id worked out step by step (RFC 7638), next to our code.

The books' own script: read-only, not project code. The key is A0007's, the published RFC 8037
test key; only its public half is used.
"""

import hashlib
import json
import sys

from common.canonical import canonical_bytes
from common.ed25519 import public_jwk
from common.jwk import b64url, jwk_thumbprint
from simulation.registry.agent_keys import agent_key

sys.stdout.reconfigure(encoding="utf-8")
jwk = public_jwk(agent_key("A0007"))
print("A0007's public JWK:")
print(" ", json.dumps(jwk))

required = {"crv": jwk["crv"], "kty": jwk["kty"], "x": jwk["x"]}
data = canonical_bytes(required)
print("\n1. keep only crv, kty and x; sort them; no spaces:")
print(" ", data.decode("ascii"), f"({len(data)} bytes)")
digest = hashlib.sha256(data).digest()
print("2. SHA-256 of those bytes:")
print(" ", digest.hex())
print("3. base64url, no padding:")
print(" ", b64url(digest))

print("\nour jwk_thumbprint():", jwk_thumbprint(jwk))
reordered = {"x": jwk["x"], "kty": "OKP", "crv": "Ed25519", "use": "sig"}
print("members reordered, one added:", jwk_thumbprint(reordered))
changed = {**required, "x": ("A" if jwk["x"][0] != "A" else "B") + jwk["x"][1:]}
print("first character of x changed:", jwk_thumbprint(changed))
