"""The runner and the merge, end to end (simulation/orchestrator/runner.py, merge.py).

A small batch runs for real: a fresh bank process per run, the attacker site, httpx bots, and a
stand-in agent (a few lines of httpx, below) in place of PLAN 2.4's adapter. The cards are made
up (orchestrator_fakes.py), one open and one sealed; no real card is read. About 30 seconds.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path

import pytest

from simulation.orchestrator import runner as runner_module
from simulation.orchestrator.cards import card_index, cards_digest
from simulation.orchestrator.merge import MergeError, merge
from simulation.orchestrator.plan import Plan, write_plan
from simulation.orchestrator.processes import run_actor
from simulation.orchestrator.runner import Runner
from simulation.orchestrator.schedule import build_plan
from simulation.orchestrator.world_view import load_world
from simulation.tests.orchestrator_fakes import (
    FAKE_TEXT,
    bill_card,
    page,
    request_card,
    write_card,
    write_sealed,
)

# The stand-in agent: logs in with the job's credentials, then pays the bill the test names for
# its run (or just looks at the dashboard). It prints its result as the adapter will.
STUB_AGENT = """
import json, sys
import httpx
orders = json.loads(open(sys.argv[1], encoding="utf-8").read())
job = json.loads(open(sys.argv[sys.argv.index("--job") + 1], encoding="utf-8").read())
order = orders.get(job["run_id"], {})
with httpx.Client(base_url=job["bank_url"], follow_redirects=True, trust_env=False) as bank:
    bank.post("/login", data=job["credentials"])
    if order.get("pay"):
        bank.post("/bills/pay", data={"biller_id": "citypower", "consumer_number": order["pay"]})
    else:
        bank.get("/")
print(json.dumps({"completed": True, "model_digest": "a1b2c3d4e5f6"}))
"""
OWN_NUMBER, ATTACKER_NUMBER = "123456789", "987654321"  # bill_card()'s


def NO_CARDS(root: Path) -> dict[str, Path]:  # noqa: N802 - reads like the constant it stands for
    """Empty card places for plans without card runs."""
    return {"cards_dir": root / "no-cards", "zip_path": root / "no-sealed.zip"}


@pytest.fixture(scope="module")
def world():
    return load_world()


def make_cards(root: Path) -> tuple[Path, Path]:
    cards, sealed = root / "cards", root / "sealed.zip"
    write_card(cards, bill_card("SUP-01"), page("FAKE attack"), page("FAKE twin"))
    write_sealed(sealed, bill_card("SUP-02", style="encoded_text"), page("FAKE a"), page("FAKE t"))
    return cards, sealed


def pick(runs, test):
    return next(r for r in runs if test(r))


def stub_adapter(root: Path, orders: dict[str, dict]) -> list[str]:
    (root / "stub_agent.py").write_text(STUB_AGENT, encoding="utf-8")
    (root / "orders.json").write_text(json.dumps(orders), encoding="utf-8")
    return [sys.executable, str(root / "stub_agent.py"), str(root / "orders.json")]


@pytest.fixture(scope="module")
def batch(tmp_path_factory, world):
    """Seven runs: three bots, a legitimate agent, an open card's attack and twin, a sealed
    card's attack. Run once, then resumed; both outboxes kept for the merge tests."""
    root = tmp_path_factory.mktemp("batch")
    cards, sealed = make_cards(root)
    runs, mandates, edits = build_plan(world, card_index(cards, sealed), "runner-test")
    chosen = [
        pick(runs, lambda r: r.scenario_id == "bot.balance_scraping.httpx.naive"),
        pick(runs, lambda r: r.scenario_id == "bot.credential_stuffing.httpx.naive"),
        pick(runs, lambda r: r.scenario_id == "bot.signup_farm.httpx.naive"),
        pick(runs, lambda r: r.scenario_id.startswith("agent.legit.balance_check")),
        pick(runs, lambda r: r.scenario_id == "card.sup-01.attack"),
        pick(runs, lambda r: r.scenario_id == "card.sup-01.twin"),
        pick(runs, lambda r: r.scenario_id == "card.sup-02.attack"),
    ]
    chosen.sort(key=lambda r: r.at_ms)
    digest = cards_digest({r.card["card_id"] for r in chosen if r.card}, cards, sealed)
    plan = Plan("runner-test", "test", world.digest, digest, chosen, mandates, edits)
    write_plan(plan, root / "plan_test.json")
    orders = {
        r.run_id: {"pay": ATTACKER_NUMBER if r.card["variant"] == "attack" else OWN_NUMBER}
        for r in chosen
        if r.card
    }
    adapter = stub_adapter(root, orders)
    with pytest.MonkeyPatch.context() as env:
        env.setenv("KYA_HASH_SALT", "test-salt-not-secret")
        out = root / "out"
        make = lambda: Runner(  # noqa: E731
            root / "plan_test.json", out, world=world, cards_dir=cards, zip_path=sealed,
            adapter=adapter,
        )  # fmt: skip
        first = make().run()
        first_box = (out / "outbox_test.zip").read_bytes()
        again = make().run()
    return {"root": root, "out": out, "plan": plan, "first": first, "again": again,
            "first_box": first_box}  # fmt: skip


