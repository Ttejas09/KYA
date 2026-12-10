"""HTTP request signatures (RFC 9421), for Ed25519 only (design p.14, Web Bot Auth).

Each registered agent signs every request it sends to the bank, and the bank's gateway checks it
(PLAN 1.9). Signing a request means:
1. pick the parts of the request that matter: the method, the host, the path, some headers;
2. write them out in one exact text form, the "signature base";
3. sign those bytes with the agent's Ed25519 key.

Two headers carry the result, written as structured fields (common/structured_fields.py):

    Signature-Input: sig1=("@method" "@authority" "@path");created=1765400000;keyid="kPrK..."
    Signature: sig1=:<the 64 signature bytes in base64>:

The gateway rebuilds the signature base from the request it actually received and checks the
signature. A different method, host, path or covered header changes the base, so the check
fails. To protect the body too, the agent sends a Content-Digest header (RFC 9530) and covers it.

What stays out of this file: whether the key is registered or revoked, whether the signature is
fresh, and whether its nonce was seen before. Those need the registry, a clock and memory, so
they are the gateway's checks (PLAN 1.9). Our own code, not a library
(docs/decisions/signatures-and-keys.md); tests reproduce RFC 9421 B.2.6 byte for byte.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from common.ed25519 import public_jwk, verify
from common.jwk import b64url
from common.structured_fields import (
    InnerList,
    Param,
    check_key,
    parse_dictionary,
    serialize_byte_sequence,
    serialize_inner_list,
    serialize_string,
)

# Web Bot Auth requires the host; we also require the method and path, so a signature for
# "GET /balance" can never be replayed as "POST /transfer".
REQUIRED_COMPONENTS = ("@method", "@authority", "@path")
_DEFAULT_PORTS = {"http": 80, "https": 443}
# The signature parameters RFC 9421 section 2.3 defines, and the type each must have.
_PARAM_TYPES = {"created": int, "expires": int, "nonce": str, "keyid": str, "alg": str, "tag": str}
_METHOD = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]+")  # an HTTP token (RFC 9110 5.6.2)


@dataclass(frozen=True)
class HttpRequest:
    """The parts of a request a signature can cover. A header sent several times must be joined
    into one value with ", " first (RFC 9421 section 2.1)."""

    method: str
    url: str  # absolute, e.g. "https://bank.example/transfer?step=2"
    headers: Mapping[str, str] = field(default_factory=dict)

    def header(self, name: str) -> str | None:
        """The value of one header, whatever its casing; None when absent.

        Names are compared in plain ASCII, so a look-alike Unicode letter can't pass for one.
        """
        if not isinstance(self.headers, Mapping):
            raise ValueError("headers must be a mapping of names to values")
        values = [
            value
            for key, value in self.headers.items()
            if isinstance(key, str) and key.isascii() and key.lower() == name
        ]
        if len(values) > 1:
            raise ValueError(f"header {name} appears twice with different casing")
        return values[0] if values else None


def component_value(request: HttpRequest, name: str) -> str:
    """The value one covered component has in this request (RFC 9421 sections 2.1 and 2.2).

    URLs that could be read two ways are refused: user info before the host ("bank@attacker"),
    fragments, whitespace or line breaks (which Python's URL parser silently drops), non-ASCII.
    """
    url = request.url
    if not isinstance(url, str) or not url.isascii() or re.search(r"[\s#\\]", url):
        raise ValueError(f"not a plain absolute URL: {url!r}")
    parts = urlsplit(url)
    if "@" in parts.netloc:
        raise ValueError("user info in the URL is refused (RFC 9110 4.2.4)")
    scheme = parts.scheme.lower()
    if name == "@method":
        if not isinstance(request.method, str) or not _METHOD.fullmatch(request.method):
            raise ValueError(f"not an HTTP method: {request.method!r}")
        return request.method  # case-sensitive, used as it is (RFC 9421 2.2.1)
    if name == "@target-uri":
        return request.url
    if name == "@scheme":
        return scheme
    if name == "@authority":  # host in lower case, default port left out (2.2.3)
        host = parts.hostname
        if not host:
            raise ValueError("the request URL has no host")
        host = f"[{host}]" if ":" in host else host
        port = parts.port
        return host if port in (None, _DEFAULT_PORTS.get(scheme)) else f"{host}:{port}"
    if name == "@path":
        return parts.path or "/"  # an empty path is written as "/" (2.2.6)
    if name == "@query":
        return "?" + parts.query  # no query at all is written as "?" (2.2.7)
    if name.startswith("@"):
        raise ValueError(f"component {name} isn't supported")
    if name != name.lower():
        raise ValueError(f"header names are covered in lower case: {name}")
    value = request.header(name)
    if value is None:
        raise ValueError(f"the request has no {name} header to cover")
    if not isinstance(value, str):
        raise ValueError(f"header {name} is not text")
    value = value.strip(" \t")
    if "\r" in value or "\n" in value:
        raise ValueError(f"header {name} contains a line break")
    return value


def signature_base(
    request: HttpRequest, covered: tuple[str, ...], params: tuple[Param, ...]
) -> bytes:
    """The exact bytes that get signed: one line per covered component, then the parameters."""
    if len(set(covered)) != len(covered) or "@signature-params" in covered:
        raise ValueError("each component is covered at most once")
    for name, value in params:
        expected = _PARAM_TYPES.get(name)
        if expected is None:
            raise ValueError(f"unknown signature parameter: {name}")
        if isinstance(value, bool) or not isinstance(value, expected):
            raise ValueError(f"signature parameter {name} must be a {expected.__name__}")
    lines = [f"{serialize_string(name)}: {component_value(request, name)}" for name in covered]
    lines.append('"@signature-params": ' + serialize_inner_list(InnerList(covered, params)))
    return "\n".join(lines).encode("ascii")  # non-ASCII raises UnicodeEncodeError, a ValueError


def sign_request(
    request: HttpRequest,
    private_key: Ed25519PrivateKey,
    *,
    covered: tuple[str, ...] | list[str],
    created: int,
    expires: int | None = None,
    nonce: str | None = None,
    keyid: str | None = None,
    alg: str | None = "ed25519",
    tag: str | None = None,
    label: str = "sig1",
) -> dict[str, str]:
    """The Signature-Input and Signature headers to add to this request.

    keyid defaults to the key's JWK thumbprint, as Web Bot Auth requires. Times are Unix
    seconds. Parameters left as None are not sent.
    """
    if keyid is None:
        keyid = public_jwk(private_key)["kid"]
    candidates = [
        ("created", created),
        ("expires", expires),
        ("nonce", nonce),
        ("keyid", keyid),
        ("alg", alg),
        ("tag", tag),
    ]
    params = tuple((name, value) for name, value in candidates if value is not None)
    covered = tuple(covered)
    signature = private_key.sign(signature_base(request, covered, params))
    return {
        "Signature-Input": f"{check_key(label)}={serialize_inner_list(InnerList(covered, params))}",
        "Signature": f"{label}={serialize_byte_sequence(signature)}",
    }


@dataclass(frozen=True)
class SignatureCheck:
    """The result, in the agent_identity event's own words (contracts/EVENTS.md)."""

    signature: str  # "verified", "failed" or "absent"
    failure_reason: str | None = None  # "malformed", "unknown_key" or "bad_signature"
    keyid: str | None = None
    label: str | None = None
    covered: tuple[str, ...] = ()
    params: dict[str, int | str] = field(default_factory=dict)  # created, expires, nonce, tag...


def verify_request(
    request: HttpRequest,
    key_for: Callable[[str], dict[str, Any] | None],
    *,
    authority: str,
    label: str | None = None,
    also_required: tuple[str, ...] = (),
) -> SignatureCheck:
    """Check the request's signature. key_for(keyid) returns that key's public JWK, or None.

    authority is the verifier's own host, e.g. "bank.example". The request's host comes from its
    Host header, which the sender chooses, so without this an agent's genuine signature for
    another site could be replayed here and verify.

    With no label given, the request must carry exactly one signature. Anything unreadable, or a
    signature that leaves out a required component, is "malformed"; never "verified".
    REQUIRED_COMPONENTS are always required; also_required can only add to them (the
    gateway adds content-digest for requests with a body), never take them away.
    """
    try:
        signature_input = request.header("signature-input")
        signature_header = request.header("signature")
    except (AttributeError, TypeError, ValueError):
        return SignatureCheck("failed", "malformed")
    if signature_input is None and signature_header is None:
        return SignatureCheck("absent")
    try:
        inputs = parse_dictionary(signature_input)
        signatures = parse_dictionary(signature_header)
        if label is None and len(inputs) == 1:
            label = next(iter(inputs))
        entry, raw_signature = inputs.get(label), signatures.get(label)
        if not isinstance(entry, InnerList) or not isinstance(raw_signature, bytes):
            raise ValueError("no matching Signature-Input and Signature")
        params = dict(entry.params)
        keyid = params.get("keyid")
        if not isinstance(keyid, str) or not keyid:
            raise ValueError("the signature names no key")
        if params.get("alg", "ed25519") != "ed25519":
            raise ValueError("only ed25519 signatures are accepted")
        if any(name not in entry.items for name in REQUIRED_COMPONENTS + also_required):
            raise ValueError("the signature leaves out a required component")
        base = signature_base(request, entry.items, entry.params)
        meant_for_us = component_value(request, "@authority") == authority
    except (AttributeError, TypeError, ValueError):
        return SignatureCheck("failed", "malformed")
    found = dict(keyid=keyid, label=label, covered=entry.items, params=params)
    jwk = key_for(keyid)
    if jwk is None:
        return SignatureCheck("failed", "unknown_key", **found)
    if not meant_for_us or not verify(jwk, base, b64url(raw_signature)):
        return SignatureCheck("failed", "bad_signature", **found)
    return SignatureCheck("verified", **found)


# --- The body: Content-Digest (RFC 9530) ------------------------------------------------------

_DIGESTS = {"sha-256": hashlib.sha256, "sha-512": hashlib.sha512}


def content_digest(body: bytes) -> str:
    """The Content-Digest header value for a body, using SHA-256: sha-256=:<base64>:"""
    return "sha-256=" + serialize_byte_sequence(hashlib.sha256(body).digest())


def content_digest_matches(header_value: str, body: bytes) -> bool:
    """Does the body match its Content-Digest? Every digest given must be sha-256 or sha-512
    and must match; a header we can't fully check is a mismatch."""
    try:
        digests = parse_dictionary(header_value)
    except ValueError:
        return False
    if not digests:
        return False  # an empty header checks nothing, so it can't vouch for any body
    return all(
        name in _DIGESTS and digest == _DIGESTS[name](body).digest()
        for name, digest in digests.items()
    )
