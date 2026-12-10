"""The request exactly as the bank received it, in the form the signature check reads (PLAN 1.9).

A signature covers the bytes the agent sent, so the gateway must rebuild them faithfully:
- the path comes from the raw bytes (ASGI scope "raw_path"). Starlette's request.url.path is
  decoded, so "/payees%2Fx" would become "/payees/x" and a genuine signature would fail;
- the query comes from the raw query string, for the same reason;
- a header that arrives several times is joined into one value with ", " (RFC 9421 section
  2.1), and every name is lower-cased, so no casing trick can hide a second copy;
- bytes are read as Latin-1, which never fails; anything that isn't ASCII is then refused as
  malformed by the signature check itself, rather than crashing here;
- the Host header must be a plain host[:port], and the raw path must start with "/". The URL is
  built as scheme://Host + path, so a Host holding "/", "?" or "#" ("testserver/static/?")
  would move part of it into the path the signature sees, while the bank routes the real path
  (found by the 1.9 review). Anything else is treated as having no host: malformed.

The bank's own host names (bank_authorities) come from the socket the request arrived on,
which the sender can't choose. The Host header can be anything the sender likes, so it is never
trusted to say who the request was meant for.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from common.http_signatures import HttpRequest
from common.mandate_header import MANDATE_HEADER

_SIGNALS = ("signature", "signature-input", MANDATE_HEADER.lower())
_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})
_DEFAULT_PORTS = {"http": 80, "https": 443}
# A plain host[:port]: a name or IPv4 address, or an IPv6 address in brackets, then a port.
_PLAIN_HOST = re.compile(r"(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(?::[0-9]{1,5})?")


def received_request(
    method: str,
    scheme: str,
    raw_headers: Iterable[tuple[bytes, bytes]],
    raw_path: bytes,
    query: bytes,
) -> HttpRequest:
    """The request as received: headers joined per name, the URL from the raw path and query."""
    joined: dict[str, list[str]] = {}
    for name, value in raw_headers:
        joined.setdefault(name.decode("latin-1").lower(), []).append(value.decode("latin-1"))
    headers = {name: ", ".join(values) for name, values in joined.items()}
    host = headers.get("host", "")
    path = raw_path.decode("latin-1")
    if not _PLAIN_HOST.fullmatch(host) or not path.startswith("/"):
        host = ""  # no usable host: the signature check finds none and says malformed
    url = f"{scheme}://{host}{path}"
    if query:
        url += "?" + query.decode("latin-1")
    return HttpRequest(method, url, headers)


def is_agent_request(request: HttpRequest) -> bool:
    """Does the request carry anything only an agent sends: a signature, or a mandate?

    These get an agent_identity event (contracts/EVENTS.md: "on every agent request"). A plain
    request from a person's browser or a script carries neither, and gets none.
    """
    return any(name in request.headers for name in _SIGNALS)


def bank_authorities(server: Sequence[object] | None, scheme: str) -> frozenset[str]:
    """The bank's own host names, as a signature's @authority writes them (lower case, default
    port left out). On a loopback socket, every loopback spelling counts: an agent may connect
    to "localhost:8000" or "127.0.0.1:8000", and both are this bank."""
    if not server or len(server) < 2:
        return frozenset()
    host, port = str(server[0]).lower(), server[1]
    if host.startswith("::ffff:") and "." in host:
        host = host.removeprefix("::ffff:")  # an IPv4 client on a dual-stack socket
    hosts = {"127.0.0.1", "localhost", "[::1]"} if host in _LOOPBACK else {host}
    hosts = {f"[{h}]" if ":" in h and not h.startswith("[") else h for h in hosts}
    if port in (None, _DEFAULT_PORTS.get(scheme)):
        return frozenset(hosts)
    return frozenset(f"{h}:{port}" for h in hosts)
