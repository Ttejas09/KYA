"""The actor lane's base features (engine/actor_features.py; design p.12-13; PLAN 2.7).

What is tested: every feature on every golden; base and extended logs give the same features;
identity fields never change a feature (invariant 7); a feature the log can't support is None,
not 0 (invariant 3); typing and pausing separate the goldens' people from their scripts; every
recorded visit gives finite values; and it fits the latency budget. The recorded volunteers'
visits are used only to check the code runs, never to choose or tune a feature: some of those
volunteers will be in the test split (PLAN 2.15).
"""

from __future__ import annotations

import copy
import json
import math
import time
from pathlib import Path

import pytest

from common.contracts import read_log, to_base
from engine import actor_features
from engine.actor_features import (
    BASE_FEATURES,
    EXTENDED_FEATURES,
    base_features,
    extended_features,
    feature_vector,
    grid_click_alignment,
)
from engine.score import decision_point
from engine.tests.test_goldens import GOLDEN

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
LOGS = {f.name[:3]: json.loads((f / "log.json").read_text("utf-8")) for f in GOLDEN}


def features(prefix: str) -> dict:
    return base_features(decision_point(LOGS[prefix]))


@pytest.mark.parametrize("prefix", sorted(LOGS))
def test_every_feature_on_every_golden_is_a_finite_number_or_missing(prefix):
    found = features(prefix)
    assert list(found) == list(BASE_FEATURES)
    for name, value in found.items():
        assert value is None or (isinstance(value, float) and math.isfinite(value)), name
    vector = feature_vector(found)
    assert len(vector) == len(BASE_FEATURES)
    assert [math.isnan(v) for v in vector] == [found[n] is None for n in BASE_FEATURES]


@pytest.mark.parametrize("prefix", sorted(LOGS))
def test_every_extended_feature_on_every_golden_is_finite_or_missing(prefix):
    found = extended_features(decision_point(LOGS[prefix]))
    assert list(found) == list(EXTENDED_FEATURES)
    assert all(
        value is None or (isinstance(value, float) and math.isfinite(value))
        for value in found.values()
    )
    vector = feature_vector(found, EXTENDED_FEATURES)
    assert len(vector) == len(EXTENDED_FEATURES)
    assert [math.isnan(v) for v in vector] == [found[n] is None for n in EXTENDED_FEATURES]


@pytest.mark.parametrize("prefix", sorted(LOGS))
def test_a_base_only_log_gives_the_same_features(prefix):
    events = decision_point(LOGS[prefix])
    assert base_features(to_base(events)) == base_features(events)
    assert all(value is None for value in extended_features(to_base(events)).values())


IDENTITY = ("agent_id", "agent_mandate", "principal_id", "session_id")


@pytest.mark.parametrize("prefix", sorted(LOGS))
def test_who_the_actor_claims_to_be_never_changes_a_feature(prefix):
    events = decision_point(LOGS[prefix])
    disguised = copy.deepcopy(events)
    for n, e in enumerate(disguised):
        for name in IDENTITY:
            if name in e:
                e[name] = None if name == "agent_mandate" else f"X{n}"
        e["event_id"] = f"e{9000 + n}"
        for part in ("device", "client"):
            for hashed in ("device_hash", "network_hash"):
                if isinstance(e.get(part), dict) and hashed in e[part]:
                    e[part][hashed] = f"other_{n}"
        if e["event_type"] == "transaction":
            e["transaction"]["payee_id"] = "upi:someone.else@okfake"
        if e["event_type"] == "input_change" and isinstance(e.get("input_change"), dict):
            e["input_change"]["value"] = "upi:disguised@okfake"
        if e["event_type"] == "page_view" and isinstance(e.get("page_view"), dict):
            e["page_view"]["prefill"] = [{"element_id": "x", "value": "upi:disguised@okfake"}]
    stripped = [e for e in events if e["event_type"] != "agent_identity"]
    assert base_features(disguised) == base_features(events) == base_features(stripped)
    assert extended_features(disguised) == extended_features(events) == extended_features(stripped)
    assert grid_click_alignment(disguised) == grid_click_alignment(events)


def test_the_feature_code_never_names_an_identity_field():
    source = Path(actor_features.__file__).read_text("utf-8")
    for name in (*IDENTITY, "agent_identity", "device_hash", "network_hash", "payee_id"):
        assert name not in source, name


