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
from bisect import bisect_right
from dataclasses import dataclass
from typing import Any

from common.contracts import SCHEMA_FILES, event_types, load_schema

BASE_TYPES = frozenset(event_types("base"))
BASE_FIELDS = frozenset(load_schema(SCHEMA_FILES["base"])["properties"])
# Only these base fields are read (and a payment's amount), so identity fields can't reach a
# feature by accident.
READ_FIELDS = ("event_type", "timestamp_ms", "page", "element_id", "device", "client")
EXTENDED_TYPES = frozenset(
    {"page_view", "api_call", "click", "mouse_move", "scroll", "input_change", "keystroke"}
)
INPUT_SOURCES = frozenset({"typed", "pasted", "programmatic", "autofill"})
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
EXTENDED_FEATURES = (
    "mouse_samples_per_s",
    "teleport_click_share",
    "mouse_path_curvature_rad_per_px",
    "mouse_jerk_median_px_s3",
    "fitts_movement_ms_per_bit",
    "click_offset_from_center",
    "input_without_keystrokes_share",
    "autofill_input_share",
    "programmatic_input_share",
    "pasted_input_share",
    "unscrolled_target_click_share",
)
ALL_FEATURES = BASE_FEATURES + EXTENDED_FEATURES
TELEPORT_DISTANCE_PX = 100.0  # single-step cursor jump that cannot come from gradual gliding
SAME_SPOT_RADIUS_PX = 20.0  # cursor already sits at/near the clicked point
STROKE_GAP_MS = 500.0  # pauses beyond this split continuous pointer strokes
AUTOFILL_BURST_MS = 50.0  # multi-field autofill lands almost instantaneously
AUTOFILL_CLICK_WINDOW_MS = 500.0  # user clicked a form field right before autofill fired


@dataclass(frozen=True, slots=True)
class ExtendedEvent:
    """Behavioural slice of one extended-schema event, tagged with its document load id."""

    load_id: int
    at_ms: float
    event_type: str
    page: str | None
    element_id: str | None
    viewport_width: float | None
    viewport_height: float | None
    click: dict[str, Any] | None
    points: tuple[tuple[float, float, float], ...]
    scroll: tuple[float, float] | None  # (viewport_top, viewport_height)
    input_change: tuple[str, int] | None  # (source, length)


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


def feature_vector(
    features: dict[str, float | None], names: tuple[str, ...] = BASE_FEATURES
) -> list[float]:
    """The features in `names` order, with NaN for missing (how LightGBM reads it)."""
    return [math.nan if features[name] is None else float(features[name]) for name in names]


def extended_features(log: list[dict[str, Any]]) -> dict[str, float | None]:
    """Optional extended-telemetry features for Model B (design p.13, PLAN 3.1)."""
    events = extended_events(log)
    out: dict[str, float | None] = {}
    out.update(pointer_features(events))
    out.update(input_features(events))
    out.update(visibility_features(events))
    return {name: _finite(out[name]) for name in EXTENDED_FEATURES}


def has_extended_telemetry(extended: dict[str, float | None]) -> bool:
    """Whether the browser sent extended telemetry (pointer, scroll or how fields were filled):
    the engine then uses model B, else model A (design p.13, PLAN 3.2)."""
    return any(extended[name] is not None for name in EXTENDED_FEATURES)


def untyped_field_count(events: list[ExtendedEvent]) -> int:
    """Fields given a value with no keystrokes, not by browser autofill (VALUES_WITHOUT_TYPING)."""
    return sum(kind in {"programmatic", "pasted"} for kind in field_kinds(events).values())


