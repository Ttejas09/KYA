"""Book 1, primers: the smallest HTTP message signature our code makes (RFC 9421).

The books' own script: read-only, not project code, no server. One GET request signed with agent
A0007's key (the published RFC 8037 test key; only its public half is printed), covering only
the three components every agent signature must cover. created and the nonce are fixed so the
output repeats. Chapter 1.1 signs a full payment, body and all.
"""

import sys

from common.ed25519 import public_jwk
from common.http_signatures import HttpRequest, sign_request, signature_base, verify_request
from common.structured_fields import parse_dictionary
from simulation.registry.agent_keys import agent_key

sys.stdout.reconfigure(encoding="utf-8")
key = agent_key("A0007")
jwk = public_jwk(key)
request = HttpRequest("GET", "http://127.0.0.1:8000/bills")
CREATED = 1_793_847_600  # 2026-11-05 08:30:00 India time, golden G02's day
added = sign_request(
    request,
    key,
    covered=("@method", "@authority", "@path"),
    created=CREATED,
    expires=CREATED + 60,
    nonce="kya-book-primer-nonce-01",
    tag="web-bot-auth",
)
print("headers the agent adds:")
for name, value in added.items():
    print(f"  {name}: {value}")

sent = HttpRequest("GET", request.url, added)
entry = parse_dictionary(added["Signature-Input"])["sig1"]
base = signature_base(sent, entry.items, entry.params)
print("\nthe signature base, the bytes Ed25519 signs:")
for line in base.decode("ascii").split("\n"):
    print(" ", line)


def key_for(keyid: str):
    return jwk if keyid == jwk["kid"] else None


print("\nthe bank checks it:")
for label, url in (("as sent", request.url), ("path changed", "http://127.0.0.1:8000/transfer")):
    check = verify_request(HttpRequest("GET", url, added), key_for, authority="127.0.0.1:8000")
    print(f"  {label:13} {check.signature} {check.failure_reason or ''}")