def test_missing_is_none_never_zero():
    agent = features("G02")  # an agent that never types
    assert agent["keystrokes"] == 0.0
    for name in ("keystrokes_per_field", "ms_per_keystroke", "keystroke_gap_cv", "field_fill_ms"):
        assert agent[name] is None, name
    api_only = features("G08")  # plain HTTP: no pages, no browser details
    assert api_only["page_views"] == 0.0
    for name in ("direct_jump_share", "automation_flag", "touch_input", "pay_page_dwell_ms"):
        assert api_only[name] is None, name
    extended = extended_features([{"event_type": "page_view", "timestamp_ms": 1}])
    assert all(value is None for value in extended.values())


def test_malformed_numbers_and_null_subfields_never_crash():
    events = [
        {"event_type": "page_view", "timestamp_ms": None, "page": "/login"},
        {"event_type": "mouse_move", "timestamp_ms": 10**400, "mouse_move": None},
        {"event_type": "click", "timestamp_ms": 100, "click": {"x": 10**400, "y": True}},
        {"event_type": "input_change", "timestamp_ms": 200, "input_change": None},
        {
            "event_type": "scroll",
            "timestamp_ms": 300,
            "scroll": {"dy": 10, "viewport_top": 0, "viewport_height": -5},
        },
        {"event_type": "click", "timestamp_ms": 400, "click": None},
    ]
    found = extended_features(events)
    assert list(found) == list(EXTENDED_FEATURES)
    assert all(value is None or math.isfinite(value) for value in found.values())


def test_extended_features_measure_pointer_input_and_visibility_signals():
    events = [
        {
            "event_type": "page_view",
            "timestamp_ms": 900,
            "page": "/transfer",
            "client": {"viewport_height": 500},
        },
        {
            "event_type": "mouse_move",
            "timestamp_ms": 1000,
            "page": "/transfer",
            "mouse_move": {
                "points": [
                    {"dt_ms": 0, "x": 0, "y": 0},
                    {"dt_ms": 50, "x": 10, "y": 0},
                    {"dt_ms": 100, "x": 20, "y": 10},
                    {"dt_ms": 150, "x": 40, "y": 10},
                    {"dt_ms": 200, "x": 60, "y": 0},
                ]
            },
        },
        {
            "event_type": "click",
            "timestamp_ms": 1250,
            "page": "/transfer",
            "click": {
                "x": 250,
                "y": 250,
                "target": {"x": 240, "y": 240, "width": 40, "height": 40},
            },
        },
        {
            "event_type": "click",
            "timestamp_ms": 1350,
            "page": "/transfer",
            "click": {
                "x": 920,
                "y": 920,
                "target": {"x": 900, "y": 900, "width": 40, "height": 40},
            },
        },
        *[
            {
                "event_type": "input_change",
                "timestamp_ms": 1400 + index,
                "page": "/transfer",
                "element_id": f"field-{index}",
                "input_change": {"source": source, "length": 4},
            }
            for index, source in enumerate(("typed", "autofill", "programmatic", "pasted"))
        ],
    ]

    found = extended_features(events)
    assert found["mouse_samples_per_s"] == 5.0
    assert found["teleport_click_share"] == 1.0
    assert found["mouse_path_curvature_rad_per_px"] > 0
    assert found["mouse_jerk_median_px_s3"] > 0
    assert found["fitts_movement_ms_per_bit"] is None
    assert found["click_offset_from_center"] == pytest.approx(0.25)
    assert found["input_without_keystrokes_share"] == 0.5
    assert found["autofill_input_share"] == 0.25
    assert found["programmatic_input_share"] == 0.25
    assert found["pasted_input_share"] == 0.25
    assert found["unscrolled_target_click_share"] == 0.5