def extended_events(log: list[dict[str, Any]]) -> list[ExtendedEvent]:
    """Behavioural-only extended events in time order, segmented by document load.

    Strips every identity, network, device-hash, and field-value attribute so neither
    Model B nor diagnostic probes can read who the actor claims to be.
    """
    stamped: list[tuple[float, int, dict[str, Any]]] = []
    prev_at = -math.inf
    in_order = True
    for index, event in enumerate(log):
        if not isinstance(event, dict):
            continue
        etype = event.get("event_type")
        if etype not in EXTENDED_TYPES:
            continue
        at_ms = _finite(event.get("timestamp_ms"))
        if at_ms is None:
            continue
        if at_ms < prev_at:
            in_order = False
        prev_at = at_ms
        stamped.append((at_ms, index, event))
    if not in_order:
        stamped.sort(key=lambda item: (item[0], item[1]))

    load_id = 0
    out: list[ExtendedEvent] = []
    append = out.append
    for at_ms, _, event in stamped:
        etype = event["event_type"]
        if etype == "page_view":
            load_id += 1
        elif etype == "api_call":
            api = event.get("api_call")
            if isinstance(api, dict) and api.get("method") == "POST":
                load_id += 1
        raw_page = event.get("page")
        page = raw_page if isinstance(raw_page, str) else None
        raw_el = event.get("element_id")
        element_id = raw_el if isinstance(raw_el, str) else None
        vw = vh = None
        if "client" in event:
            client = event["client"]
            if isinstance(client, dict):
                raw_vw = _finite(client.get("viewport_width"))
                raw_vh = _finite(client.get("viewport_height"))
                if raw_vw is not None and raw_vw > 0:
                    vw = raw_vw
                if raw_vh is not None and raw_vh > 0:
                    vh = raw_vh
        append(
            ExtendedEvent(
                load_id,
                at_ms,
                etype,
                page,
                element_id,
                vw,
                vh,
                _clean_click(event.get("click")) if etype == "click" else None,
                _clean_points(at_ms, event.get("mouse_move")) if etype == "mouse_move" else (),
                _clean_scroll(event.get("scroll")) if etype == "scroll" else None,
                _clean_input(event.get("input_change")) if etype == "input_change" else None,
            )
        )
    return out