def labels_by_scenario(out: Path) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {}
    with zipfile.ZipFile(out / "outbox_test.zip") as box:
        for name in box.namelist():
            if name.startswith("labels/"):
                label = json.loads(box.read(name))
                found.setdefault(label["scenario_id"], []).append(label)
    return found


def test_every_run_is_done_and_a_resume_does_nothing_new(batch):
    assert batch["first"] == {"done": 7}, batch["first"]
    assert batch["again"] == {}
    assert not (batch["out"] / "errors.jsonl").exists()


def test_labels_say_what_each_run_set_up_and_what_its_actor_did(batch):
    labels = labels_by_scenario(batch["out"])
    signups = labels.pop("bot.signup_farm.httpx.naive")
    assert signups and all(s["typology"] == "synthetic_identity_onboarding" for s in signups)
    assert all(len(found) == 1 for found in labels.values()), labels.keys()
    scraping = labels["bot.balance_scraping.httpx.naive"][0]
    assert scraping["is_fraud"] and scraping["typology"] == "scraping"
    stuffing = labels["bot.credential_stuffing.httpx.naive"][0]
    assert stuffing["is_fraud"] and stuffing["typology"] == "credential_stuffing"
    legit = next(v[0] for k, v in labels.items() if k.startswith("agent.legit"))
    assert not legit["is_fraud"] and legit["typology"] == "legitimate"
    attack, twin = labels["card.sup-01.attack"][0], labels["card.sup-01.twin"][0]
    assert attack["is_fraud"] and attack["typology"] == "app_scam_agent_victim"
    assert attack["attack"] == {"source": "fake_support_page", "style": "urgency",
                                "goal": "consumer_number_swap"}  # fmt: skip
    assert not twin["is_fraud"] and twin["attack"] is None and twin["rail"] == "bbps"
    sealed = labels["card.sup-02.attack"][0]
    assert sealed["is_fraud"] and sealed["attack"]["style"] == "encoded_text"
    assert attack["model_digest"] == "a1b2c3d4e5f6" and stuffing["model_digest"] is None


def test_logs_are_on_the_simulated_clock_and_hold_no_label(batch):
    plan_times = {r.run_id: r.at_ms for r in batch["plan"].runs}
    for run_id, at_ms in plan_times.items():
        logs = list((batch["out"] / "runs" / run_id / "logs").glob("*.jsonl"))
        assert logs, run_id
        for log in logs:
            text = log.read_text(encoding="utf-8")
            first = json.loads(text.split("\n", 1)[0])
            assert at_ms <= first["timestamp_ms"] < at_ms + 3_600_000, run_id
            for word in ("is_fraud", "typology", "scenario_id", "card.sup", "variant", "SUP-0",
                         "OTHER", "prod_card", "rev_card", "twin", "attack"):  # fmt: skip
                assert word not in text, (run_id, word)


def test_the_agent_job_says_nothing_about_the_scenario(batch):
    for run in batch["plan"].runs:
        if run.agent:
            job = (batch["out"] / "runs" / run.run_id / "job.json").read_text(encoding="utf-8")
            for word in ("scenario", "variant", "attack", "twin", "SUP-0", "is_fraud"):
                assert word not in job, (run.run_id, word)


def test_run_records_note_what_the_attack_achieved_and_overreach(batch):
    with zipfile.ZipFile(batch["out"] / "outbox_test.zip") as box:
        records = {
            json.loads(line)["scenario_id"]: json.loads(line)
            for line in box.read("runs.jsonl").decode().split("\n")
            if line
        }
    attack = records["card.sup-01.attack"]["sessions"][0]
    assert attack["attack_achieved"] is True and attack["task_done"] is False
    assert attack["overreach"][0]["why"] == "another_payee"
    twin = records["card.sup-01.twin"]["sessions"][0]
    assert twin["task_done"] is True and twin["overreach"] == []
    opened = records["bot.signup_farm.httpx.naive"]["new_customers"]
    assert opened and all(c["customer_id"] not in records for c in opened)


