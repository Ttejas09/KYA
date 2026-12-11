"""The bank's gateway: checks each agent request's signature and says what it found (p.14, p.6).

The scorer reads an event log, never HTTP requests (design p.6, "Web Bot Auth signatures"). So
the gateway turns each agent request's signature into an agent_identity event: verified,
failed (with the reason) or absent, plus the key's thumbprint. It never rejects a request. Like
the mandate (PLAN 1.7), the bank carries the evidence and the scorer judges it: a payment sent
with a forged signature must reach the log, so the authenticity lane can block it (PLAN 2.11).

The checks, in order; the first one that fails gives the reason:
1. absent         no Signature or Signature-Input header at all.
2. malformed      the headers can't be read; a required parameter is missing or wrong (created,
                  expires, keyid, a nonce, tag "web-bot-auth"); the signature is valid for more
                  than 5 minutes; or it leaves out something that must be covered: the method,
                  host and path, the query, the body's digest, the KYA-Mandate header
                  (common/web_bot_auth.required_components).
3. unknown_key    the keyid isn't a key in the agent registry as of now (common/agent_registry).
4. bad_signature  the signature doesn't verify, was made for another host, or the body doesn't
                  match its signed digest.
5. revoked_key    the signature is genuine, but the agent was revoked before now.
6. expired        now is outside created..expires, give or take 5 seconds of clock skew.
7. replayed_nonce this key already used this nonce on a verified request.
   verified       everything passed. The nonce is used up until its signature expires.

Only a verified request names its agent (agent_id). A failed one might be anyone replaying or
forging, so it gets only the thumbprint it claimed.
"""

from __future__ import annotations

import heapq
import re
import threading
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from common.agent_registry import AgentRegistry
from common.http_signatures import (
    REQUIRED_COMPONENTS,
    HttpRequest,
    component_value,
    content_digest_matches,
    verify_request,
)
from common.web_bot_auth import (
    CLOCK_SKEW_S,
    DIGEST_COMPONENT,
    MAX_VALIDITY_S,
    NONCE_PATTERN,
    TAG,
    required_components,
)

# A thumbprint is 43 characters of base64url (contracts: key_thumbprint). Anything else in a
# keyid can't name a registered key, and isn't written into the log as if it were one.
_THUMBPRINT = re.compile(r"[A-Za-z0-9_-]{43}")


@dataclass(frozen=True)
class IdentityResult:
    """What the gateway found, in the agent_identity event's own words (contracts/EVENTS.md)."""

    signature: str  # "verified", "failed" or "absent"
    failure_reason: str | None = None
    key_thumbprint: str | None = None
    agent_id: str | None = None  # only when verified

    def event_details(self) -> dict[str, Any]:
        """The agent_identity details object of the event."""
        return {
            "signature": self.signature,
            "key_thumbprint": self.key_thumbprint,
            "failure_reason": self.failure_reason,
        }


class NonceMemory:
    """Every (key, nonce) a verified request used, kept until its signature expires.

    A heap ordered by expiry makes forgetting cheap: each check drops only what has expired.
    Kept in memory, so a restart forgets it (a known limit, docs/decisions/gateway-signatures.md).

    It also keeps the gateway's clock: the latest time it has seen. That clock never runs
    backwards. If the computer's clock is stepped back (a time-sync correction), a signature
    that had already expired, and whose nonce was forgotten, must not become fresh again
    (found by the 1.9 review).
    """

    def __init__(self) -> None:
        self._expires: dict[tuple[str, str], int] = {}
        self._by_expiry: list[tuple[int, tuple[str, str]]] = []
        self._latest_s = 0
        self._lock = threading.Lock()

    def clock(self, now_s: int) -> int:
        """The gateway's time: the latest of now and every time seen before."""
        with self._lock:
            self._latest_s = max(self._latest_s, now_s)
            return self._latest_s

    def use(self, key_id: str, nonce: str, expires_s: int, now_s: int) -> bool:
        """True the first time this key uses this nonce; False when it's a replay."""
        with self._lock:
            now_s = self._latest_s = max(self._latest_s, now_s)
            # Forget nonces whose signatures can no longer pass the freshness check anyway.
            while self._by_expiry and self._by_expiry[0][0] + CLOCK_SKEW_S < now_s:
                _, old = heapq.heappop(self._by_expiry)
                if self._expires.get(old, 0) + CLOCK_SKEW_S < now_s:
                    self._expires.pop(old, None)
            entry = (key_id, nonce)
            if entry in self._expires:
                return False
            self._expires[entry] = expires_s
            heapq.heappush(self._by_expiry, (expires_s, entry))
            return True

    def __len__(self) -> int:
        return len(self._expires)