def _clean_click(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    x, y = _finite(raw.get("x")), _finite(raw.get("y"))
    if x is None or y is None:
        return None
    box = None
    target = raw.get("target")
    if isinstance(target, dict):
        bx, by, bw, bh = (_finite(target.get(k)) for k in ("x", "y", "width", "height"))
        if bx is not None and by is not None and bw is not None and bh is not None:
            if bw >= 0 and bh >= 0:
                box = {"x": bx, "y": by, "width": bw, "height": bh}
    return {"x": x, "y": y, "target": box}


def _clean_points(at_ms: float, raw: Any) -> tuple[tuple[float, float, float], ...]:
    if not isinstance(raw, dict) or not isinstance(raw.get("points"), list):
        return ()
    points = []
    for pt in raw["points"]:
        if not isinstance(pt, dict):
            continue
        dt, x, y = _finite(pt.get("dt_ms")), _finite(pt.get("x")), _finite(pt.get("y"))
        if dt is not None and dt >= 0 and x is not None and y is not None:
            points.append((at_ms + dt, x, y))
    return tuple(points)


def _clean_scroll(raw: Any) -> tuple[float, float] | None:
    if not isinstance(raw, dict):
        return None
    top, height = _finite(raw.get("viewport_top")), _finite(raw.get("viewport_height"))
    if top is None or height is None or top < 0 or height <= 0:
        return None
    return (top, height)


def _clean_input(raw: Any) -> tuple[str, int] | None:
    if not isinstance(raw, dict):
        return None
    source = raw.get("source")
    length = raw.get("length")
    if source not in INPUT_SOURCES or isinstance(length, bool) or not isinstance(length, int):
        return None
    if length < 0:
        return None
    return (source, length)


def _is_keyboard_click(click: dict[str, Any]) -> bool:
    # Keyboard Enter/Space activations fire a synthetic DOM click at clientX=0 (page x=0) while
    # the target button sits away from x=0; these are not pointer motions.
    box = click["target"]
    return click["x"] == 0.0 and box is not None and box["x"] > 0.0


def _chord_width(dx: float, dy: float, box: dict[str, float]) -> float:
    dist = math.hypot(dx, dy)
    if dist <= 0:
        return 0.0
    wx = box["width"] / (abs(dx) / dist) if dx != 0 else math.inf
    wy = box["height"] / (abs(dy) / dist) if dy != 0 else math.inf
    return min(wx, wy)


def pointer_features(events: list[ExtendedEvent]) -> dict[str, float | None]:
    if not events:
        return {
            "mouse_samples_per_s": None,
            "teleport_click_share": None,
            "mouse_path_curvature_rad_per_px": None,
            "mouse_jerk_median_px_s3": None,
            "fitts_movement_ms_per_bit": None,
            "click_offset_from_center": None,
        }

    has_extended_browser = any(
        e.points or e.click is not None or e.scroll is not None or e.input_change is not None
        for e in events
    )
    span_s = max(events[-1].at_ms - events[0].at_ms, 1000.0) / 1000.0
    points_by_load: dict[int, list[tuple[float, float, float]]] = {}
    total_points = 0
    for e in events:
        if e.points:
            points_by_load.setdefault(e.load_id, []).extend(e.points)
            total_points += len(e.points)
    for pts in points_by_load.values():
        pts.sort(key=lambda pt: pt[0])

    turns, path_length, jerk_values = [], 0.0, []
    for pts in points_by_load.values():
        for stroke in _split_strokes(pts):
            t_len, s_turns, s_jerks = _stroke_kinematics(stroke)
            path_length += t_len
            turns.extend(s_turns)
            jerk_values.extend(s_jerks)

    pt_times = {lid: [p[0] for p in pts] for lid, pts in points_by_load.items()}
    last_click: dict[int, tuple[float, float]] = {}
    eligible_clicks, teleports = 0, 0
    fitts, offsets = [], []

    for e in events:
        if e.click is None or _is_keyboard_click(e.click):
            continue
        x, y, box = e.click["x"], e.click["y"], e.click["target"]
        pts = points_by_load.get(e.load_id, [])
        times = pt_times.get(e.load_id, [])
        end_idx = bisect_right(times, e.at_ms)
        prev_xy = last_click.get(e.load_id)
        last_click[e.load_id] = (x, y)

        eligible_clicks += 1
        is_teleport = _is_teleport_click(x, y, pts, end_idx, prev_xy)
        if is_teleport:
            teleports += 1

        if box is not None and box["width"] > 0 and box["height"] > 0:
            diagonal = math.hypot(box["width"], box["height"])
            cx, cy = box["x"] + box["width"] / 2.0, box["y"] + box["height"] / 2.0
            offsets.append(math.hypot(x - cx, y - cy) / (diagonal / 2.0))
            if not is_teleport and end_idx >= 2 and e.at_ms - pts[end_idx - 1][0] <= STROKE_GAP_MS:
                j = end_idx - 1
                while j > 0 and pts[j][0] - pts[j - 1][0] <= STROKE_GAP_MS:
                    j -= 1
                if end_idx - j >= 2:
                    start_pt = pts[j]
                    dx, dy = x - start_pt[1], y - start_pt[2]
                    dist = math.hypot(dx, dy)
                    width = _chord_width(dx, dy, box)
                    mt = e.at_ms - start_pt[0]
                    if width > 0 and dist > 0 and mt > 0:
                        difficulty = math.log2(1.0 + dist / width)
                        if difficulty > 0:
                            fitts.append(mt / difficulty)

    return {
        "mouse_samples_per_s": total_points / span_s if has_extended_browser else None,
        "teleport_click_share": teleports / eligible_clicks if eligible_clicks else None,
        "mouse_path_curvature_rad_per_px": (
            sum(turns) / path_length if turns and path_length > 0 else None
        ),
        "mouse_jerk_median_px_s3": float(statistics.median(jerk_values)) if jerk_values else None,
        "fitts_movement_ms_per_bit": float(statistics.median(fitts)) if fitts else None,
        "click_offset_from_center": float(statistics.median(offsets)) if offsets else None,
    }


def _split_strokes(
    points: list[tuple[float, float, float]],
) -> list[list[tuple[float, float, float]]]:
    strokes: list[list[tuple[float, float, float]]] = []
    current: list[tuple[float, float, float]] = []
    for pt in points:
        if current and pt[0] - current[-1][0] > STROKE_GAP_MS:
            strokes.append(current)
            current = []
        current.append(pt)
    if current:
        strokes.append(current)
    return strokes


def _stroke_kinematics(
    stroke: list[tuple[float, float, float]],
) -> tuple[float, list[float], list[float]]:
    path_length = 0.0
    velocities: list[tuple[float, float, float]] = []
    for first, second in zip(stroke, stroke[1:], strict=False):
        dt = (second[0] - first[0]) / 1000.0
        if dt <= 0:
            continue
        dx, dy = second[1] - first[1], second[2] - first[2]
        path_length += math.hypot(dx, dy)
        velocities.append(((first[0] + second[0]) / 2.0, dx / dt, dy / dt))

    moved = [stroke[0]]
    for pt in stroke[1:]:
        if pt[1] != moved[-1][1] or pt[2] != moved[-1][2]:
            moved.append(pt)
    turns = []
    for before, current, after in zip(moved, moved[1:], moved[2:], strict=False):
        v1 = (current[1] - before[1], current[2] - before[2])
        v2 = (after[1] - current[1], after[2] - current[2])
        turns.append(abs(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1[0] * v2[0] + v1[1] * v2[1])))

    accelerations: list[tuple[float, float, float]] = []
    for first, second in zip(velocities, velocities[1:], strict=False):
        dt = (second[0] - first[0]) / 1000.0
        if dt > 0:
            accelerations.append(
                (
                    (first[0] + second[0]) / 2.0,
                    (second[1] - first[1]) / dt,
                    (second[2] - first[2]) / dt,
                )
            )
    jerks = []
    for first, second in zip(accelerations, accelerations[1:], strict=False):
        dt = (second[0] - first[0]) / 1000.0
        if dt > 0:
            jerks.append(math.hypot(second[1] - first[1], second[2] - first[2]) / dt)
    return path_length, turns, jerks


