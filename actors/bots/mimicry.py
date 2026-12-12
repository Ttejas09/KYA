"""Synchronous browser mimicry driver for scripted bots (PLAN 4.1, design p.13).

Mirrors `actors/agents/mimicry.py` levels 0-3 over Chrome DevTools Protocol (CDP) `Input.*`
commands so Playwright (`context.new_cdp_session(page).send`) and Selenium
(`driver.execute_cdp_cmd`) produce authentic pointer paths, pauses, typing cadence, and typos:
- level 0: native bot calls (no mimicry);
- level 1: page-reading pauses, reaction pauses before clicks, and key-by-key typing;
- level 2: level 1 plus eased, jittered Bezier pointer paths;
- level 3: level 2 plus corrected QWERTY slips (Backspace), hesitations, and far overshoots.
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable
from typing import Any

from actors.agents.mimicry import LEVELS, NEIGHBOURS

CdpSender = Callable[[str, dict[str, Any]], Any]


class BotMimicry:
    """Emit human-like CDP pointer moves, clicks, and keystrokes at mimicry levels 1-3."""

    def __init__(
        self,
        send_cdp: CdpSender,
        level: int,
        rng: random.Random,
        *,
        delay_scale: float = 1.0,
    ) -> None:
        if level not in LEVELS:
            raise ValueError(f"mimicry level must be one of {sorted(LEVELS)}")
        self.send_cdp = send_cdp
        self.level = level
        self.rng = rng
        self.speed = rng.uniform(0.8, 1.3)
        self.delay_scale = max(0.0, delay_scale)
        self.mouse: tuple[float, float] | None = None
        self.new_page = True
        self._last_url: str | None = None

    def note_url(self, url: str) -> None:
        """Mark page navigation so the next action waits a reading pause."""
        if url != self._last_url:
            self._last_url = url
            self.new_page = True

    def pause(self, low: float, high: float) -> None:
        """Sleep a log-normal human interval scaled by persona and caller test scale."""
        if self.delay_scale == 0.0:
            return
        middle = math.sqrt(low * high)
        spread = math.log(high / low) / 4
        drawn = min(high, max(low, self.rng.lognormvariate(math.log(middle), spread)))
        time.sleep(drawn * self.speed * self.delay_scale)

    def _target_point(self, x: float, y: float, width: float, height: float) -> tuple[float, float]:
        w = max(4.0, width)
        h = max(4.0, height)
        return (x + w * self.rng.uniform(0.32, 0.68), y + h * self.rng.uniform(0.32, 0.68))

    def _curve(self, x0: float, y0: float, x1: float, y1: float) -> None:
        distance = math.hypot(x1 - x0, y1 - y0)
        bend = self.rng.uniform(-0.3, 0.3) * distance
        nx, ny = (-(y1 - y0) / max(distance, 1.0), (x1 - x0) / max(distance, 1.0))
        c1 = (x0 + (x1 - x0) * 0.3 + nx * bend, y0 + (y1 - y0) * 0.3 + ny * bend)
        c2 = (x0 + (x1 - x0) * 0.7 + nx * bend * 0.5, y0 + (y1 - y0) * 0.7 + ny * bend * 0.5)
        steps = max(8, min(60, int(distance / 12)))
        duration = (0.25 + 0.12 * math.log2(1.0 + distance / 20.0)) * self.speed * self.delay_scale
        for i in range(1, steps + 1):
            t = i / steps
            t = t * t * (3.0 - 2.0 * t)
            px = (
                (1.0 - t) ** 3 * x0
                + 3.0 * (1.0 - t) ** 2 * t * c1[0]
                + 3.0 * (1.0 - t) * t * t * c2[0]
                + t**3 * x1
            )
            py = (
                (1.0 - t) ** 3 * y0
                + 3.0 * (1.0 - t) ** 2 * t * c1[1]
                + 3.0 * (1.0 - t) * t * t * c2[1]
                + t**3 * y1
            )
            if i < steps:
                px += self.rng.uniform(-1.0, 1.0)
                py += self.rng.uniform(-1.0, 1.0)
            self.send_cdp("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": px, "y": py})
            if duration > 0:
                time.sleep(duration / steps)
        self.mouse = (x1, y1)

    def move_to(self, x: float, y: float) -> None:
        """Move pointer smoothly at mimicry level >= 2, jumping at level 1."""
        if self.level < 2:
            self.send_cdp("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
            self.mouse = (x, y)
            return
        if self.mouse is None:
            x0, y0 = self.rng.uniform(100.0, 600.0), self.rng.uniform(100.0, 400.0)
        else:
            x0, y0 = self.mouse
        distance = math.hypot(x - x0, y - y0)
        if distance < 3.0:
            self.mouse = (x, y)
            return
        if self.level >= 3 and distance > 300.0:
            far = 1.0 + self.rng.uniform(0.03, 0.08)
            ox, oy = x0 + (x - x0) * far, y0 + (y - y0) * far
            self._curve(x0, y0, ox, oy)
            x0, y0 = ox, oy
        self._curve(x0, y0, x, y)

    def click_box(self, x: float, y: float, width: float, height: float) -> None:
        """Point and click inside an element's viewport bounding box."""
        if self.new_page:
            self.new_page = False
            self.pause(0.8, 3.0)
        tx, ty = self._target_point(x, y, width, height)
        self.move_to(tx, ty)
        self.pause(0.12, 0.45)
        for kind in ("mousePressed", "mouseReleased"):
            self.send_cdp(
                "Input.dispatchMouseEvent",
                {"type": kind, "x": tx, "y": ty, "button": "left", "clickCount": 1},
            )
            if kind == "mousePressed":
                self.pause(0.05, 0.14)
        self.mouse = (tx, ty)

    def _press_key(self, char: str) -> None:
        down: dict[str, Any] = {
            "type": "keyDown",
            "key": char,
            "text": char,
            "unmodifiedText": char,
        }
        if char.isascii() and char.isalnum():
            down["code"] = f"Digit{char}" if char.isdigit() else f"Key{char.upper()}"
            down["windowsVirtualKeyCode"] = ord(char.upper())
        self.send_cdp("Input.dispatchKeyEvent", down)
        self.pause(0.04, 0.11)
        up = {k: v for k, v in down.items() if k not in ("text", "unmodifiedText")}
        self.send_cdp("Input.dispatchKeyEvent", {**up, "type": "keyUp"})

    def _press_backspace(self) -> None:
        bp = {"key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8}
        self.send_cdp("Input.dispatchKeyEvent", {"type": "keyDown", **bp})
        self.pause(0.04, 0.10)
        self.send_cdp("Input.dispatchKeyEvent", {"type": "keyUp", **bp})

    def type_text(self, text: str) -> None:
        """Type text character by character with human cadence and level-3 typos/hesitations."""
        for char in text:
            if self.level >= 3 and len(char) == 1:
                if char.lower() in NEIGHBOURS and self.rng.random() < 0.04:
                    self.pause(0.08, 0.30)
                    self._press_key(NEIGHBOURS[char.lower()])
                    self.pause(0.25, 0.90)
                    self._press_backspace()
                elif self.rng.random() < 0.03:
                    self.pause(0.60, 2.00)
            self.pause(0.08, 0.35)
            self._press_key(char)
        self.new_page = False

    def fill_box(self, x: float, y: float, width: float, height: float, text: str) -> None:
        """Click an input box and type `text` at the current mimicry level."""
        self.click_box(x, y, width, height)
        if text:
            self.type_text(text)
