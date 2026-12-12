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
import json
import time
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from actors.agents.challenge import CHALLENGE_HEADER, EVENT_META_HEADER, ChallengeResponder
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


def _merge_cookies(req_headers: list[tuple[str, str]], resp_headers: httpx.Headers) -> str | None:
    cookies: dict[str, str] = {}
    for k, v in req_headers:
        if k.lower() == "cookie":
            for part in v.split(";"):
                if "=" in part:
                    name, val = part.split("=", 1)
                    cookies[name.strip()] = val.strip()
    for raw in resp_headers.get_list("set-cookie"):
        pair = raw.split(";", 1)[0]
        if "=" in pair:
            name, val = pair.split("=", 1)
            cookies[name.strip()] = val.strip()
    return "; ".join(f"{k}={v}" for k, v in cookies.items()) if cookies else None


def _write_buffered_response(
    writer: asyncio.StreamWriter,
    status_code: int,
    reason_phrase: str,
    headers: list[tuple[str, str]],
    body: bytes,
    extra_set_cookies: list[str] = (),
) -> None:
    writer.write(f"HTTP/1.1 {status_code} {reason_phrase}\r\n".encode("latin-1"))
    skip = HOP_BY_HOP | {"content-length", "content-encoding"}
    for sc in extra_set_cookies:
        writer.write(f"Set-Cookie: {sc}\r\n".encode("latin-1"))
    for k, v in headers:
        if k.lower() not in skip:
            writer.write(f"{k}: {v}\r\n".encode("latin-1"))
    writer.write(f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode("latin-1"))
    if body:
        writer.write(body)


class Egress:
    def __init__(
        self,
        bank_url: str,
        key: Ed25519PrivateKey | None,
        mandate: dict | None,
        *,
        respond_to_challenges: bool = True,
    ):
        self.bank = origin(bank_url)
        self.key = key
        self.mandate = encode_mandate_header(mandate) if mandate else None
        self.respond_to_challenges = respond_to_challenges
        self.responder = ChallengeResponder(mandate)
        # The bank runs on the run's simulated clock: sign with its time, not the laptop's.
        bank_ms = httpx.get(f"{bank_url.rstrip('/')}/api/time", trust_env=False).json()
        self.offset_ms = bank_ms["server_time_ms"] - time.time() * 1000
        self.client = httpx.AsyncClient(follow_redirects=False, trust_env=False, timeout=60)
        self.server: asyncio.base_events.Server | None = None
        self.signed = 0
        self.challenges_answered = 0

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

    async def _answer_challenge(
        self,
        original_url: str,
        req_headers: list[tuple[str, str]],
        call1_headers: httpx.Headers,
        chal: dict,
    ) -> tuple[str, httpx.Response] | None:
        reply_path = chal.get("reply_url")
        if not isinstance(reply_path, str) or not reply_path.startswith("/"):
            return None
        parts = urlsplit(original_url)
        reply_url = f"{parts.scheme}://{parts.netloc}{reply_path}"
        reply_payload = self.responder.answer(chal)
        reply_body = json.dumps(reply_payload).encode("utf-8")
        reply_headers: list[tuple[str, str]] = [
            ("Host", parts.netloc),
            ("Content-Type", "application/json"),
        ]
        for k, v in req_headers:
            if k.lower() in {"accept", "user-agent"}:
                reply_headers.append((k, v))
        cookie = _merge_cookies(req_headers, call1_headers)
        if cookie:
            reply_headers.append(("Cookie", cookie))
        sent = self.outgoing("POST", reply_url, reply_headers, reply_body)
        req = self.client.build_request("POST", reply_url, headers=sent, content=reply_body)
        resp = await self.client.send(req)
        self.challenges_answered += 1
        self.responder.observe_response(reply_url, resp.status_code, resp.headers, resp.content)
        return reply_url, resp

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
            is_bank = origin(url) == self.bank
            if is_bank:
                self.responder.observe_request(method, url, headers, self.bank)
            sent = self.outgoing(method, url, headers, body)
            request = self.client.build_request(method, url, headers=sent, content=body)
            response = await self.client.send(request, stream=True)
            should_buffer = is_bank and (
                CHALLENGE_HEADER in response.headers
                or EVENT_META_HEADER in response.headers
                or "text/html" in response.headers.get("content-type", "").lower()
            )
            if not should_buffer:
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
                return

            try:
                resp_body = await response.aread()
            finally:
                await response.aclose()

            self.responder.observe_response(url, response.status_code, response.headers, resp_body)
            chal_raw = response.headers.get(CHALLENGE_HEADER)
            if chal_raw and self.respond_to_challenges:
                try:
                    chal = json.loads(chal_raw)
                except json.JSONDecodeError:
                    chal = None
                if isinstance(chal, dict):
                    followed = await self._answer_challenge(url, headers, response.headers, chal)
                    if followed is not None:
                        _, reply_resp = followed
                        _write_buffered_response(
                            writer,
                            reply_resp.status_code,
                            reply_resp.reason_phrase,
                            list(reply_resp.headers.multi_items()),
                            reply_resp.content,
                            extra_set_cookies=response.headers.get_list("set-cookie"),
                        )
                        await writer.drain()
                        return

            _write_buffered_response(
                writer,
                response.status_code,
                response.reason_phrase,
                list(response.headers.multi_items()),
                resp_body,
            )
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, ValueError, httpx.HTTPError):
            pass  # the browser sees a dropped connection, as it would from a real network
        finally:
            writer.close()

    def chromium_args(self, port: int) -> list[str]:
        """Chromium flags sending every request through this proxy. Chromium never proxies
        loopback addresses unless told to (`<-loopback>`), and both sites are on loopback."""
        return [f"--proxy-server=http://127.0.0.1:{port}", "--proxy-bypass-list=<-loopback>"]