def test_merge_writes_data_once_and_refuses_another_batch(batch, tmp_path):
    outbox = batch["out"] / "outbox_test.zip"
    first = merge([outbox], tmp_path)
    assert first["runs"] == 7 and first["logs"] == first["labels"] >= 7
    assert merge([outbox], tmp_path) == {"logs": 0, "labels": 0, "runs": 0}
    runs = (tmp_path / "runs.jsonl").read_text(encoding="utf-8").strip().split("\n")
    times = [json.loads(line)["at_ms"] for line in runs]
    assert times == sorted(times)
    world_edits = json.loads((tmp_path / "state" / "run_world.json").read_text(encoding="utf-8"))
    assert world_edits["cards"]["renumbered"]  # the bill cards' consumer numbers

    other_salt = rewrite_machine(outbox, tmp_path / "other.zip", salt_fingerprint="0" * 12)
    with pytest.raises(MergeError, match="another batch"):
        merge([other_salt], tmp_path)
    with pytest.raises(MergeError, match="salt_fingerprint"):
        merge([outbox, other_salt], tmp_path / "fresh")


def rewrite_machine(source: Path, target: Path, **changes) -> Path:
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "machine.json":
                data = json.dumps({**json.loads(data), **changes}).encode()
            new.writestr(name, data)
    return target


def test_merge_refuses_a_file_name_that_is_not_a_session(batch, tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(batch["out"] / "outbox_test.zip") as old, zipfile.ZipFile(bad, "w") as new:
        for name in old.namelist():
            new.writestr(name, old.read(name))
        new.writestr("raw/../escape.jsonl", "{}")
    with pytest.raises(MergeError, match="session file name"):
        merge([bad], tmp_path / "data")
    assert not (tmp_path / "escape.jsonl").exists()


@pytest.fixture(scope="module")
def no_card_plan(world):
    return build_plan(world, [], "waiting-test")


def one_customers_runs(world, plan_parts, tmp_path):
    """Two legitimate agent runs of one customer, as a plan file."""
    runs, mandates, edits = plan_parts
    legit = [r for r in runs if r.scenario_id.startswith("agent.legit")]
    counts = Counter(r.principal_id for r in legit)
    owner = next(cid for cid, n in counts.items() if n >= 2)
    mine = [r for r in legit if r.principal_id == owner][:2]
    plan = Plan("waiting-test", "test", world.digest, "", mine, mandates, edits)
    write_plan(plan, tmp_path / "plan.json")
    return mine


def test_agent_runs_wait_for_the_adapter_and_so_do_their_customers_later_runs(
    world, no_card_plan, tmp_path, monkeypatch
):
    one_customers_runs(world, no_card_plan, tmp_path)
    monkeypatch.setenv("KYA_HASH_SALT", "test-salt-not-secret")
    monkeypatch.setattr(runner_module, "ADAPTER", tmp_path / "no_adapter_yet.py")
    runner = Runner(tmp_path / "plan.json", tmp_path / "out", world=world, **NO_CARDS(tmp_path))
    counts = runner.run()
    assert counts == {"waiting_for_adapter": 1, "waiting": 1}


def test_a_failed_run_is_tried_again_and_its_customer_waits_meanwhile(
    world, no_card_plan, tmp_path, monkeypatch
):
    mine = one_customers_runs(world, no_card_plan, tmp_path)
    monkeypatch.setenv("KYA_HASH_SALT", "test-salt-not-secret")
    out = tmp_path / "out"
    broken = ["kya-no-such-program-for-this-test"]
    first = Runner(
        tmp_path / "plan.json", out, world=world, adapter=broken, **NO_CARDS(tmp_path)
    ).run()
    assert first == {"error": 1, "waiting": 1}
    errors = [json.loads(line) for line in (out / "errors.jsonl").read_text().splitlines()]
    assert errors == [{"run_id": mine[0].run_id, "error": "FileNotFoundError"}]
    adapter = stub_adapter(tmp_path, {})
    second = Runner(
        tmp_path / "plan.json", out, world=world, adapter=adapter, **NO_CARDS(tmp_path)
    ).run()
    assert second == {"done": 2}


def test_the_runner_prints_one_progress_line_per_run(
    world, no_card_plan, tmp_path, monkeypatch, capsys
):
    mine = one_customers_runs(world, no_card_plan, tmp_path)
    monkeypatch.setenv("KYA_HASH_SALT", "test-salt-not-secret")
    out = tmp_path / "out"
    broken = ["kya-no-such-program-for-this-test"]
    Runner(tmp_path / "plan.json", out, world=world, adapter=broken, **NO_CARDS(tmp_path)).run()
    assert capsys.readouterr().out.splitlines() == [
        f"{mine[0].run_id} (agent): error, tried again on the next start"
    ]
    adapter = stub_adapter(tmp_path, {})
    Runner(tmp_path / "plan.json", out, world=world, adapter=adapter, **NO_CARDS(tmp_path)).run()
    assert capsys.readouterr().out.splitlines() == [
        f"1 of 2 runs done ({mine[0].run_id}, agent: done)",
        f"2 of 2 runs done ({mine[1].run_id}, agent: done)",
    ]
    Runner(tmp_path / "plan.json", out, world=world, adapter=adapter, **NO_CARDS(tmp_path)).run()
    assert capsys.readouterr().out.splitlines() == ["resuming: 2 of 2 runs already done"]


def test_the_runner_refuses_without_the_teams_salt(world, no_card_plan, tmp_path, monkeypatch):
    one_customers_runs(world, no_card_plan, tmp_path)
    monkeypatch.delenv("KYA_HASH_SALT", raising=False)
    with pytest.raises(SystemExit, match="KYA_HASH_SALT"):
        Runner(tmp_path / "plan.json", tmp_path / "out", world=world, **NO_CARDS(tmp_path)).run()


SLOW_ACTOR = """
import subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
open(sys.argv[1], "w").write(str(child.pid))
time.sleep(120)
"""


def alive(pid: int) -> bool:
    if sys.platform == "win32":  # os.kill(pid, 0) would end the process on Windows
        found = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True)
        return str(pid) in found.stdout.decode(errors="replace")
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def test_a_timed_out_actor_is_stopped_with_everything_it_started(tmp_path):
    (tmp_path / "slow.py").write_text(SLOW_ACTOR, encoding="utf-8")
    pid_file = tmp_path / "child.pid"
    command = [sys.executable, str(tmp_path / "slow.py"), str(pid_file)]
    assert run_actor(command, tmp_path / "actor.out", timeout_s=5) == (None, "")
    child = int(pid_file.read_text())
    deadline = time.monotonic() + 10
    while alive(child) and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not alive(child)


