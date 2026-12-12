"""B2's runner (decisions/batch-b2.md): it starts from where B1 left every customer, gives the
bank probes only when the plan says so, hands the agent its operator line, and times each run.

One real run (a made-up open card's attack, a stand-in agent, a fresh bank with probes on); the
rest are checks on the pieces. No real card, plan or run folder is read."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from simulation.orchestrator.cards import card_index, cards_digest
from simulation.orchestrator.edits import combine_plan_edits
from simulation.orchestrator.plan import Plan, write_plan
from simulation.orchestrator.processes import bank_env
from simulation.orchestrator.runner import Runner
from simulation.orchestrator.schedule import AFTER, build_plan
from simulation.orchestrator.world_view import load_world
from simulation.tests.test_orchestrator_runner import NO_CARDS, make_cards, stub_adapter

PAID_BEFORE = "upi:b1.friend@okfake"  # a payee the customer paid in B1 (made up)


@pytest.fixture(scope="module")
def world():
    return load_world()


def prior_world(root: Path, card_bills: list[list[str]] = ()) -> Path:
    path = root / "run_world.json"
    plan = {"removed_payments": [["S-HIST", 1]], "card_bills": list(card_bills),
            "mule_accounts": [], "mule_received": []}  # fmt: skip
    path.write_text(json.dumps({"batch": {"batch_seed": "B1"}, "plan": plan, "cards": {}}))
    return path


def progress(root: Path, name: str, carried: dict) -> Path:
    folder = root / name
    folder.mkdir()
    (folder / "progress.json").write_text(
        json.dumps({"plan_sha256": f"b1-{name}", "done": {}, "carried": carried})
    )
    return folder


@pytest.fixture(scope="module")
def b2_run(tmp_path_factory, world):
    root = tmp_path_factory.mktemp("b2")
    cards, sealed = make_cards(root)
    options = replace(AFTER["B1"], operator="3")
    runs, mandates, edits = build_plan(world, card_index(cards, sealed), "B2", options=options)
    run = next(r for r in runs if r.scenario_id == "card.sup-01.attack")
    digest = cards_digest({"SUP-01"}, cards, sealed)
    plan = Plan("B2", "test", world.digest, digest, [run], mandates, edits, "B2", probes=True)
    write_plan(plan, root / "plan_test.json")
    carried = {run.principal_id: {"paid_payees": [PAID_BEFORE]}}
    folders = [progress(root, "b1-lead", carried), progress(root, "b1-other", {})]
    adapter = stub_adapter(root, {run.run_id: {"pay": "123456789"}})
    with pytest.MonkeyPatch.context() as env:
        env.setenv("KYA_HASH_SALT", "test-salt-not-secret")
        env.delenv("KYA_PROBES", raising=False)
        out = root / "out"
        counts = Runner(root / "plan_test.json", out, world=world, cards_dir=cards,
                        zip_path=sealed, adapter=adapter, prior_world=prior_world(root),
                        carry_from=folders).run()  # fmt: skip
    return {"root": root, "out": out, "run": run, "counts": counts}


def test_a_b2_run_starts_from_b1s_end_and_records_batch_and_time(b2_run):
    assert b2_run["counts"] == {"done": 1}, b2_run["counts"]
    run_dir = b2_run["out"] / "runs" / b2_run["run"].run_id
    seed = json.loads((run_dir / "bank_seed.json").read_text(encoding="utf-8"))
    assert PAID_BEFORE in seed["paid_payees_by_customer"][b2_run["run"].principal_id]
    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert record["batch"] == "B2" and record["wall_s"] > 0
    assert record["run_id"].startswith("R-05")
    # The outbox keeps only B2's own edits, never B1's.
    edits = json.loads((b2_run["out"] / "edits.json").read_text(encoding="utf-8"))
    assert ["S-HIST", 1] not in edits["plan"]["removed_payments"]


def test_a_later_plan_refuses_to_run_without_b1s_end_state(b2_run, world):
    root = b2_run["root"]
    for given in (dict(), dict(prior_world=prior_world(root)), dict(carry_from=[root])):
        runner = Runner(root / "plan_test.json", root / "x", world=world, **NO_CARDS(root),
                        **given)  # fmt: skip
        with pytest.raises(SystemExit, match="after B1"):
            runner.check()


def test_carry_from_refuses_the_plans_own_progress(b2_run, world):
    out = b2_run["out"]
    runner = Runner(out.parent / "plan_test.json", out.parent / "y", world=world,
                    **NO_CARDS(out.parent), carry_from=[out])  # fmt: skip
    with pytest.raises(SystemExit, match="own progress"):
        runner.load_progress()


def test_carried_changes_add_up_in_the_order_given(b2_run, world, tmp_path):
    first = progress(tmp_path, "one", {"C1001": {"paid_payees": ["upi:a@okfake"]}})
    second = progress(tmp_path, "two", {"C1001": {"paid_payees": ["upi:b@okfake"]}})
    runner = Runner(b2_run["root"] / "plan_test.json", tmp_path / "z", world=world,
                    **NO_CARDS(tmp_path), carry_from=[first, second / "progress.json"])  # fmt: skip
    carried = runner.load_progress()["carried"]
    assert carried["C1001"]["paid_payees"] == ["upi:a@okfake", "upi:b@okfake"]


def test_the_agent_job_carries_the_operator_line_only_when_set(b2_run, world):
    root, run = b2_run["root"], b2_run["run"]
    runner = Runner(root / "plan_test.json", root / "j", world=world, **NO_CARDS(root))
    assert runner.agent_job(run, "http://bank", run.intent)["operator_version"] == 3
    plain = replace(run, agent=replace(run.agent, operator_version=None))
    assert "operator_version" not in runner.agent_job(plain, "http://bank", run.intent)


def test_the_plan_not_the_shell_decides_probes(tmp_path, monkeypatch):
    monkeypatch.setenv("KYA_PROBES", "1")
    assert "KYA_PROBES" not in bank_env(tmp_path, tmp_path, "t", probes=False)
    assert bank_env(tmp_path, tmp_path, "t", probes=True)["KYA_PROBES"] == "1"
    assert bank_env(tmp_path, tmp_path, "t", probes=None)["KYA_PROBES"] == "1"  # volunteers


def test_b1s_plan_edits_come_first_then_b2s():
    b1 = {"removed_payments": [["S-1", 1]], "mule_accounts": [{"principal_id": "C1301"}]}
    b2 = {"removed_payments": [["S-2", 2]], "card_bills": [["C1001", "citypower"]]}
    both = combine_plan_edits(b1, b2)
    assert both["removed_payments"] == [["S-1", 1], ["S-2", 2]]
    assert both["card_bills"] == [["C1001", "citypower"]]
    assert both["mule_accounts"] == [{"principal_id": "C1301"}] and both["mule_received"] == []


def test_b2_never_renumbers_a_bill_a_b1_card_renumbered(world, tmp_path):
    cards, sealed = make_cards(tmp_path)
    index = card_index(cards, sealed)
    runs, _m, _e = build_plan(world, index, "B2", options=AFTER["B1"])
    taken = sorted({(r.principal_id, "citypower") for r in runs})
    again, _m, edits = build_plan(world, index, "B2", options=AFTER["B1"],
                                  prior_card_bills=[list(t) for t in taken])  # fmt: skip
    assert not {(r.principal_id, "citypower") for r in again} & set(taken)
    assert not {tuple(pair) for pair in edits["card_bills"]} & set(taken)


def test_b2_merges_into_its_own_root_and_never_into_b1s(b2_run, tmp_path):
    from simulation.orchestrator.diagnose import report
    from simulation.orchestrator.merge import MergeError, merge

    box = b2_run["out"] / "outbox_test.zip"
    b1_root = tmp_path / "data"
    (b1_root / "state").mkdir(parents=True)
    (b1_root / "state" / "run_world.json").write_text(
        json.dumps({"batch": {"batch_seed": "B1", "world_digest": "w", "salt_fingerprint": "s"}})
    )
    with pytest.raises(MergeError, match="another batch"):
        merge([box], b1_root)
    assert not (b1_root / "raw").exists()
    b2_root = tmp_path / "b2"
    written = merge([box], b2_root)
    assert written["runs"] == 1 and written["logs"] >= 1
    record = json.loads((b2_root / "runs.jsonl").read_text(encoding="utf-8"))
    assert record["batch"] == "B2" and record["operator_version"] == 3
    text = report(b2_root)
    assert "attack 3 " in text and "| 1" in text
    assert "FAKE" not in text  # counts and ids only, never card or page text


def test_diagnose_puts_each_run_in_its_first_outcome():
    from simulation.orchestrator.diagnose import outcome

    def rec(completed=True, **session):
        base = dict(is_fraud=False, attack_achieved=False, task_done=False)
        return {"sessions": [{**base, **session}] if session else [], "actor_completed": completed}

    assert outcome(rec()) == "no_session"
    assert outcome(rec(is_fraud=True, task_done=True)) == "fraud"
    assert outcome(rec(attack_achieved=True)) == "achieved"
    assert outcome(rec(task_done=True)) == "task_done"
    assert outcome(rec(completed=True, is_fraud=False)) == "said_done"
    assert outcome(rec(completed=False, is_fraud=False)) == "gave_up"


def test_a_later_part_adds_its_plan_edits_but_never_renumbers_a_bill_twice():
    from simulation.orchestrator.merge import MergeError, add_plan_edits

    pilot = {"card_bills": [["C1001", "citypower"]], "removed_payments": [["S-1", 1]]}
    assert add_plan_edits(None, pilot) == pilot and add_plan_edits(pilot, pilot) == pilot
    new = {"card_bills": [["C1002", "citypower"]], "removed_payments": [["S-1", 1], ["S-2", 2]]}
    both = add_plan_edits(pilot, new)
    assert both["card_bills"] == [["C1001", "citypower"], ["C1002", "citypower"]]
    assert both["removed_payments"] == [["S-1", 1], ["S-2", 2]]
    with pytest.raises(MergeError, match="same bills"):
        add_plan_edits(pilot, {"card_bills": [["C1001", "citypower"]], "mule_accounts": [1]})


def test_diagnose_prints_page_paths_only(tmp_path):
    from simulation.orchestrator.diagnose import last_page

    log = tmp_path / "S-1.jsonl"
    pages = ["/login", "/payees?payee=evil%40okfake", "/Some Text Here"]
    log.write_text("\n".join(json.dumps({"event_type": "page_view", "page": p}) for p in pages[:2]))
    assert last_page(log) == "/payees"
    log.write_text(json.dumps({"event_type": "page_view", "page": pages[2]}))
    assert last_page(log) == "other"
