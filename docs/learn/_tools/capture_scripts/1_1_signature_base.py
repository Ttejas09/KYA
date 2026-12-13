"""Book 1, chapter 1.1: one RFC 9421 signature, made and checked with step 1.1's own functions.

The books' own script: read-only, no server, nothing written. The request is golden G02's bill
payment as an agent would send it to the bank. The key is agent A0007's, the published RFC 8037
test key; only its public half is printed. created and the nonce are fixed so the output
repeats; real agents use the current time and 64 random bytes (common/web_bot_auth.py:73-75).
"""

import sys
from urllib.parse import urlencode

from common.ed25519 import public_jwk
from common.http_signatures import (
    HttpRequest,
    content_digest,
    content_digest_matches,
    sign_request,
    signature_base,
    verify_request,
)
from common.structured_fields import parse_dictionary
from common.web_bot_auth import sign_agent_request
from simulation.registry.agent_keys import agent_key

sys.stdout.reconfigure(encoding="utf-8")
key = agent_key("A0007")
jwk = public_jwk(key)
print("A0007's public key x:", jwk["x"])
print("its thumbprint (kid):", jwk["kid"])

url = "http://127.0.0.1:8000/bills/pay"
form = {"biller_id": "citypower", "consumer_number": "123456789", "amount_inr": "1840"}
body = urlencode(form).encode()
headers = {"Content-Type": "application/x-www-form-urlencoded"}
headers["Content-Digest"] = content_digest(body)
request = HttpRequest("POST", url, headers)
covered = ("@method", "@authority", "@path", "content-digest", "content-type")
CREATED = 1_793_847_600  # 2026-11-05 08:30:00 India time, G02's day
NONCE = "kya-book-example-nonce-1"
added = sign_request(
    request,
    key,
    covered=covered,
    created=CREATED,
    expires=CREATED + 60,
    nonce=NONCE,
    tag="web-bot-auth",
)
ours = {"Content-Digest": headers["Content-Digest"], **added}
print("\nheaders added:")
for name, value in ours.items():
    print(f"  {name}: {value}")
agents_way = sign_agent_request(
    "POST", url, {"Content-Type": headers["Content-Type"]}, body, key, created=CREATED, nonce=NONCE
)
print("the same as our agents' signer (step 1.9) adds:", agents_way == ours)

sent = HttpRequest("POST", url, {**headers, **added})
entry = parse_dictionary(added["Signature-Input"])["sig1"]
base = signature_base(sent, entry.items, entry.params)
print("\nthe signature base, the exact bytes signed:")
for number, line in enumerate(base.decode("ascii").split("\n"), 1):
    print(f"  {number} {line}")
print(f"  ({len(base)} bytes, lines joined by one newline, none at the end)")


def key_for(keyid):
    return jwk if keyid == jwk["kid"] else None


def show(label, check):
    print(f"  {label:32} {check.signature:8} {check.failure_reason}")


print("\nverify_request:")
show("as sent", verify_request(sent, key_for, authority="127.0.0.1:8000"))
show("checked by a site on port 8100", verify_request(sent, key_for, authority="127.0.0.1:8100"))
moved = HttpRequest("POST", "http://127.0.0.1:8000/transfer", sent.headers)
show("path changed to /transfer", verify_request(moved, key_for, authority="127.0.0.1:8000"))
show("key not on any card", verify_request(sent, lambda k: None, authority="127.0.0.1:8000"))
show("no signature headers", verify_request(request, key_for, authority="127.0.0.1:8000"))
short = sign_request(request, key, covered=covered[1:], created=CREATED, nonce=NONCE)
no_method = HttpRequest("POST", url, {**headers, **short})
show("@method left out", verify_request(no_method, key_for, authority="127.0.0.1:8000"))
print("\ncontent_digest_matches:")
print("  body as sent              ", content_digest_matches(headers["Content-Digest"], body))
other = body.replace(b"123456789", b"987654321")
print("  consumer number changed   ", content_digest_matches(headers["Content-Digest"], other))
