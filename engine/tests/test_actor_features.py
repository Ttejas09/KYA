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
from engine.actor_features import BASE_FEATURES, base_features, feature_vector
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
def test_a_base_only_log_gives_the_same_features(prefix):
    events = decision_point(LOGS[prefix])
    assert base_features(to_base(events)) == base_features(events)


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
    stripped = [e for e in events if e["event_type"] != "agent_identity"]
    assert base_features(disguised) == base_features(events) == base_features(stripped)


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
