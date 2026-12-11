"""The actor lane's base features: who is driving, read from the brief's six event types only.

Design p.12-13, "passive signals on base-schema logs". How it works:
1. The log is first cut down to the base schema (the brief's page_view, click, keystroke,
   form_submit, api_call and transaction, with only their base fields), so these features come
   out the same whether the bank logged the extended schema or only the base one. Model A
   (PLAN 2.8) is trained on these alone; model B adds the extended features (PLAN 3.2).
2. Each group of features is a plain function of the events, in time order:
   - **timing**: how the gaps between events spread, their entropy, and the burst-then-pause
     rhythm of observe, think, act (people pause before they click; scripts don't);
   - **forms**: keystrokes per field, time per keystroke, forms sent with no typing at all;
   - **navigation**: pages reached with no click (a typed or scripted URL), the same page again,
     API calls and how regular they are, forms sent twice (retries);
   - **environment**: what the browser declared: the automation flag, a headless user agent, a
     default automation window size, a window exactly the size of the screen, a timezone or
     language that isn't India's;
   - **stake-blindness**: time spent on the payment page before paying, against the amount and
     against the time spent on other pages (people slow down when the stakes rise).
3. A feature the log can't support is **None, never 0** (invariant 3): a visit with no typing
   has no typing speed, rather than a speed of zero. The model (LightGBM) reads None as missing.

**Behavioural only (invariant 7).** Nothing here reads who the actor claims to be or which
account it is in: no agent id, mandate, signature check, device or network hash, customer,
session or payee id. A test checks that changing any of them changes no feature, and that this
file never names them.
"""

from __future__ import annotations

import math
import statistics
from typing import Any

from common.contracts import SCHEMA_FILES, event_types, load_schema

BASE_TYPES = frozenset(event_types("base"))
BASE_FIELDS = frozenset(load_schema(SCHEMA_FILES["base"])["properties"])
# Only these base fields are read (and a payment's amount), so identity fields can't reach a
# feature by accident.
READ_FIELDS = ("event_type", "timestamp_ms", "page", "element_id", "device", "client")
INDIA_TIMEZONES = frozenset({"Asia/Kolkata", "Asia/Calcutta"})
# Window sizes automation tools open by default (Selenium and Puppeteer 800x600, Playwright
# 1280x720) and a common headless default (1024x768). Real people's windows rarely match exactly.
DEFAULT_VIEWPORTS = frozenset({(800, 600), (1280, 720), (1024, 768)})
SHORT_GAP_MS = 150  # quicker than a person reacts to anything new on the screen
LONG_PAUSE_MS = 1_500  # long enough to read and decide
THINK_MS = 800  # a pause before a click: looking for the button
JUMP_WINDOW_MS = 5_000  # a page reached this soon after a click or form was reached through it
RETRY_WINDOW_MS = 10_000  # the same form sent again this soon: a retry
GAP_BINS_MS = (50, 150, 400, 1_000, 2_500, 6_000, 15_000)  # roughly doubling, for the entropy

BASE_FEATURES = (
    # timing
    "events",
    "duration_s",
    "gap_median_ms",
    "gap_cv",
    "gap_entropy_bits",
    "short_gap_share",
    "long_pause_share",
    "think_before_click_share",
    # forms
    "keystrokes",
    "keystrokes_per_field",
    "ms_per_keystroke",
    "keystroke_gap_cv",
    "field_fill_ms",
    "submit_without_typing_share",
    # navigation
    "page_views",
    "distinct_page_share",
    "direct_jump_share",
    "same_page_again_share",
    "api_calls_per_min",
    "api_gap_cv",
    "resubmit_share",
    # environment
    "automation_flag",
    "headless_user_agent",
    "default_viewport",
    "viewport_fills_screen",
    "timezone_not_india",
    "language_not_india",
    "touch_input",
    # stake-blindness
    "pay_page_dwell_ms",
    "log10_amount",
    "pay_dwell_vs_other_pages",
)


def base_features(log: list[dict[str, Any]]) -> dict[str, float | None]:
    """Every feature in BASE_FEATURES for one visit's events (up to the decision point)."""
    events = base_events(log)
    out: dict[str, float | None] = {}
    out.update(timing(events))
    out.update(forms(events))
    out.update(navigation(events))
    out.update(environment(events))
    out.update(stake(events))
    return {name: out[name] for name in BASE_FEATURES}


def feature_vector(features: dict[str, float | None]) -> list[float]:
    """The features in BASE_FEATURES order, with NaN for missing (how LightGBM reads it)."""
    return [math.nan if features[name] is None else float(features[name]) for name in BASE_FEATURES]