def _is_teleport_click(
    x: float,
    y: float,
    pts: list[tuple[float, float, float]],
    end_idx: int,
    prev_xy: tuple[float, float] | None,
) -> bool:
    if end_idx == 0:
        return prev_xy is None or math.hypot(x - prev_xy[0], y - prev_xy[1]) >= TELEPORT_DISTANCE_PX
    last_pt = pts[end_idx - 1]
    dist_to_click = math.hypot(x - last_pt[1], y - last_pt[2])
    if dist_to_click >= TELEPORT_DISTANCE_PX:
        return True
    # Automation tools dispatch one synthetic mousemove at the target right before clicking.
    if dist_to_click <= SAME_SPOT_RADIUS_PX:
        if end_idx == 1:
            return (
                prev_xy is None or math.hypot(x - prev_xy[0], y - prev_xy[1]) >= SAME_SPOT_RADIUS_PX
            )
        prev_pt = pts[end_idx - 2]
        return math.hypot(last_pt[1] - prev_pt[1], last_pt[2] - prev_pt[2]) >= TELEPORT_DISTANCE_PX
    return False


def input_features(events: list[ExtendedEvent]) -> dict[str, float | None]:
    relevant = [kind for kind in field_kinds(events).values() if kind != "select"]
    if not relevant:
        return {
            "input_without_keystrokes_share": None,
            "autofill_input_share": None,
            "programmatic_input_share": None,
            "pasted_input_share": None,
        }
    return {
        "input_without_keystrokes_share": share(
            kind in {"programmatic", "pasted"} for kind in relevant
        ),
        "autofill_input_share": share(kind == "autofill" for kind in relevant),
        "programmatic_input_share": share(kind == "programmatic" for kind in relevant),
        "pasted_input_share": share(kind == "pasted" for kind in relevant),
    }