def test_smooth_approach_and_chromium_teleport_clicks():
    smooth = [
        {"event_type": "page_view", "timestamp_ms": 100, "page": "/login"},
        {
            "event_type": "mouse_move",
            "timestamp_ms": 150,
            "page": "/login",
            "mouse_move": {
                "points": [
                    {"dt_ms": 0, "x": 100, "y": 100},
                    {"dt_ms": 20, "x": 140, "y": 120},
                    {"dt_ms": 40, "x": 180, "y": 140},
                    {"dt_ms": 60, "x": 215, "y": 155},
                ]
            },
        },
        {
            "event_type": "click",
            "timestamp_ms": 230,
            "page": "/login",
            "click": {
                "x": 220,
                "y": 160,
                "target": {"x": 180, "y": 140, "width": 100, "height": 40},
            },
        },
        # Keyboard Enter submit at x=0 must not count as a teleport or distort click offset.
        {
            "event_type": "click",
            "timestamp_ms": 300,
            "page": "/login",
            "click": {
                "x": 0,
                "y": 0,
                "target": {"x": 200, "y": 300, "width": 200, "height": 44},
            },
        },
    ]
    found = extended_features(smooth)
    assert found["teleport_click_share"] == 0.0
    assert found["fitts_movement_ms_per_bit"] is not None and found["fitts_movement_ms_per_bit"] > 0
    assert found["click_offset_from_center"] < 1.0

    # Chromium automation tools emit one synthetic mousemove right at the click target before click.
    chromium_bot = [
        {"event_type": "page_view", "timestamp_ms": 100, "page": "/login"},
        {
            "event_type": "mouse_move",
            "timestamp_ms": 250,
            "page": "/login",
            "mouse_move": {"points": [{"dt_ms": 0, "x": 967, "y": 495}]},
        },
        {
            "event_type": "click",
            "timestamp_ms": 410,  # > 100 ms later (like browser-use)
            "page": "/login",
            "click": {
                "x": 967,
                "y": 495,
                "target": {"x": 773, "y": 473, "width": 388, "height": 44},
            },
        },
        {"event_type": "page_view", "timestamp_ms": 500, "page": "/"},
        {
            "event_type": "click",  # click with zero mouse_move events on the page
            "timestamp_ms": 600,
            "page": "/",
            "click": {
                "x": 342,
                "y": 137,
                "target": {"x": 295, "y": 112, "width": 94, "height": 50},
            },
        },
    ]
    bot_found = extended_features(chromium_bot)
    assert bot_found["teleport_click_share"] == 1.0
    assert bot_found["fitts_movement_ms_per_bit"] is None


def test_input_patterns_separate_autofill_select_and_blur_from_programmatic_fill():
    # Typed with trailing blur programmatic event + clicked <select> + click-triggered autofill.
    def ic(ts, el, src, length):
        return {
            "event_type": "input_change",
            "timestamp_ms": ts,
            "page": "/transfer",
            "element_id": el,
            "input_change": {"source": src, "length": length},
        }

    def ks(ts, el, flight=20):
        return {
            "event_type": "keystroke",
            "timestamp_ms": ts,
            "page": "/transfer",
            "element_id": el,
            "keystroke": {"dwell_ms": 40, "flight_ms": flight},
        }

    def box_click(ts, el, y):
        return {
            "event_type": "click",
            "timestamp_ms": ts,
            "page": "/transfer",
            "element_id": el,
            "click": {
                "x": 150,
                "y": y,
                "target": {"x": 100, "y": y - 20, "width": 200, "height": 40},
            },
        }

    human_or_typed = [
        {"event_type": "page_view", "timestamp_ms": 100, "page": "/transfer"},
        ic(150, "amt", "programmatic", 0),
        ks(170, "amt", flight=None),
        ic(171, "amt", "typed", 1),
        ks(230, "amt", flight=20),
        ic(231, "amt", "typed", 2),
        ic(260, "amt", "programmatic", 2),
        # Clicked <select> emits source='typed' with zero keystrokes.
        box_click(300, "rail", 200),
        ic(320, "rail", "typed", 3),
        # Click-triggered simultaneous multi-field fill without :autofill CSS flag.
        box_click(400, "name", 260),
        ic(450, "name", "programmatic", 8),
        ic(455, "note", "programmatic", 6),
    ]
    found = extended_features(human_or_typed)
    assert found["programmatic_input_share"] == 0.0
    assert found["input_without_keystrokes_share"] == 0.0
    assert found["autofill_input_share"] == pytest.approx(2 / 3)

    # Bot filling 2 fields simultaneously WITHOUT clicking them must stay programmatic.
    bot = [
        {"event_type": "page_view", "timestamp_ms": 100, "page": "/login"},
        ic(200, "u", "programmatic", 12),
        ic(220, "p", "programmatic", 12),
    ]
    bot_found = extended_features(bot)
    assert bot_found["programmatic_input_share"] == 1.0
    assert bot_found["autofill_input_share"] == 0.0


