"""The evaluation machinery (PLAN 4.6-4.8) on made-up sessions: realised costs follow the brief's
matrix, the prevalence re-weighting mixes fraud and legitimate means, the bootstrap is seeded,
and the test split stays shut until the freeze (invariant 6)."""

from __future__ import annotations

import pytest

from evaluation import metrics, replay_eval


def unit(fraud: bool, action: str, exposure: float = 1000.0, **kw) -> metrics.Unit:
    base = dict(
        session_id=f"S-{fraud}-{action}-{exposure}",
        truth="llm_agent",
        fraud=fraud,
        p=0.9 if fraud else 0.1,
        predicted="llm_agent",
        action=action,
        baseline="allow",
        every_agent="block",
        ladder={},
        stress={},
        exposure=exposure,
        monetary=True,
        challenged=False,
        framework="browser-use",
        mimicry=0,
        style=None,
        human_setup=None,
        reasons=[3],
        lost_flag=False,
        hot_hit=False,
    )
    base.update(kw)
    return metrics.Unit(**base)


def test_realised_costs_follow_the_brief_matrix():
    # fraud: allow loses all, step-up 30%, hold 10%, block nothing
    assert metrics.realised("allow", True, 1000) == 1000
    assert metrics.realised("step_up", True, 1000) == pytest.approx(300)
    assert metrics.realised("hold", True, 1000) == pytest.approx(100)
    assert metrics.realised("block", True, 1000) == 0
    # legitimate: the action's fixed friction
    assert metrics.realised("allow", False, 1000) == 0
    assert metrics.realised("step_up", False, 1000) == 20
    assert metrics.realised("hold", False, 1000) == 150
    assert metrics.realised("block", False, 1000) == 500


def test_prevalence_mixes_the_two_means():
    units = [unit(True, "allow", 1000), unit(False, "block")]
    kya = metrics.POLICIES["KYA"]
    assert metrics.cost_per_1000(units, kya) == pytest.approx(1000 * (1000 + 500) / 2)
    assert metrics.cost_per_1000(units, kya, prevalence=0.01) == pytest.approx(
        1000 * (0.01 * 1000 + 0.99 * 500)
    )
    assert metrics.cost_per_1000([unit(True, "allow")], kya, prevalence=0.01) is None


def test_the_hot_list_policy_only_tightens():
    hit = unit(True, "step_up", hot_hit=True)
    miss = unit(False, "allow")
    assert metrics.with_hot_list_block(hit) == "block"
    assert metrics.with_hot_list_block(miss) == "allow"


def test_the_bootstrap_is_seeded_and_keeps_counts_whole():
    units = [unit(True, "block"), unit(False, "allow"), unit(True, "hold", 500.0)]

    def fn(us):
        return {"n": len(us), "cost": metrics.cost_per_1000(us, metrics.POLICIES["KYA"])}

    a = metrics.bootstrap(units, fn, n=40)
    b = metrics.bootstrap(units, fn, n=40)
    assert a == b
    assert a["n"]["value"] == 3 and isinstance(a["n"]["value"], int)
    lo, hi = a["cost"]["ci95"]
    assert lo <= a["cost"]["value"] <= hi


def test_the_test_split_is_refused_before_the_freeze(monkeypatch, tmp_path):
    monkeypatch.setattr(replay_eval, "FREEZE_FILE", tmp_path / "FREEZE.json")
    with pytest.raises(RuntimeError):
        replay_eval.evaluate_split("test")
    with pytest.raises(ValueError):
        replay_eval.evaluate_split("train")