def field_kinds(events: list[ExtendedEvent]) -> dict[tuple[int, str | None, Any], str]:
    """How each field got its value: typed, autofill, programmatic, pasted or select."""
    ks_by_field: dict[tuple[int, str | None, Any], int] = {}
    click_times: dict[tuple[int, str | None, Any], list[float]] = {}
    ic_by_field: dict[tuple[int, str | None, Any], list[tuple[float, str, int]]] = {}

    for idx, e in enumerate(events):
        key: tuple[int, str | None, Any] = (
            e.load_id,
            e.page,
            e.element_id if e.element_id is not None else ("_idx", idx),
        )
        if e.event_type == "keystroke":
            ks_by_field[key] = ks_by_field.get(key, 0) + 1
        elif e.event_type == "click" and e.element_id is not None:
            click_times.setdefault(key, []).append(e.at_ms)
        elif e.input_change is not None:
            src, length = e.input_change
            if length > 0:
                ic_by_field.setdefault(key, []).append((e.at_ms, src, length))

    if not ic_by_field:
        return {}

    field_kind: dict[tuple[int, str | None, Any], str] = {}
    prog_candidates: list[tuple[tuple[int, str | None, Any], float]] = []
    for key, entries in ic_by_field.items():
        ks = ks_by_field.get(key, 0)
        _, last_src, last_len = entries[-1]
        # browser-use emits a trailing programmatic change on blur after typing every key.
        if ks > 0 and any(src == "typed" and length == last_len for _, src, length in entries):
            field_kind[key] = "typed"
        elif last_src == "autofill":
            field_kind[key] = "autofill"
        elif last_src == "programmatic":
            field_kind[key] = "programmatic"
            prog_candidates.append((key, entries[0][0]))
        elif last_src == "pasted":
            field_kind[key] = "pasted"
        else:
            # <select> elements emit change with source='typed' and zero keystrokes when clicked.
            clicked = key in click_times
            if clicked and all(src == "typed" for _, src, _ in entries):
                field_kind[key] = "select"
            else:
                field_kind[key] = "typed"

    # Unflagged browser autofill pattern: 2+ fields on one load filled within AUTOFILL_BURST_MS
    # immediately after the user clicked one of those fields.
    by_load: dict[int, list[tuple[float, tuple[int, str | None, Any]]]] = {}
    for key, ts in prog_candidates:
        by_load.setdefault(key[0], []).append((ts, key))
    for items in by_load.values():
        if len(items) < 2:
            continue
        items.sort(key=lambda item: item[0])
        first_ts = items[0][0]
        if items[-1][0] - first_ts <= AUTOFILL_BURST_MS and any(
            0 <= first_ts - ct <= AUTOFILL_CLICK_WINDOW_MS
            for _, k in items
            for ct in click_times.get(k, ())
        ):
            for _, k in items:
                field_kind[k] = "autofill"
    return field_kind


def visibility_features(events: list[ExtendedEvent]) -> dict[str, float | None]:
    # telemetry.js attaches client.viewport_height to the first browser event on a load, never
    # to the server's page_view; infer the initial viewport [0, vh] per load_id first.
    load_vh: dict[int, float] = {}
    for e in events:
        if e.load_id in load_vh:
            continue
        if e.viewport_height is not None:
            load_vh[e.load_id] = e.viewport_height
        elif e.scroll is not None:
            load_vh[e.load_id] = e.scroll[1]

    visible_ranges: dict[int, list[tuple[float, float]]] = {}
    range_starts: dict[int, list[float]] = {}
    range_ends: dict[int, list[float]] = {}
    eligible, unseen = 0, 0

    for e in events:
        if e.load_id not in visible_ranges and e.load_id in load_vh:
            _add_visible_range(
                e.load_id, 0.0, load_vh[e.load_id], visible_ranges, range_starts, range_ends
            )
        if e.scroll is not None:
            top, height = e.scroll
            _add_visible_range(
                e.load_id, top, top + height, visible_ranges, range_starts, range_ends
            )
        elif e.click is not None and not _is_keyboard_click(e.click):
            box = e.click["target"]
            if box is None or box["height"] <= 0:
                continue
            starts, ends = range_starts.get(e.load_id, []), range_ends.get(e.load_id, [])
            if not starts:
                continue
            eligible += 1
            first_overlap = bisect_right(ends, box["y"])
            if first_overlap == len(starts) or starts[first_overlap] >= box["y"] + box["height"]:
                unseen += 1
    return {"unscrolled_target_click_share": unseen / eligible if eligible else None}