def test_a_target_scrolled_into_view_is_not_counted_as_unseen():
    events = [
        {
            "event_type": "page_view",
            "timestamp_ms": 1,
            "page": "/transfer",
            "client": {"viewport_height": 500},
        },
        {
            "event_type": "click",
            "timestamp_ms": 2,
            "page": "/transfer",
            "click": {"x": 10, "y": 900, "target": {"x": 0, "y": 900, "width": 20, "height": 20}},
        },
        {
            "event_type": "scroll",
            "timestamp_ms": 3,
            "page": "/transfer",
            "scroll": {"dy": 800, "viewport_top": 800, "viewport_height": 500},
        },
        {
            "event_type": "click",
            "timestamp_ms": 4,
            "page": "/transfer",
            "click": {"x": 10, "y": 900, "target": {"x": 0, "y": 900, "width": 20, "height": 20}},
        },
    ]
    assert extended_features(events)["unscrolled_target_click_share"] == 0.5


def test_visibility_tracks_browser_attached_viewport_and_resets_on_reload():
    def box_click(ts, y):
        return {
            "event_type": "click",
            "timestamp_ms": ts,
            "page": "/transfer",
            "client": {"viewport_height": 600},
            "click": {
                "x": 150,
                "y": y + 10,
                "target": {"x": 100, "y": y, "width": 100, "height": 40},
            },
        }

    events = [
        # Real bank server page_view carries no viewport_height; first browser click carries it.
        {"event_type": "page_view", "timestamp_ms": 100, "page": "/transfer"},
        box_click(200, 290),
        {
            "event_type": "scroll",
            "timestamp_ms": 300,
            "page": "/transfer",
            "scroll": {"dy": 500, "viewport_top": 500, "viewport_height": 600},
        },
        # POST reloads /transfer at scroll=0; clicking y=900 again without scrolling is unseen.
        {
            "event_type": "api_call",
            "timestamp_ms": 400,
            "page": "/transfer",
            "api_call": {"method": "POST", "path": "/transfer", "status": 200},
        },
        box_click(500, 900),
    ]
    assert extended_features(events)["unscrolled_target_click_share"] == 0.5


def test_grid_click_alignment_excludes_keyboard_submits_and_tracks_normalized_grid():
    def box_click(ts, x, y, bx, by, w, h, client=None):
        evt = {
            "event_type": "click",
            "timestamp_ms": ts,
            "page": "/transfer",
            "click": {"x": x, "y": y, "target": {"x": bx, "y": by, "width": w, "height": h}},
        }
        if client is not None:
            evt["client"] = client
        return evt

    events = [
        {"event_type": "page_view", "timestamp_ms": 100, "page": "/transfer"},
        # (640, 360) -> (500, 500) on [0, 1000] grid AND (640, 360) on 10px CSS grid
        box_click(
            200, 640, 360, 600, 340, 80, 40, {"viewport_width": 1280, "viewport_height": 720}
        ),
        # (256, 216) -> (200, 300) on [0, 1000] grid, NOT on 10px CSS grid
        box_click(300, 256, 216, 200, 200, 100, 40),
        # Keyboard Enter submit at (0, 500) must be excluded.
        box_click(400, 0, 500, 100, 600, 200, 44),
    ]
    probe = grid_click_alignment(events)
    assert probe["pointer_clicks"] == 2.0
    assert probe["css_grid_10_share"] == 0.5
    assert probe["norm1000_grid_10_share"] == 1.0


def test_people_type_and_pause_where_scripts_do_not():
    people, scripts = [features(p) for p in ("G01", "G05")], [features(p) for p in ("G10", "G11")]
    assert min(f["ms_per_keystroke"] for f in people) > 100
    assert max(f["ms_per_keystroke"] for f in scripts) < 20
    assert min(f["think_before_click_share"] for f in people) > 0
    assert max(f["think_before_click_share"] for f in scripts) == 0


def test_a_short_visit_has_a_bounded_rate():
    events = decision_point(LOGS["G08"])[:3]
    span = events[-1]["timestamp_ms"] - events[0]["timestamp_ms"]
    rate = base_features(events)["api_calls_per_min"]
    assert rate is not None and rate <= 3 * 60_000 / max(span, 1_000)


@pytest.mark.skipif(not RAW.is_dir() or not any(RAW.glob("*.jsonl")), reason="no recorded visits")
def test_every_recorded_visit_gives_finite_features_within_the_budget():
    started, count = time.perf_counter(), 0
    for path in sorted(RAW.glob("*.jsonl")):
        found = base_features(decision_point(read_log(path)))
        bad = [n for n, v in found.items() if v is not None and not math.isfinite(v)]
        if bad:
            pytest.fail(f"{path.name}: {bad}", pytrace=False)  # names only, never content
        count += 1
    per_visit_ms = (time.perf_counter() - started) * 1000 / count
    assert per_visit_ms < 10  # the lane's whole budget is 10 ms (engine/runtime.py)
