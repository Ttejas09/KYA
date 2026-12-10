"""Web Bot Auth: how an agent signs each request to the bank, and the rules both sides share (p.14).

An agent signs every HTTP request it sends (RFC 9421, common/http_signatures.py), in the style of
the Web Bot Auth draft (draft-meunier-webbotauth-httpsig-protocol-00, June 2026). The bank's
gateway (bank/gateway/) checks the signature and logs what it found as an agent_identity event.

How an agent signs a request (sign_agent_request):
1. If the request has a body, compute its Content-Digest (RFC 9530), so the body is signed too.
2. Choose what the signature covers (required_components): the method, the host and the path
   always; the query when the URL has one; the body's digest and its Content-Type when there is
   a body (the type says how the bank reads the body: a multipart note can hold text that, read
   as a URL-encoded form, becomes a different payee and amount); the KYA-Mandate header when
   the agent presents a mandate. So what the bank will do can't be changed on the way.
   Not covered: the session cookie. Which account is paid from is bound by the mandate instead,
   whose principal must be the account's (the authority lane, PLAN 2.9).
3. Sign with the agent's key: keyid = the key's JWK thumbprint, tag "web-bot-auth", a creation
   time, an expiry a short time later, and a fresh random nonce.

The rules in this file are our local policy. The draft leaves enforcement to each origin, and
ours is stricter than its minimum in two places (docs/decisions/gateway-signatures.md):
- a nonce is required, not just recommended, because design p.14 blocks any reused signature;
- a signature is valid for at most MAX_VALIDITY_S (5 minutes); the draft only recommends at
  most 24 hours. A short window keeps the replay memory small and the replay window tight.
"""

from __future__ import annotations

import re
import secrets
import time
from collections.abc import Mapping
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from common.http_signatures import REQUIRED_COMPONENTS, HttpRequest, content_digest, sign_request
from common.jwk import b64url

TAG = "web-bot-auth"  # the draft: tag "MUST be web-bot-auth"
MAX_VALIDITY_S = 300  # expires - created may be at most 5 minutes (our policy)
DEFAULT_VALIDITY_S = 60  # what our agents use: a signature for the request being sent, now
CLOCK_SKEW_S = 5  # how far the gateway tolerates the agent's clock being off
NONCE_BYTES = 64  # the draft recommends a 64-byte random nonce, base64url-encoded
# The gateway accepts 16 to 96 random bytes in base64url (22 to 128 characters): enough to be
# unpredictable, and short enough that remembering every nonce stays cheap.
NONCE_PATTERN = re.compile(r"[A-Za-z0-9_-]{22,128}")

MANDATE_COMPONENT = "kya-mandate"  # the KYA-Mandate header, in RFC 9421's lower-case form
DIGEST_COMPONENT = "content-digest"
TYPE_COMPONENT = "content-type"
# The largest body the gateway reads to check its digest. Bank forms are a few hundred bytes;
# 64 KiB leaves room for any mandate-sized JSON while keeping one request's memory bounded.
MAX_BODY_BYTES = 64 * 1024


def _has_header(headers: Mapping[str, str], name: str) -> bool:
    return any(isinstance(key, str) and key.lower() == name for key in headers)


def required_components(url: str, body: bytes, headers: Mapping[str, str]) -> tuple[str, ...]:
    """What a signature on this request must cover (our policy; the gateway checks the same)."""
    components = list(REQUIRED_COMPONENTS)  # @method, @authority, @path
    if urlsplit(url).query:
        components.append("@query")  # /transfer?payee=... must not be changeable in transit
    if body:
        components.append(DIGEST_COMPONENT)  # the body itself, through its digest
        components.append(TYPE_COMPONENT)  # and how the bank will read it
    if _has_header(headers, MANDATE_COMPONENT):
        components.append(MANDATE_COMPONENT)  # so no one can swap the mandate (PLAN 1.7)
    return tuple(components)


def new_nonce() -> str:
    """A fresh nonce: 64 random bytes as base64url (86 characters), as the draft recommends."""
    return b64url(secrets.token_bytes(NONCE_BYTES))


def sign_agent_request(
    method: str,
    url: str,
    headers: Mapping[str, str],
    body: bytes,
    private_key: Ed25519PrivateKey,
    *,
    created: int | None = None,
    validity_s: int = DEFAULT_VALIDITY_S,
    nonce: str | None = None,
) -> dict[str, str]:
    """The headers an agent adds to sign this request: Content-Digest (with a body), plus
    Signature-Input and Signature.

    headers are the ones the agent will send (a KYA-Mandate header among them, if any). Times
    are Unix seconds; created defaults to now. Each call draws a new nonce unless given one.
    """
    if isinstance(validity_s, bool) or not 0 < validity_s <= MAX_VALIDITY_S:
        raise ValueError(f"a signature is valid for 1 to {MAX_VALIDITY_S} seconds")
    if created is None:
        created = int(time.time())
    nonce = new_nonce() if nonce is None else nonce
    if not NONCE_PATTERN.fullmatch(nonce):
        raise ValueError("a nonce is 22 to 128 characters of base64url")
    if len(body) > MAX_BODY_BYTES:
        raise ValueError(f"the gateway checks bodies of at most {MAX_BODY_BYTES} bytes")

    # Step 1: the body's digest joins the headers that will be sent (any old one is replaced).
    added: dict[str, str] = {}
    sent = {key: value for key, value in headers.items() if key.lower() != DIGEST_COMPONENT}
    if body:
        added["Content-Digest"] = content_digest(body)
        sent["Content-Digest"] = added["Content-Digest"]

    # Steps 2 and 3: cover everything that matters, then sign.
    added.update(
        sign_request(
            HttpRequest(method, url, sent),
            private_key,
            covered=required_components(url, body, sent),
            created=created,
            expires=created + validity_s,
            nonce=nonce,
            tag=TAG,
        )
    )
    return added