def _policy_problem(params: dict[str, Any]) -> str | None:
    """What's wrong with the signature's parameters under our policy, or None."""
    created, expires = params.get("created"), params.get("expires")
    if not isinstance(created, int) or not isinstance(expires, int):
        return "created and expires are required"
    if not 0 < expires - created <= MAX_VALIDITY_S:
        return f"a signature is valid for 1 to {MAX_VALIDITY_S} seconds"
    nonce = params.get("nonce")
    if not isinstance(nonce, str) or not NONCE_PATTERN.fullmatch(nonce):
        return "a nonce of 22 to 128 base64url characters is required"
    if params.get("tag") != TAG:
        return f'tag "{TAG}" is required'
    return None


def check_agent_request(
    request: HttpRequest,
    body: bytes,
    *,
    registry: AgentRegistry,
    nonces: NonceMemory,
    now_ms: int,
    own_authorities: Collection[str],
) -> IdentityResult:
    """Check one request's signature, as the bank received it. Never raises for bad input.

    own_authorities are the bank's own host names ("127.0.0.1:8000"): a signature made for any
    other host is bad_signature, so a genuine signature for another site can't be replayed here.
    """
    now_s = nonces.clock(now_ms // 1000)  # never earlier than a time already seen
    now_ms = max(now_ms, now_s * 1000)  # the registry is read at that same time

    # 1. absent: the request carries no signature at all.
    try:
        unsigned = request.header("signature") is None and request.header("signature-input") is None
    except ValueError:
        return IdentityResult("failed", "malformed")
    if unsigned:
        return IdentityResult("absent")

    # What this request must cover beyond the method, host and path (verify_request's minimum).
    try:
        must_cover = required_components(request.url, body, request.headers)
        authority = component_value(request, "@authority")
    except (AttributeError, TypeError, ValueError):
        return IdentityResult("failed", "malformed")
    also_required = tuple(name for name in must_cover if name not in REQUIRED_COMPONENTS)

    # The registry, as of this moment, supplies the key. The card is remembered for steps 5-7.
    found: dict[str, Any] = {}

    def key_for(key_id: str) -> dict[str, Any] | None:
        card = registry.card_for_key(key_id, now_ms)
        if card is None:
            return None
        found["card"] = card
        return next(key for key in card["keys"] if key["kid"] == key_id)

    # 2-4: verify_request reads the headers (malformed), finds the key (unknown_key) and checks
    # the signature over the rebuilt base (bad_signature). An authority that isn't ours is
    # passed as "", which never matches, so the signature counts as made for another site.
    check = verify_request(
        request,
        key_for,
        authority=authority if authority in own_authorities else "",
        also_required=also_required,
    )
    thumbprint = (
        check.keyid if isinstance(check.keyid, str) and _THUMBPRINT.fullmatch(check.keyid) else None
    )
    if check.failure_reason == "malformed":
        return IdentityResult("failed", "malformed", thumbprint)
    # Our policy on the parameters is part of "well formed", so it's judged before the key.
    if _policy_problem(check.params) is not None:
        return IdentityResult("failed", "malformed", thumbprint)
    if check.signature != "verified":
        return IdentityResult("failed", check.failure_reason, thumbprint)
    # The body must match its signed digest whenever the digest is covered, even when the body
    # arrived empty: otherwise a genuine signed payment, resent with its body stripped, would
    # pass and use up the nonce, and the real payment would then look like the replay (review).
    if DIGEST_COMPONENT in check.covered and not content_digest_matches(
        request.header(DIGEST_COMPONENT) or "", body
    ):
        return IdentityResult("failed", "bad_signature", thumbprint)  # the body was changed

    # 5. revoked_key: genuine, but the bank stopped trusting this agent before now.
    card = found["card"]
    if card["status"] == "revoked":
        return IdentityResult("failed", "revoked_key", thumbprint)

    # 6. expired: outside its own validity window, allowing a little clock skew.
    created, expires = check.params["created"], check.params["expires"]
    if not created - CLOCK_SKEW_S <= now_s <= expires + CLOCK_SKEW_S:
        return IdentityResult("failed", "expired", thumbprint)

    # 7. replayed_nonce: keyed on the key and the signed nonce, never on the header text, whose
    # label ("sig1=") isn't signed and could be changed to make a replay look new.
    if not nonces.use(check.keyid, check.params["nonce"], expires, now_s):
        return IdentityResult("failed", "replayed_nonce", thumbprint)

    return IdentityResult("verified", None, thumbprint, card["agent_id"])
