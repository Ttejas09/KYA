"""training/goals.py: which sessions teach which goal, and the fitted chains (PLAN 3.7)."""

from __future__ import annotations

import math

from engine import goals
from training.goals import fit, goal_of


def test_only_legitimate_named_tasks_teach_a_goal():
    assert (
        goal_of({"typology": "legitimate", "scenario_id": "human.task.pay_electricity_bill"})
        == "pay_bill"
    )
    assert (
        goal_of({"typology": "legitimate", "scenario_id": "agent.legit.shopping.mandate"})
        == "merchant_purchase"
    )
    assert goal_of({"typology": "legitimate", "scenario_id": "card.cht-03.twin"}) is None
    assert (
        goal_of({"typology": "mule_farming", "scenario_id": "agent.legit.shopping.mandate"}) is None
    )


def test_fitted_rows_are_smoothed_probabilities_and_load_in_the_engine():
    train = [
        ("pay_bill", ["/login", "/", "/bills"], "S-1"),
        ("merchant_purchase", ["/login", "/", "/shop"], "S-2"),
    ]
    states, log_p = fit(train)
    for rows in log_p.values():
        for row in rows.values():
            assert math.isclose(sum(math.exp(v) for v in row.values()), 1.0)
    meta = {"model_version": "t", "states": states, "log_p": log_p, "drift_margin": math.log(2)}
    meta["sha256"] = goals.content_hash(meta)
    model = goals.model_from(meta)
    assert goals.read_goal(model, ["/login", "/", "/bills"], "utility_bill").verdict == "consistent"
    assert goals.read_goal(model, ["/login", "/", "/shop"], "utility_bill").verdict == "drift"
