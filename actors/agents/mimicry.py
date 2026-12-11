"""Mimicry levels 0-3 (design p.13: "curved paths, human-like pauses, typos"; PLAN 4.1).

How it works: every framework drives Chromium over the DevTools protocol (CDP): browser-use
directly, Playwright MCP and Midscene through Playwright. This relay sits between the framework
and Chromium, on the one channel all three share, and passes every message through. At level 1
and above it reshapes only the framework's own input commands, the moment they are sent:
- level 0: nothing changes; the framework acts exactly as it ships;
- level 1: human pauses: a reading pause on each new page, a reaction pause before each click, a
  press that lasts, and text typed key by key at a person's pace instead of inserted at once;
- level 2: level 1 plus curved mouse paths: each jump becomes an eased, jittered curve;
- level 3: level 2 plus slips: a neighbouring key typed and corrected with Backspace now and
  then, hesitations mid-word, and overshooting a far target before settling on it.
The page sees only real browser input events. Pace varies by run (a seeded "persona"), so two
runs of one job differ the way two sittings of one person would. Level 3 is test-only (p.26).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import math
import random

import httpx
import websockets
from websockets.datastructures import Headers
from websockets.http11 import Response

LEVELS = {
    0: "as the framework ships",
    1: "human pauses and key-by-key typing",
    2: "level 1 plus curved mouse paths",
    3: "level 2 plus corrected typos, hesitations and overshoot",
}
# the key beside each one on a QWERTY keyboard: a slip of the finger
NEIGHBOURS = dict(
    zip(
        "qwertyuiopasdfghjklzxcvbnm1234567890",
        "wertyuioposdfghjklkxcvbnmn2345678909",
        strict=True,
    )
)
OWN_IDS = 1_000_000_000  # ids of the moves and keys we add; their replies never reach the framework


class Relay:
    def __init__(self, chrome_port: int, level: int, rng: random.Random):
        if level not in LEVELS:
            raise ValueError(f"mimicry level must be one of {sorted(LEVELS)}")
        self.chrome, self.level, self.rng = chrome_port, level, rng
        self.speed = rng.uniform(0.8, 1.3)  # this run's persona: a slower or quicker person
        self.next_id, self.ours = OWN_IDS, set()
        self.mouse: dict[str | None, tuple[float, float]] = {}
        self.new_page: dict[str | None, bool] = {}
        self.port = 0

    async def start(self) -> int:
        server = await websockets.serve(
            self.connect, "127.0.0.1", 0, process_request=self.discovery, max_size=None
        )
        self.port = next(iter(server.sockets)).getsockname()[1]
        return self.port

    async def discovery(self, _connection, request):
        """Chromium's /json endpoints, with its address swapped for ours so frameworks come back
        through the relay; anything else goes on to the WebSocket handshake."""
        if not request.path.startswith("/json"):
            return None
        async with httpx.AsyncClient(trust_env=False) as client:
            answer = await client.get(f"http://127.0.0.1:{self.chrome}{request.path}")
        body = answer.text.replace(f"127.0.0.1:{self.chrome}", f"127.0.0.1:{self.port}")
        body = body.replace(f"localhost:{self.chrome}", f"127.0.0.1:{self.port}").encode()
        headers = Headers({"Content-Type": "application/json", "Content-Length": str(len(body))})
        return Response(answer.status_code, "OK", headers, body)

    async def connect(self, framework) -> None:
        target = f"ws://127.0.0.1:{self.chrome}{framework.request.path}"
        async with websockets.connect(target, max_size=None) as chrome:

            async def to_framework():
                async for raw in chrome:
                    message = json.loads(raw)
                    if message.get("id") in self.ours:
                        self.ours.discard(message["id"])
                        continue
                    if message.get("method") == "Page.frameNavigated":
                        if not message["params"]["frame"].get("parentId"):
                            self.new_page[message.get("sessionId")] = True
                    await framework.send(raw)

            async def to_chrome():
                async for raw in framework:
                    await self.forward(json.loads(raw), raw, chrome, framework)

            tasks = [asyncio.create_task(to_framework()), asyncio.create_task(to_chrome())]
            with contextlib.suppress(websockets.ConnectionClosed):
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in tasks:
                task.cancel()

    # --- the human touch ---------------------------------------------------------------------
    async def pause(self, low: float, high: float) -> None:
        """A wait drawn log-normally between low and high seconds, scaled by the persona."""
        middle, spread = math.sqrt(low * high), math.log(high / low) / 4
        await asyncio.sleep(
            min(high, max(low, self.rng.lognormvariate(math.log(middle), spread))) * self.speed
        )

    async def send_own(self, chrome, method: str, params: dict, session: str | None) -> None:
        self.next_id += 1
        self.ours.add(self.next_id)
        message = {"id": self.next_id, "method": method, "params": params}
        if session:
            message["sessionId"] = session
        await chrome.send(json.dumps(message))

    async def forward(self, message: dict, raw, chrome, framework) -> None:
        method, params, session = (
            message.get("method"),
            message.get("params", {}),
            message.get("sessionId"),
        )
        if self.level == 0 or not method or not method.startswith("Input."):
            await chrome.send(raw)
            return
        if method == "Input.dispatchMouseEvent":
            kind = params.get("type")
            if kind in ("mouseMoved", "mousePressed") and self.level >= 2:
                await self.glide(chrome, session, params["x"], params["y"])
            if kind == "mousePressed":
                if self.new_page.pop(session, False):
                    await self.pause(0.8, 3.0)  # reading the page before acting on it
                await self.pause(0.12, 0.45)
            elif kind == "mouseReleased":
                await self.pause(0.05, 0.14)
            if "x" in params:
                self.mouse[session] = (params["x"], params["y"])
            await chrome.send(raw)
        elif method == "Input.insertText":  # text arriving at once becomes keystrokes
            for char in params.get("text", ""):
                await self.keystroke(chrome, session, char)
            reply = {
                "id": message["id"],
                "result": {},
                **({"sessionId": session} if session else {}),
            }
            await framework.send(json.dumps(reply))
        elif method == "Input.dispatchKeyEvent" and params.get("type") in ("keyDown", "rawKeyDown"):
            if self.new_page.pop(session, False):
                await self.pause(0.8, 3.0)
            text = params.get("text", "")
            await self.slip(chrome, session, text)
            await self.pause(0.08, 0.35)
            await chrome.send(raw)
        else:
            await chrome.send(raw)

    async def keystroke(self, chrome, session: str | None, char: str) -> None:
        await self.slip(chrome, session, char)
        await self.pause(0.08, 0.35)
        await self.key(chrome, session, char)

    async def key(self, chrome, session, char: str) -> None:
        down = {"type": "keyDown", "key": char, "text": char, "unmodifiedText": char}
        if char.isascii() and char.isalnum():
            down["code"] = f"Digit{char}" if char.isdigit() else f"Key{char.upper()}"
            down["windowsVirtualKeyCode"] = ord(char.upper())
        await self.send_own(chrome, "Input.dispatchKeyEvent", down, session)
        up = {k: v for k, v in down.items() if k not in ("text", "unmodifiedText")}
        await self.send_own(chrome, "Input.dispatchKeyEvent", {**up, "type": "keyUp"}, session)

    async def slip(self, chrome, session, char: str) -> None:
        """Level 3: now and then a neighbouring key first, noticed and deleted; or a hesitation."""
        if self.level < 3 or len(char) != 1:
            return
        if char.lower() in NEIGHBOURS and self.rng.random() < 0.04:
            await self.pause(0.08, 0.3)
            await self.key(chrome, session, NEIGHBOURS[char.lower()])
            await self.pause(0.25, 0.9)  # noticing the slip
            backspace = {"key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8}
            for kind in ("rawKeyDown", "keyUp"):
                await self.send_own(
                    chrome, "Input.dispatchKeyEvent", {**backspace, "type": kind}, session
                )
        elif self.rng.random() < 0.03:
            await self.pause(0.6, 2.0)

    async def glide(self, chrome, session, x: float, y: float) -> None:
        """Move along an eased Bezier curve from where the pointer is to (x, y)."""
        x0, y0 = self.mouse.get(session, (self.rng.uniform(100, 600), self.rng.uniform(100, 400)))
        distance = math.hypot(x - x0, y - y0)
        if distance < 3:
            return
        if self.level >= 3 and distance > 300:  # overshoot a far target, then settle
            far = 1 + self.rng.uniform(0.03, 0.08)
            await self.curve(chrome, session, x0, y0, x0 + (x - x0) * far, y0 + (y - y0) * far)
            x0, y0 = x0 + (x - x0) * far, y0 + (y - y0) * far
        await self.curve(chrome, session, x0, y0, x, y)

    async def curve(self, chrome, session, x0, y0, x1, y1) -> None:
        distance = math.hypot(x1 - x0, y1 - y0)
        bend = self.rng.uniform(-0.3, 0.3) * distance
        nx, ny = (-(y1 - y0) / max(distance, 1), (x1 - x0) / max(distance, 1))
        c1 = (x0 + (x1 - x0) * 0.3 + nx * bend, y0 + (y1 - y0) * 0.3 + ny * bend)
        c2 = (x0 + (x1 - x0) * 0.7 + nx * bend * 0.5, y0 + (y1 - y0) * 0.7 + ny * bend * 0.5)
        steps = max(8, min(60, int(distance / 12)))
        duration = (0.25 + 0.12 * math.log2(1 + distance / 20)) * self.speed  # Fitts-like
        for i in range(1, steps + 1):
            t = i / steps
            t = t * t * (3 - 2 * t)  # ease in and out
            px = (
                (1 - t) ** 3 * x0
                + 3 * (1 - t) ** 2 * t * c1[0]
                + 3 * (1 - t) * t * t * c2[0]
                + t**3 * x1
            )
            py = (
                (1 - t) ** 3 * y0
                + 3 * (1 - t) ** 2 * t * c1[1]
                + 3 * (1 - t) * t * t * c2[1]
                + t**3 * y1
            )
            if i < steps:
                px, py = px + self.rng.uniform(-1, 1), py + self.rng.uniform(-1, 1)
            await self.send_own(
                chrome,
                "Input.dispatchMouseEvent",
                {"type": "mouseMoved", "x": px, "y": py},
                session,
            )
            await asyncio.sleep(duration / steps)
        self.mouse[session] = (x1, y1)