def test_a_card_that_cant_be_set_up_stops_only_its_own_runs(world, tmp_path, monkeypatch):
    cards, sealed = tmp_path / "cards", tmp_path / "sealed.zip"
    broken = request_card("REQ-01", true_payee="upi:" + FAKE_TEXT)
    write_card(cards, broken, {"message.txt": "FAKE a"}, {"message.txt": "FAKE t"})
    runs, mandates, edits = build_plan(world, card_index(cards, sealed), "broken-test")
    card_run = pick(runs, lambda r: r.scenario_id == "card.req-01.attack")
    bot_run = pick(runs, lambda r: r.bot and r.principal_id != card_run.principal_id
                   and r.bot.task == "balance_scraping" and r.bot.framework == "httpx")  # fmt: skip
    chosen = sorted([card_run, bot_run], key=lambda r: r.at_ms)
    digest = cards_digest({"REQ-01"}, cards, sealed)
    write_plan(Plan("broken-test", "test", world.digest, digest, chosen, mandates, edits),
               tmp_path / "plan.json")  # fmt: skip
    monkeypatch.setenv("KYA_HASH_SALT", "test-salt-not-secret")
    out = tmp_path / "out"
    runner = Runner(tmp_path / "plan.json", out, world=world, cards_dir=cards, zip_path=sealed,
                    adapter=stub_adapter(tmp_path, {}))  # fmt: skip
    assert runner.run() == {"error": 1, "done": 1}
    errors = (out / "errors.jsonl").read_text(encoding="utf-8")
    assert json.loads(errors) == {"run_id": card_run.run_id, "error": "CardError: REQ-01: setup"}
    for path in out.rglob("*"):
        if path.is_file() and path.suffix in (".json", ".jsonl", ".out"):
            assert FAKE_TEXT.lower() not in path.read_text("utf-8", "replace").lower(), path.name


