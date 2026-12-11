"""The mimicry relay's levels, on CDP messages alone (no browser; pauses skipped)."""

from __future__ import annotations

import asyncio
import json
import random

import pytest

from actors.agents import mimicry


class Pipe:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, raw) -> None:
        self.sent.append(json.loads(raw))


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    async def instant(_seconds):
        return None

    monkeypatch.setattr(mimicry.asyncio, "sleep", instant)


def relay_at(level: int, seed: int = 1) -> mimicry.Relay:
    return mimicry.Relay(9222, level, random.Random(seed))


def forward(relay, message) -> tuple[list[dict], list[dict]]:
    chrome, framework = Pipe(), Pipe()
    asyncio.run(relay.forward(message, json.dumps(message), chrome, framework))
    return chrome.sent, framework.sent


TYPE = {"id": 5, "method": "Input.insertText", "params": {"text": "4500"}, "sessionId": "S1"}
PRESS = {
    "id": 6,
    "method": "Input.dispatchMouseEvent",
    "params": {"type": "mousePressed", "x": 400, "y": 300, "button": "left", "clickCount": 1},
    "sessionId": "S1",
}


def test_level_0_passes_every_message_through_untouched():
    relay = relay_at(0)
    for message in (TYPE, PRESS):
        assert forward(relay, message) == ([message], [])


def test_level_1_types_key_by_key_and_answers_the_framework_s_own_command():
    to_chrome, to_framework = forward(relay_at(1), TYPE)
    keys = [m["params"] for m in to_chrome]
    assert [k["key"] for k in keys if k["type"] == "keyDown"] == list("4500")
    assert all(m["id"] >= mimicry.OWN_IDS and m["sessionId"] == "S1" for m in to_chrome)
    assert to_framework == [{"id": 5, "result": {}, "sessionId": "S1"}]


def test_level_2_curves_the_pointer_to_a_click_before_pressing():
    relay = relay_at(2)
    relay.mouse["S1"] = (10.0, 10.0)
    to_chrome, _ = forward(relay, PRESS)
    moves = [m["params"] for m in to_chrome[:-1]]
    assert len(moves) >= 8 and {m["type"] for m in moves} == {"mouseMoved"}
    assert (moves[-1]["x"], moves[-1]["y"]) == (400, 300)
    straight = [abs((m["y"] - 10) - (m["x"] - 10) * 290 / 390) for m in moves]
    assert max(straight) > 2  # a curve, not the straight line a script draws
    assert to_chrome[-1] == PRESS


def test_level_3_slips_on_some_keys_and_deletes_the_slip():
    relay = relay_at(3, seed=4)
    to_chrome, _ = forward(relay, {**TYPE, "params": {"text": "the quick brown fox " * 5}})
    keys = [
        m["params"]["key"] for m in to_chrome if m["params"]["type"] in ("keyDown", "rawKeyDown")
    ]
    assert "Backspace" in keys
    typed: list[str] = []
    for key in keys:  # replaying the keys gives exactly the text asked for
        typed = typed[:-1] if key == "Backspace" else [*typed, key]
    assert "".join(typed) == "the quick brown fox " * 5


def test_only_levels_0_to_3_exist():
    with pytest.raises(ValueError):
        relay_at(4)
