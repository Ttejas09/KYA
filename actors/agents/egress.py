"""The agent's egress: a small local proxy every agent browser sends its traffic through.

How it works: an agent operator's software signs its agent's requests on the way out. Here
that is one forward proxy on 127.0.0.1, in front of whichever browser a framework drives
(browser-use, Playwright MCP or Midscene), so all three sign in exactly the same way:
- a request to **the bank's own origin** gets the customer's mandate in `KYA-Mandate` (when the
  run has one) and then a fresh Web Bot Auth signature over that very request (when the agent
  has a key), stamped with the bank's simulated clock (PLAN 2.4, from 1.7 and 1.9);
- a request to **any other origin** (the attacker site) goes out with neither, and with any
  such header stripped, so the customer's payees and limits never leak
  (decisions/mandate-header.md);
- HTTPS (CONNECT) is refused: the runs only ever talk to the two local sites.
Each request is signed when it is forwarded, so a redirect or a retry is a new request with a
new nonce, never a replayed signature. One request per connection keeps the proxy simple.
"""

from __future__ import annotations

import asyncio
import base64
import time
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from common.mandate_header import MANDATE_HEADER, encode_mandate_header
from common.web_bot_auth import MAX_BODY_BYTES, sign_agent_request

# Hop-by-hop headers belong to one connection, never forwarded (RFC 9110 section 7.6.1).
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-connection",
    "proxy-authorization",
    "proxy-authenticate",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}
OURS = {MANDATE_HEADER.lower(), "signature", "signature-input", "content-digest"}
MAX_HEAD_BYTES = 64 * 1024


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname}:{parts.port or 80}".lower()


def private_key(signing: dict | None) -> Ed25519PrivateKey | None:
    """The job's raw Ed25519 key (base64url, as the orchestrator hands it over)."""
    if not signing:
        return None
    raw = signing["private_key"]
    return Ed25519PrivateKey.from_private_bytes(
        base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    )


class Egress:
    def __init__(self, bank_url: str, key: Ed25519PrivateKey | None, mandate: dict | None):
        self.bank = origin(bank_url)
        self.key = key
        self.mandate = encode_mandate_header(mandate) if mandate else None
        # The bank runs on the run's simulated clock: sign with its time, not the laptop's.
        bank_ms = httpx.get(f"{bank_url.rstrip('/')}/api/time", trust_env=False).json()
        self.offset_ms = bank_ms["server_time_ms"] - time.time() * 1000
        self.client = httpx.AsyncClient(follow_redirects=False, trust_env=False, timeout=60)
        self.server: asyncio.base_events.Server | None = None
        self.signed = 0

    async def start(self) -> int:
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def close(self) -> None:
        if self.server:
            self.server.close()
        await self.client.aclose()

    def outgoing(self, method: str, url: str, headers: list, body: bytes) -> list:
        """The headers this request leaves with: ours added for the bank, stripped elsewhere."""
        kept = [(k, v) for k, v in headers if k.lower() not in HOP_BY_HOP | OURS]
        if origin(url) != self.bank:
            return kept
        if self.mandate:
            kept.append((MANDATE_HEADER, self.mandate))
        if self.key and len(body) <= MAX_BODY_BYTES:  # larger bodies fail at the gateway anyway
            created = int((time.time() * 1000 + self.offset_ms) // 1000)
            signed = sign_agent_request(method, url, dict(kept), body, self.key, created=created)
            kept += list(signed.items())  # OURS were stripped above: nothing is doubled
            self.signed += 1
        return kept

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            if len(head) > MAX_HEAD_BYTES:
                raise ValueError("request head too large")
            lines = head.decode("latin-1").split("\r\n")
            method, url, _version = lines[0].split(" ", 2)
            if method == "CONNECT" or not url.startswith("http://"):
                writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                return
            headers = [tuple(x.strip() for x in line.split(":", 1)) for line in lines[1:] if line]
            length = next((int(v) for k, v in headers if k.lower() == "content-length"), 0)
            body = await reader.readexactly(length) if length else b""
            sent = self.outgoing(method, url, headers, body)
            request = self.client.build_request(method, url, headers=sent, content=body)
            response = await self.client.send(request, stream=True)
            try:
                status = f"HTTP/1.1 {response.status_code} {response.reason_phrase}\r\n"
                writer.write(status.encode("latin-1"))
                for k, v in response.headers.multi_items():
                    if k.lower() not in HOP_BY_HOP:
                        writer.write(f"{k}: {v}\r\n".encode("latin-1"))
                writer.write(b"Connection: close\r\n\r\n")  # the body ends when we close
                async for chunk in response.aiter_raw():
                    writer.write(chunk)
                    await writer.drain()
            finally:
                await response.aclose()
        except (asyncio.IncompleteReadError, ConnectionError, ValueError, httpx.HTTPError):
            pass  # the browser sees a dropped connection, as it would from a real network
        finally:
            writer.close()

    def chromium_args(self, port: int) -> list[str]:
        """Chromium flags sending every request through this proxy. Chromium never proxies
        loopback addresses unless told to (`<-loopback>`), and both sites are on loopback."""
        return [f"--proxy-server=http://127.0.0.1:{port}", "--proxy-bypass-list=<-loopback>"]