def base_events(log: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The base-schema events, in time order, keeping only the fields features may read: for a
    payment, only its amount (never its payee or the mandate it carries)."""
    kept = []
    for e in log:
        if e.get("event_type") not in BASE_TYPES:
            continue
        slim = {f: e[f] for f in READ_FIELDS if f in e and f in BASE_FIELDS}
        if e["event_type"] == "transaction":
            slim["amount"] = (e.get("transaction") or {}).get("amount")
        kept.append(slim)
    return sorted(kept, key=lambda e: e["timestamp_ms"])


# --- timing ------------------------------------------------------------------------------------
def timing(events: list[dict[str, Any]]) -> dict[str, float | None]:
    times = [e["timestamp_ms"] for e in events]
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    clicks = [n for n, e in enumerate(events) if e["event_type"] == "click" and n > 0]
    return {
        "events": float(len(events)),
        "duration_s": (times[-1] - times[0]) / 1000 if times else None,
        "gap_median_ms": float(statistics.median(gaps)) if gaps else None,
        "gap_cv": cv(gaps),
        "gap_entropy_bits": entropy(gaps),
        "short_gap_share": share(g < SHORT_GAP_MS for g in gaps),
        "long_pause_share": share(g >= LONG_PAUSE_MS for g in gaps),
        "think_before_click_share": share(
            events[n]["timestamp_ms"] - events[n - 1]["timestamp_ms"] >= THINK_MS for n in clicks
        ),
    }


# --- forms -------------------------------------------------------------------------------------
def forms(events: list[dict[str, Any]]) -> dict[str, float | None]:
    fields: dict[tuple[Any, Any], list[int]] = {}  # (page, field) -> its keystroke times
    for e in events:
        if e["event_type"] == "keystroke":
            fields.setdefault((e.get("page"), e.get("element_id")), []).append(e["timestamp_ms"])
    typed = [t for t in fields.values() if len(t) >= 2]
    per_key = [(t[-1] - t[0]) / (len(t) - 1) for t in typed]
    inner_gaps = [b - a for t in typed for a, b in zip(t, t[1:], strict=False)]
    keystrokes = sum(len(t) for t in fields.values())
    return {
        "keystrokes": float(keystrokes),
        "keystrokes_per_field": keystrokes / len(fields) if fields else None,
        "ms_per_keystroke": float(statistics.median(per_key)) if per_key else None,
        "keystroke_gap_cv": cv(inner_gaps),
        "field_fill_ms": float(statistics.median(t[-1] - t[0] for t in typed)) if typed else None,
        "submit_without_typing_share": share(no_typing_before(events)),
    }


def no_typing_before(events: list[dict[str, Any]]) -> list[bool]:
    """For each form sent: was nothing typed on its page since the page was shown?"""
    out, typed_here = [], False
    for e in events:
        if e["event_type"] == "page_view":
            typed_here = False
        elif e["event_type"] == "keystroke":
            typed_here = True
        elif e["event_type"] == "form_submit":
            out.append(not typed_here)
    return out


# --- navigation --------------------------------------------------------------------------------
def navigation(events: list[dict[str, Any]]) -> dict[str, float | None]:
    views = [e for e in events if e["event_type"] == "page_view"]
    pages = [v.get("page") for v in views]
    acts = [e["timestamp_ms"] for e in events if e["event_type"] in ("click", "form_submit")]
    later_views = views[1:]
    apis = [e["timestamp_ms"] for e in events if e["event_type"] == "api_call"]
    # At least a second: a 20 ms visit with three API calls is not a rate of 9,000 a minute.
    span_ms = events[-1]["timestamp_ms"] - events[0]["timestamp_ms"] if events else 0
    minutes = max(span_ms, 1_000) / 60_000
    return {
        "page_views": float(len(views)),
        "distinct_page_share": len(set(pages)) / len(pages) if pages else None,
        "direct_jump_share": share(not reached_by_action(v, acts) for v in later_views),
        "same_page_again_share": share(a == b for a, b in zip(pages, pages[1:], strict=False))
        if len(pages) >= 2
        else None,
        "api_calls_per_min": len(apis) / minutes if events else None,
        "api_gap_cv": cv([b - a for a, b in zip(apis, apis[1:], strict=False)]),
        "resubmit_share": share(resubmits(events)),
    }


def reached_by_action(view: dict[str, Any], action_times: list[int]) -> bool:
    """A page shown within JUMP_WINDOW_MS after a click or a form sent was reached through it."""
    at = view["timestamp_ms"]
    return any(at - JUMP_WINDOW_MS <= t <= at for t in action_times)


def resubmits(events: list[dict[str, Any]]) -> list[bool]:
    """For each form sent: was the same form sent within RETRY_WINDOW_MS before?"""
    last_sent: dict[tuple[Any, Any], int] = {}
    out = []
    for e in events:
        if e["event_type"] != "form_submit":
            continue
        form = (e.get("page"), e.get("element_id"))
        out.append(form in last_sent and e["timestamp_ms"] - last_sent[form] <= RETRY_WINDOW_MS)
        last_sent[form] = e["timestamp_ms"]
    return out


# --- environment -------------------------------------------------------------------------------
def environment(events: list[dict[str, Any]]) -> dict[str, float | None]:
    clients = [e["client"] for e in events if isinstance(e.get("client"), dict)]
    devices = [e["device"] for e in events if isinstance(e.get("device"), dict)]
    flags = [c.get("automation_flag") for c in clients if c.get("automation_flag") is not None]
    agents = [c["user_agent"] for c in clients if isinstance(c.get("user_agent"), str)]
    windows = [
        (c["viewport_width"], c["viewport_height"])
        for c in clients
        if isinstance(c.get("viewport_width"), int) and isinstance(c.get("viewport_height"), int)
    ]
    screens = [
        (d["screen_width"], d["screen_height"])
        for d in devices
        if isinstance(d.get("screen_width"), int) and isinstance(d.get("screen_height"), int)
    ]
    zones = [c["timezone"] for c in clients if isinstance(c.get("timezone"), str)]
    languages = [c["language"] for c in clients if isinstance(c.get("language"), str)]
    inputs = [d["input_method"] for d in devices if d.get("input_method") in ("mouse", "touch")]
    return {
        "automation_flag": flag(any(flags)) if flags else None,
        "headless_user_agent": flag(any("headless" in a.lower() for a in agents))
        if agents
        else None,
        "default_viewport": flag(any(w in DEFAULT_VIEWPORTS for w in windows)) if windows else None,
        "viewport_fills_screen": flag(any(w in screens for w in windows))
        if windows and screens
        else None,
        "timezone_not_india": flag(any(z not in INDIA_TIMEZONES for z in zones)) if zones else None,
        "language_not_india": flag(any(not lang.lower().endswith("-in") for lang in languages))
        if languages
        else None,
        "touch_input": flag("touch" in inputs) if inputs else None,
    }


# --- stake-blindness ---------------------------------------------------------------------------
def stake(events: list[dict[str, Any]]) -> dict[str, float | None]:
    """Time on the payment page before paying, against the amount and against other pages."""
    payments = [e for e in events if e["event_type"] == "transaction"]
    if not payments:
        return {"pay_page_dwell_ms": None, "log10_amount": None, "pay_dwell_vs_other_pages": None}
    pay = payments[-1]  # the one being decided: the log ends at it
    amount = pay["amount"]
    views = [e for e in events if e["event_type"] == "page_view"]
    before = [v for v in views if v["timestamp_ms"] <= pay["timestamp_ms"]]
    on_pay_page = [v for v in before if v.get("page") == pay.get("page")]
    dwell = pay["timestamp_ms"] - on_pay_page[-1]["timestamp_ms"] if on_pay_page else None
    others = [
        b["timestamp_ms"] - a["timestamp_ms"]
        for a, b in zip(before, before[1:], strict=False)
        if a.get("page") != pay.get("page")
    ]
    usual = statistics.median(others) if others else None
    return {
        "pay_page_dwell_ms": float(dwell) if dwell is not None else None,
        "log10_amount": math.log10(amount + 1)
        if isinstance(amount, (int, float)) and math.isfinite(amount) and amount >= 0
        else None,
        "pay_dwell_vs_other_pages": dwell / usual if dwell is not None and usual else None,
    }


# --- small helpers -----------------------------------------------------------------------------
def cv(values: list[float]) -> float | None:
    """Spread against size (standard deviation / mean); None with fewer than 3 values."""
    if len(values) < 3:
        return None
    mean = statistics.fmean(values)
    return statistics.pstdev(values) / mean if mean > 0 else None


def entropy(gaps: list[int]) -> float | None:
    """How evenly the gaps spread over roughly-doubling bins, in bits; None with under 3 gaps."""
    if len(gaps) < 3:
        return None
    counts: dict[int, int] = {}
    for g in gaps:
        b = sum(g >= edge for edge in GAP_BINS_MS)
        counts[b] = counts.get(b, 0) + 1
    total = len(gaps)
    return -sum(n / total * math.log2(n / total) for n in counts.values())


def share(flags: Any) -> float | None:
    flags = list(flags)
    return sum(flags) / len(flags) if flags else None


def flag(value: bool) -> float:
    return 1.0 if value else 0.0