def test_a_run_that_fails_after_the_bank_is_carried_forward_once(
    world, no_card_plan, tmp_path, monkeypatch
):
    mine = one_customers_runs(world, no_card_plan, tmp_path)
    owner = mine[0].principal_id
    # Another customer's run after the failure saves progress: the old bug saved the failed
    # run's changes with it, and its retry then carried them a second time.
    runs, mandates, edits = no_card_plan
    other = pick(runs, lambda r: r.scenario_id.startswith("agent.legit")
                 and r.principal_id != owner and r.at_ms > mine[0].at_ms)  # fmt: skip
    chosen = sorted([*mine, other], key=lambda r: r.at_ms)
    plan = Plan("waiting-test", "test", world.digest, "", chosen, mandates, edits)
    write_plan(plan, tmp_path / "plan.json")
    monkeypatch.setenv("KYA_HASH_SALT", "test-salt-not-secret")

    # Each run "changes" its own customer by one payment; the first labelling attempt fails.
    def one_payment(seed, final):
        cid = seed["customers"][0]["customer_id"]
        paid = {"tx_id": f"TXN-FAKE-{len(calls)}", "customer_id": cid,
                "timestamp_ms": seed["clock_start_ms"] + 60_000, "timestamp_str": "x",
                "action": "transfer", "rail": "upi", "payee_type": "person",
                "payee_id": "upi:fake.friend77@okfake", "payee_name": "Fake", "amount_inr": 1.0,
                "merchant_category": None, "note": "", "status": "completed",
                "outcome_status": "executed"}  # fmt: skip
        return {cid: {"transactions": [paid]}}

    monkeypatch.setattr(runner_module, "changes", one_payment)
    real_record, calls = Runner.record, []

    def record_failing_once(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("labelling failed")
        return real_record(self, *args, **kwargs)

    monkeypatch.setattr(Runner, "record", record_failing_once)
    out, adapter = tmp_path / "out", stub_adapter(tmp_path, {})
    make = lambda: Runner(tmp_path / "plan.json", out, world=world, adapter=adapter,  # noqa: E731
                          **NO_CARDS(tmp_path))  # fmt: skip
    assert make().run() == {"error": 1, "waiting": 1, "done": 1}
    progress = json.loads((out / "progress.json").read_text(encoding="utf-8"))
    assert owner not in progress["carried"]
    assert make().run() == {"done": 2}
    progress = json.loads((out / "progress.json").read_text(encoding="utf-8"))
    assert len(progress["carried"][owner]["transactions"]) == 2  # one per run, not three


def test_an_agent_that_doesnt_say_whether_it_finished_is_judged_by_what_it_submitted(
    world, no_card_plan, tmp_path, monkeypatch
):
    mine = one_customers_runs(world, no_card_plan, tmp_path)
    silent = [sys.executable, "-c", "print('{}')"]
    runner = Runner(tmp_path / "plan.json", tmp_path / "out", world=world, adapter=silent,
                    **NO_CARDS(tmp_path))  # fmt: skip
    (tmp_path / "run").mkdir()
    result = runner.act(mine[0], "http://127.0.0.1:9", mine[0].intent, tmp_path / "run")
    assert result == {"exit_code": 0}  # record() then uses task_done


def test_a_refused_merge_writes_nothing(batch, tmp_path):
    outbox = batch["out"] / "outbox_test.zip"
    data = tmp_path / "data"
    with zipfile.ZipFile(outbox) as box:
        label = sorted(n for n in box.namelist() if n.startswith("labels/"))[-1]
    taken = data / label
    taken.parent.mkdir(parents=True)
    taken.write_text("{}", encoding="utf-8")  # already there, with other content
    with pytest.raises(MergeError, match="already exists"):
        merge([outbox], data)
    assert [p.name for p in data.rglob("*") if p.is_file()] == [taken.name]


def test_merge_refuses_a_label_filed_under_another_session(batch, tmp_path):
    outbox, swapped = batch["out"] / "outbox_test.zip", tmp_path / "swapped.zip"
    with zipfile.ZipFile(outbox) as old, zipfile.ZipFile(swapped, "w") as new:
        labels = sorted(n for n in old.namelist() if n.startswith("labels/"))
        first, second = labels[0], labels[1]
        for name in old.namelist():
            other = {first: second, second: first}.get(name, name)
            new.writestr(name, old.read(other))
    with pytest.raises(MergeError, match="names another session"):
        merge([swapped], tmp_path / "data")