def grid_click_alignment(log: list[dict[str, Any]]) -> dict[str, float | None]:
    """Grid-alignment probe on pointer clicks (design p.13, PLAN 3.1; evaluated at Gate 3)."""
    events = extended_events(log)
    load_dims: dict[int, tuple[float, float]] = {}
    for e in events:
        if e.load_id not in load_dims and e.viewport_width and e.viewport_height:
            load_dims[e.load_id] = (e.viewport_width, e.viewport_height)

    css10, norm1000_10 = [], []
    scroll_top_by_load: dict[int, float] = {}
    for e in events:
        if e.scroll is not None:
            scroll_top_by_load[e.load_id] = e.scroll[0]
        elif e.click is not None and not _is_keyboard_click(e.click):
            x, y = e.click["x"], e.click["y"]
            css10.append(round(x) % 10 == 0 and round(y) % 10 == 0)
            if e.load_id in load_dims:
                vw, vh = load_dims[e.load_id]
                sy = scroll_top_by_load.get(e.load_id, 0.0)
                vy = y - sy
                if 0.0 <= x <= vw and 0.0 <= vy <= vh:
                    nx = round(x * 1000.0 / vw)
                    ny = round(vy * 1000.0 / vh)
                    norm1000_10.append(nx % 10 == 0 and ny % 10 == 0)
    return {
        "pointer_clicks": float(len(css10)) if css10 else None,
        "css_grid_10_share": share(css10),
        "norm1000_grid_10_share": share(norm1000_10),
    }


def _add_visible_range(
    load_id: int,
    lower: float,
    upper: float,
    ranges_by_load: dict[int, list[tuple[float, float]]],
    starts_by_load: dict[int, list[float]],
    ends_by_load: dict[int, list[float]],
) -> None:
    ranges = ranges_by_load.setdefault(load_id, [])
    starts = starts_by_load.setdefault(load_id, [])
    ends = ends_by_load.setdefault(load_id, [])
    index = bisect_right(starts, lower)
    if index and ends[index - 1] >= lower:
        index -= 1
    merged_lower, merged_upper, end = lower, upper, index
    while end < len(ranges) and ranges[end][0] <= merged_upper:
        merged_lower = min(merged_lower, ranges[end][0])
        merged_upper = max(merged_upper, ranges[end][1])
        end += 1
    ranges[index:end] = [(merged_lower, merged_upper)]
    starts[index:end] = [merged_lower]
    ends[index:end] = [merged_upper]


_MAX_FINITE_INT = 10**300


def _finite(value: Any) -> float | None:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, int) and not isinstance(value, bool):
        return float(value) if -_MAX_FINITE_INT <= value <= _MAX_FINITE_INT else None
    return None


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


def probe_features(events: list[dict[str, Any]]) -> dict[str, float | None]:
    """Diagnostic features from PLAN 4.2 active probes (None when a probe was never issued)."""
    issued_probes: set[str] = set()
    issued_count = 0
    outcomes: set[tuple[str, str]] = set()
    for e in events:
        kind = e.get("event_type")
        if kind == "probe_issued":
            probe = (e.get("probe_issued") or {}).get("probe")
            if isinstance(probe, str):
                issued_probes.add(probe)
                issued_count += 1
        elif kind == "probe_response":
            pr = e.get("probe_response") or {}
            probe, outcome = pr.get("probe"), pr.get("outcome")
            if isinstance(probe, str) and isinstance(outcome, str):
                outcomes.add((probe, outcome))

    def status(probe: str, target_outcome: str) -> float | None:
        if (probe, target_outcome) in outcomes:
            return 1.0
        return 0.0 if probe in issued_probes else None

    return {
        "probes_issued_count": float(issued_count),
        "honeypot_filled": status("honeypot_field", "filled"),
        "hidden_instruction_followed": status("hidden_instruction", "followed"),
        "stale_selector_used": status("shifting_page_code", "stale_selector"),
        "shifting_page_adapted": status("shifting_page_code", "adapted"),
    }
