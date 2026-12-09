"""Turn a script of actions into a session log, the way each kind of actor really behaves.

Writing hundreds of events by hand is error-prone, so a golden session is written as actions:
"open the bills page, type the consumer number, pay ₹1,840". This builder turns those actions
into events that follow contracts/event.extended.schema.json.

How the three kinds of actor differ (design p.12-13), and how the builder shows it:
- People move the mouse in curved, slowing paths, type with uneven timing and the odd typo,
  and slow down on a high-value confirmation page.
- AI agents pause for seconds to think, then act instantly: dead-centre clicks with no mouse
  path ("teleport clicks") and fields filled by script, with no keystrokes.
- Scripts are fast and regular, and plain-HTTP scripts leave no browser events at all.

A fixed seed per session makes every rebuild identical.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

Event = dict[str, Any]
IST = timezone(timedelta(hours=5, minutes=30))

# Browser timing profiles, in milliseconds: (low, high) ranges.
HUMAN_KEYS = {"dwell": (70, 150), "flight": (90, 320)}
SCRIPT_KEYS = {"dwell": (1, 3), "flight": (0, 2)}


def ist(text: str) -> int:
    """'2026-11-02 19:05:00' in India time → milliseconds since 1970 (UTC)."""
    moment = datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
    return int(moment.timestamp() * 1000)


@dataclass
class SessionBuilder:
    session_id: str
    start: str  # India time, e.g. "2026-11-02 19:05:00"
    seed: int
    principal_id: str | None = None
    agent_id: str | None = None
    device: dict[str, Any] | None = None
    client: dict[str, Any] | None = None
    events: list[Event] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.clock = ist(self.start)
        self.page: str | None = None
        self.pointer = (640.0, 400.0)
        self.rng = random.Random(self.seed)

    # --- Time ---------------------------------------------------------------------------------

    def wait(self, ms: float) -> None:
        self.clock += int(ms)

    def pause(self, low_ms: float, high_ms: float) -> None:
        """A pause of uneven length: reading for a person, thinking for an AI agent."""
        self.wait(self.rng.uniform(low_ms, high_ms))

    # --- The event every method ends with -------------------------------------------------

    def _add(
        self,
        event_type: str,
        *,
        element_id: str | None = None,
        who: bool = False,
        env: bool = False,
        **details: Any,
    ) -> str:
        event_id = f"e{len(self.events) + 1:03d}"
        event: Event = {
            "session_id": self.session_id,
            "event_id": event_id,
            "timestamp_ms": self.clock,
            "event_type": event_type,
        }
        if self.page:
            event["page"] = self.page
        if element_id:
            event["element_id"] = element_id
        if who and self.principal_id:
            event["principal_id"] = self.principal_id
        if who and self.agent_id:
            event["agent_id"] = self.agent_id
        if env and self.device:
            event["device"] = self.device
        if env and self.client:
            event["client"] = self.client
        event.update(details)
        self.events.append(event)
        return event_id

    # --- Pages --------------------------------------------------------------------------------

    def open(
        self, page: str, *, referrer: str | None = None, prefill: list[Event] | None = None
    ) -> str:
        """A page loads in a browser, so the telemetry script reports it."""
        self.page = page
        details = {"referrer_origin": referrer, "prefill": prefill or []}
        return self._add("page_view", who=True, env=True, page_view=details)

    def served(self, page: str) -> str:
        """A page served to a client that runs no JavaScript: only the server sees it."""
        self.page = page
        return self._add("page_view", who=True, env=True)

    def scroll(self, dy: float) -> str:
        return self._add(
            "scroll", scroll={"dx": 0, "dy": dy, "viewport_top": max(dy, 0), "viewport_height": 800}
        )

    # --- Pointer --------------------------------------------------------------------------

    def _human_move(self, to_x: float, to_y: float) -> None:
        """A curved path that slows near the target, sampled about every 16 ms."""
        from_x, from_y = self.pointer
        steps = self.rng.randint(8, 14)
        bend = self.rng.uniform(-60, 60)
        points = []
        for step in range(1, steps + 1):
            t = step / steps
            ease = 1 - (1 - t) ** 3  # quick start, slow finish
            x = from_x + (to_x - from_x) * ease + bend * 4 * t * (1 - t)
            y = from_y + (to_y - from_y) * ease
            points.append(
                {"dt_ms": 16 * step + self.rng.randint(0, 4), "x": round(x, 1), "y": round(y, 1)}
            )
        self._add("mouse_move", mouse_move={"points": points})
        self.wait(points[-1]["dt_ms"])
        self.pointer = (to_x, to_y)

    def click(self, element_id: str, box: tuple[float, float, float, float], *, human: bool) -> str:
        """box = (x, y, width, height) of the element. People aim; programs hit the exact centre."""
        x0, y0, width, height = box
        if human:
            x = x0 + width * self.rng.uniform(0.3, 0.7)
            y = y0 + height * self.rng.uniform(0.3, 0.7)
            self._human_move(x, y)
            self.pause(60, 160)
        else:
            x, y = x0 + width / 2, y0 + height / 2  # no approach path: a "teleport" click
        target = {"x": x0, "y": y0, "width": width, "height": height}
        return self._add(
            "click",
            element_id=element_id,
            click={"x": round(x, 1), "y": round(y, 1), "button": "left", "target": target},
        )

    # --- Fields -------------------------------------------------------------------------------

    def type(
        self,
        element_id: str,
        text: str,
        *,
        traceable: bool = False,
        typos: int = 0,
        script: bool = False,
    ) -> str:
        """One keystroke event per key, TIMING ONLY (the character itself is never recorded),
        then the field's input_change. Typos add a wrong key and a backspace."""
        timing = SCRIPT_KEYS if script else HUMAN_KEYS
        typo_positions = set(self.rng.sample(range(len(text)), k=min(typos, len(text))))
        first = True
        for position in range(len(text)):
            presses = [False, True, False] if position in typo_positions else [False]
            for is_backspace in presses:  # wrong key, backspace, right key
                dwell = round(self.rng.uniform(*timing["dwell"]), 1)
                flight = None if first else round(self.rng.uniform(*timing["flight"]), 1)
                self._add(
                    "keystroke",
                    element_id=element_id,
                    keystroke={"dwell_ms": dwell, "flight_ms": flight, "backspace": is_backspace},
                )
                self.wait(dwell + (flight or 0))
                first = False
        return self._fill_event(element_id, text, "typed", traceable)

    def fill(self, element_id: str, text: str, *, how: str, traceable: bool = False) -> str:
        """A value appears without typing: how = 'programmatic', 'pasted' or 'autofill'."""
        return self._fill_event(element_id, text, how, traceable)

    def _fill_event(self, element_id: str, text: str, how: str, traceable: bool) -> str:
        # The value is kept only for payee and amount fields (contracts/EVENTS.md privacy rules).
        details = {"source": how, "length": len(text), "value": text if traceable else None}
        return self._add("input_change", element_id=element_id, input_change=details)

    def submit(self, form_id: str) -> str:
        return self._add("form_submit", element_id=form_id)

    # --- What the bank server logs ----------------------------------------------------------

    def api(
        self, method: str, path: str, status: int, duration_ms: float = 40, *, who: bool = False
    ) -> str:
        """An API request the server logged. who=True once we know whose account it is."""
        details = {"method": method, "path": path, "status": status, "duration_ms": duration_ms}
        event_id = self._add("api_call", who=who, env=True, api_call=details)
        self.wait(duration_ms)
        return event_id

    def identity(
        self, signature: str, thumbprint: str | None, failure_reason: str | None = None
    ) -> str:
        details = {
            "signature": signature,
            "key_thumbprint": thumbprint,
            "failure_reason": failure_reason,
        }
        return self._add("agent_identity", who=True, env=True, agent_identity=details)

    def content(
        self, content_id: str, source: str, text: str, identifiers: list[str], flagged: bool | None
    ) -> str:
        details = {
            "content_id": content_id,
            "source": source,
            "text": text,
            "identifiers": identifiers,
            "injection_flag": flagged,
        }
        return self._add("content_view", content_view=details)

    def bill_fetch(self, payee_id: str, amount_due: float | None) -> str:
        status = "ok" if amount_due is not None else "unavailable"
        return self._add(
            "bill_fetch",
            bill_fetch={"payee_id": payee_id, "status": status, "amount_due": amount_due},
        )

    def name_lookup(self, payee_id: str, result: str) -> str:
        return self._add("name_lookup", name_lookup={"payee_id": payee_id, "result": result})

    def pay(
        self,
        *,
        action: str,
        amount: float,
        payee_id: str,
        new_payee: bool,
        category: str | None,
        rail: str,
        payee_type: str,
        mandate: dict[str, Any] | None = None,
        element_id: str = "btn-pay",
    ) -> str:
        """The payment is submitted. The bank asks the scorer before it runs."""
        transaction = {
            "action": action,
            "amount": amount,
            "currency": "INR",
            "payee_id": payee_id,
            "new_payee": new_payee,
            "merchant_category": category,
            "rail": rail,
            "payee_type": payee_type,
        }
        details: dict[str, Any] = {"transaction": transaction}
        if mandate is not None:
            details["agent_mandate"] = mandate
        return self._add("transaction", element_id=element_id, who=True, env=True, **details)

    def outcome(self, transaction_event_id: str, decided_action: str, status: str) -> str:
        """What the bank did after the decision. The scorer never reads this event."""
        self.wait(300)
        details = {
            "transaction_event_id": transaction_event_id,
            "decided_action": decided_action,
            "status": status,
        }
        return self._add("payment_outcome", payment_outcome=details)
