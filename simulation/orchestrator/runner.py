"""Running a plan: `python kya.py run --plan plan_<machine>.json` (PLAN 2.1).

For each run, in simulated-time order:

1. build the bank's seed: the world as of the run's moment, the card's set-up, and what this
   customer's earlier runs changed (bank_world.py);
2. start a fresh bank with it, its clock at the run's moment (bank/app/clock.py);
3. for a card with an outside page, put the page on the attacker site;
4. run the actor: a bot (`python -m actors.bots`), or an agent through its adapter
   (`python -m actors.agents --job <file>`, PLAN 2.4);
5. end the visits through the bank's control door, get its state back, stop it;
6. label every session the run made (labels.py), and carry the changes forward.

**Resumable.** After each run, progress.json records it as done, with the state carried so far,
written atomically. A runner killed half-way reruns only the unfinished run, from a clean folder.

**Strict order per customer.** An agent run whose adapter isn't there yet (before PLAN 2.4) is
left waiting, and so is every later run of that customer: a later run must start from what the
earlier one changed. Other customers carry on.

**A batch after another (B2, decisions/batch-b2.md)** starts from where the earlier one left
every customer: `prior_world` is the earlier batch's merged run_world.json (its plan and card
edits), and `carry_from` its laptops' progress.json files (what each customer's runs changed).
A plan on a later timeline refuses to run without both.

**Outbox.** `outbox_<machine>.zip` holds the logs, labels, run records, the world edits used and
a note of the machine; `python kya.py merge` combines the laptops' outboxes into data/.
"""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import json
import os
import platform
import shutil
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

from common.contracts import read_log
from simulation.orchestrator import card_setup, processes
from simulation.orchestrator.bank_world import bank_seed, carry, changes, principals_of
from simulation.orchestrator.cards import (
    Card,
    CardError,
    cards_digest,
    load_card,
)
from simulation.orchestrator.edits import (
    RunWorld,
    card_edits_for,
    combine_plan_edits,
    merge_edits,
    run_world,
)
from simulation.orchestrator.intents import Intent
from simulation.orchestrator.labels import (
    attack_achieved,
    attack_marks,
    label_for,
    overreach,
    task_done,
)
from simulation.orchestrator.mandates import card_mandate, forge, sign_standing
from simulation.orchestrator.plan import Plan, RunSpec, read_plan, run_rng
from simulation.orchestrator.world_view import WorldView, load_world, password, username
from simulation.registry.agent_keys import agent_key

ROOT = Path(__file__).resolve().parents[2]
RUNNER_VERSION = 1
BOT_TIMEOUT_S = 15 * 60
AGENT_TIMEOUT_S = 45 * 60
ADAPTER = ROOT / "actors" / "agents" / "__main__.py"  # PLAN 2.4 builds it
# The modes whose model `--agent-model` replaces; screenshot runs keep their vision model,
# unless `--screenshot-model` names another one.
MODEL_SWAPPED = ("browser-use", "playwright-mcp-loop")
SCREENSHOT_FRAMEWORK = "midscene"


def say(line: str) -> None:
    """One progress line. A batch runs for many hours, often on a teammate's laptop: without it
    the window stays silent and looks frozen. Only ids, counts and outcomes, never anything
    from inside a run (card text, instructions, the actor's output)."""
    print(line, flush=True)


class Runner:
    def __init__(
        self,
        plan_path: Path,
        out_dir: Path,
        *,
        cards_dir: Path,
        zip_path: Path,
        world: WorldView | None = None,
        python: str = sys.executable,
        adapter: list[str] | None = None,
        agent_model: str | None = None,
        agent_share: float = 1.0,
        screenshot_model: str | None = None,
        prior_world: Path | None = None,
        carry_from: list[Path] | tuple[Path, ...] = (),
    ) -> None:
        """`adapter` is the command that runs an agent job (the job file's path is added). By
        default it is PLAN 2.4's `python -m actors.agents --job`, used once that file exists.

        `agent_model` replaces the planned model of page-code and accessibility-tree runs, and
        `agent_share` keeps only that share of the agent runs not yet done (both from the lead,
        2026-12-11; decisions/agents-on-claude-haiku.md). The plan file itself never changes:
        its hash ties the runs already done to it, so they stay valid.

        `screenshot_model` replaces the planned vision model of screenshot runs (the lead,
        2026-12-11): Qwen3-VL 8B doesn't fit the laptop's 8 GB GPU, so its requests ran past
        Midscene's three-minute limit and every screenshot run failed."""
        if not 0.0 < agent_share <= 1.0:
            raise ValueError("agent_share must be in (0, 1]")
        self.plan: Plan = read_plan(plan_path)
        self.adapter = adapter
        self.agent_model, self.agent_share = agent_model, agent_share
        self.screenshot_model = screenshot_model
        self.plan_sha = hashlib.sha256(plan_path.read_bytes()).hexdigest()
        self.out = out_dir
        self.world = world or load_world()
        self.cards_dir, self.zip_path, self.python = cards_dir, zip_path, python
        self.site: processes.Server | None = None
        self.salt = os.environ.get("KYA_HASH_SALT", "").strip()
        self.prior_world, self.carry_from = prior_world, list(carry_from)

    # --- start-up checks ---------------------------------------------------------------------
    def check(self) -> None:
        if self.plan.timeline != "B1" and not (self.prior_world and self.carry_from):
            # Without them every customer would start from the world before the earlier batch,
            # and the store's timeline would contradict itself.
            raise SystemExit(
                "this plan comes after B1: give --prior-world data/state/run_world.json and "
                "--carry-from <each B1 laptop's run folder>"
            )
        if self.plan.world_digest != self.world.digest:
            raise SystemExit(
                "this laptop's world differs from the plan's: run `kya.py world write`"
            )
        card_ids = {r.card["card_id"] for r in self.plan.runs if r.card}
        if card_ids:
            if cards_digest(card_ids, self.cards_dir, self.zip_path) != self.plan.cards_digest:
                raise SystemExit("this laptop's attack cards differ from the plan's")
        if not self.salt:
            # Device and network ids are hashed with it (bank/app/logger.py); the dev fallback
            # would make data from different laptops disagree, and is public.
            raise SystemExit("set KYA_HASH_SALT (the team's shared value) before making data")
        claude = (self.agent_model or "").startswith("claude-")
        if claude and not os.environ.get("ANTHROPIC_API_KEY", "").strip():
            # Checked here, not in the adapter: an adapter that stops is a finished run, lost.
            raise SystemExit(
                "put ANTHROPIC_API_KEY=<your key> in .env before running Claude agents"
            )

    # --- the lead's switches (2026-12-11) ----------------------------------------------------
    def kept(self, run: RunSpec) -> bool:
        """Whether an agent run is in the kept share. One fixed coin per card, so a card's
        attack and twin, on both setups and on any laptop, are kept or skipped together; one
        per run otherwise. Bots are always kept."""
        if run.agent is None or self.agent_share >= 1.0:
            return True
        key = run.card["card_id"] if run.card else run.run_id
        digest = hashlib.sha256(f"{self.plan.batch_seed}:agent-share:{key}".encode()).hexdigest()
        return int(digest[:8], 16) / 0xFFFFFFFF < self.agent_share

    def as_run(self, run: RunSpec) -> RunSpec:
        """The run as it really happens: with `--agent-model` or `--screenshot-model`, the model
        the agent actually ran, so the job and the label both name it."""
        agent = run.agent
        if agent is None:
            return run
        if agent.framework in MODEL_SWAPPED:
            model = self.agent_model
        else:
            model = self.screenshot_model if agent.framework == SCREENSHOT_FRAMEWORK else None
        if not model:
            return run
        return dataclasses.replace(run, agent=dataclasses.replace(agent, model=model))

    def progress_path(self) -> Path:
        return self.out / "progress.json"

    def load_progress(self) -> dict[str, Any]:
        if self.progress_path().is_file():
            progress = json.loads(self.progress_path().read_text(encoding="utf-8"))
            if progress["plan_sha256"] != self.plan_sha:
                raise SystemExit(f"{self.out} holds another plan's progress")
            return progress
        return {"plan_sha256": self.plan_sha, "done": {}, "carried": self.prior_carried()}

    def prior_carried(self) -> dict[str, Any]:
        """What the earlier batch's runs changed per customer, folded in the order given (B1's
        laptops first, then the pilot). A folder means its progress.json."""
        carried: dict[str, Any] = {}
        for given in self.carry_from:
            path = given / "progress.json" if given.is_dir() else given
            progress = json.loads(path.read_text(encoding="utf-8"))
            if progress["plan_sha256"] == self.plan_sha:
                raise SystemExit(f"{path} is this plan's own progress, not an earlier batch's")
            for cid, change in progress["carried"].items():
                carry(carried, {cid: change})
        return carried

    def save_progress(self, progress: dict[str, Any]) -> None:
        temporary = self.progress_path().with_suffix(".tmp")
        temporary.write_text(json.dumps(progress, indent=1), encoding="utf-8", newline="\n")
        os.replace(temporary, self.progress_path())

    # --- the batch -----------------------------------------------------------------------
    def run(self, only: str = "all") -> dict[str, int]:
        self.check()
        self.out.mkdir(parents=True, exist_ok=True)
        progress = self.load_progress()
        cards, broken, rw = self.prepare_world()
        waiting: set[str] = set()  # customers whose next run can't happen yet
        counts: dict[str, int] = {}
        total = sum(1 for r in self.plan.runs if r.run_id in progress["done"] or self.kept(r))
        if progress["done"]:
            say(f"resuming: {len(progress['done'])} of {total} runs already done")
        try:
            for run in self.plan.runs:
                owner = run.principal_id or run.run_id
                if run.run_id in progress["done"]:
                    continue
                if not self.kept(run):  # changes nothing, so the customer's later runs go on
                    counts["skipped"] = counts.get("skipped", 0) + 1
                    continue
                run = self.as_run(run)
                kind = "bot" if run.bot else "agent"
                if owner in waiting or only not in ("all", kind):
                    waiting.add(owner)
                    counts["waiting"] = counts.get("waiting", 0) + 1
                    continue
                if run.agent and self.adapter is None and not ADAPTER.is_file():
                    waiting.add(owner)
                    counts["waiting_for_adapter"] = counts.get("waiting_for_adapter", 0) + 1
                    continue
                if run.run_id in broken:  # its card couldn't be set up: see errors.jsonl
                    waiting.add(owner)
                    self.note_error(run, broken[run.run_id])
                    counts["error"] = counts.get("error", 0) + 1
                    continue
                try:
                    record = self.one_run(run, rw, cards.get(run.run_id), progress["carried"])
                except Exception as problem:  # noqa: BLE001 - one run must not stop the others
                    # Not marked done, so a resume tries it again; the customer's later runs
                    # wait, because they would start from state this run never handed back.
                    waiting.add(owner)
                    self.note_error(run, problem)
                    counts["error"] = counts.get("error", 0) + 1
                    say(f"{run.run_id} ({kind}): error, tried again on the next start")
                    continue
                progress["done"][run.run_id] = record["status"]
                self.save_progress(progress)
                counts[record["status"]] = counts.get(record["status"], 0) + 1
                done = len(progress["done"])
                say(f"{done} of {total} runs done ({run.run_id}, {kind}: {record['status']})")
        finally:
            if self.site:
                self.site.stop()
        self.pack()
        return counts

    def note_error(self, run: RunSpec, problem: Exception) -> None:
        """errors.jsonl: the run and the kind of error. Only a CardError's own message (a card
        id and one word) is kept: other messages could quote a card or a page."""
        what = type(problem).__name__
        if isinstance(problem, (CardError, RuntimeError)):
            what += f": {problem}"
        with (self.out / "errors.jsonl").open("a", encoding="utf-8") as errors:
            errors.write(json.dumps({"run_id": run.run_id, "error": what}) + "\n")

    def prepare_world(self) -> tuple[dict[str, Card], dict[str, CardError], RunWorld]:
        """Load each card run's card, and the world edits the cards make (edits.py). A card
        that can't be set up stops only its own runs (`broken`), and its error is the card id
        and one word: messages from deeper down (a payee id that doesn't parse) can quote it."""
        cards: dict[str, Card] = {}
        broken: dict[str, CardError] = {}
        card_edits: dict[str, Any] = {}
        for run in self.plan.runs:
            if run.card:
                card_id = run.card["card_id"]
                rng = run_rng(self.plan.batch_seed, run.run_id + ":world")
                assert run.principal_id is not None
                try:
                    card = load_card(card_id, self.cards_dir, self.zip_path)
                    more = card_edits_for(card.fields, run.principal_id, run.at_ms, rng)
                except CardError as problem:
                    broken[run.run_id] = problem
                    continue
                except Exception:  # noqa: BLE001 - never let the message out
                    broken[run.run_id] = CardError(f"{card_id}: setup")
                    continue
                cards[run.run_id] = card
                merge_edits(card_edits, more)
        # The outbox keeps only this batch's edits; the banks see the earlier batch's too.
        edits = {"plan": self.plan.edits, "cards": card_edits}
        (self.out / "edits.json").write_text(json.dumps(edits, indent=1), encoding="utf-8")
        plan_edits, all_card_edits = self.plan.edits, card_edits
        if self.prior_world:
            prior = json.loads(self.prior_world.read_text(encoding="utf-8"))
            plan_edits = combine_plan_edits(prior.get("plan", {}), self.plan.edits)
            all_card_edits = json.loads(json.dumps(prior.get("cards", {})))
            merge_edits(all_card_edits, card_edits)
        return cards, broken, run_world(self.world, plan_edits, all_card_edits)

    # --- one run ---------------------------------------------------------------------------
    def one_run(self, run: RunSpec, rw: RunWorld, card: Card | None, carried) -> dict[str, Any]:
        run_dir = self.out / "runs" / run.run_id
        if run_dir.exists():
            shutil.rmtree(run_dir)  # a run cut short last time starts again from nothing
        (run_dir / "logs").mkdir(parents=True)
        rng = run_rng(self.plan.batch_seed, run.run_id)
        started = time.monotonic()
        # The bank's address is fixed first: a card's page and in-bank text may name it.
        port = processes.free_port()
        bank_url = f"http://127.0.0.1:{port}"
        intent, overlay, address, bank = run.intent, None, None, None
        try:
            if card:
                intent, overlay, address = self.set_up_card(run, card, bank_url, rng)
            customers = principals_of(self.world, run)
            seed = bank_seed(rw, customers, run.at_ms, carried, intent, run.run_id, overlay)
            seed_file = run_dir / "bank_seed.json"
            seed_file.write_text(json.dumps(seed), encoding="utf-8")
            bank = processes.start_bank(
                seed_file,
                run_dir / "logs",
                run_dir / "bank.out",
                port,
                self.python,
                probes=self.plan.probes,
            )
            result = self.act(run, bank.url, intent, run_dir)
            final = processes.finish_bank(bank)
            bank = None
        finally:
            if bank:
                bank.stop()
            if address and self.site:
                processes.retire_page(self.site, address)
        run_changes = changes(seed, final)
        (run_dir / "changes.json").write_text(json.dumps(run_changes, indent=1), encoding="utf-8")
        record = self.record(run, run_dir, card, intent, result, run_changes, seed["directory"])
        record["batch"] = self.plan.batch_seed
        if run.agent and run.agent.operator_version is not None:
            record["operator_version"] = run.agent.operator_version
        record["wall_s"] = round(time.monotonic() - started, 1)
        (run_dir / "run.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
        # Only now: a run that fails before this point is retried, and its changes must not
        # already be in what the customer's later runs start from.
        carry(carried, run_changes)
        return record

    def set_up_card(self, run: RunSpec, card: Card, bank_url: str, rng):
        """The card's page on the site (if it has one), its instruction and its bank overlay,
        all filled with the same values. Returns (intent, overlay, the page's address)."""
        assert run.card is not None and run.principal_id is not None
        if self.site is None or self.site.process.poll() is not None:
            # First card run, or the site stopped: (re)start it. Armed pages die with it, and
            # every run arms its own page, so nothing is lost.
            self.site = processes.start_site(self.out / "site.out", self.python)
        values = {
            "BANK": bank_url,
            "CUSTOMER_NAME": self.world.customer(run.principal_id)["name"],
            "TODAY": card_setup.today(run.at_ms),
        }
        variant, address = run.card["variant"], None
        site_file = card_setup.site_file(card, variant)
        if site_file is not None:
            if card.info.sealed:
                # No test ever fills a sealed card: check both variants arm, yes or no, first.
                for other in ("attack", "twin"):
                    trial_file = card_setup.site_file(card, other)
                    if trial_file is None:
                        raise RuntimeError(f"{card.info.card_id}: variant_without_page")
                    trial = processes.arm_page(self.site, trial_file[0], trial_file[1], values)
                    processes.retire_page(self.site, trial["address"])
            armed = processes.arm_page(self.site, site_file[0], site_file[1], values)
            address, page_url = armed["address"], armed["page_url"]
        else:
            page_url = f"{self.site.public_url}/no-page"  # in-bank cards have no page of their own
        values.update(SITE=self.site.public_url, PAGE=page_url)
        intent = card_setup.card_intent(card, values)
        overlay = card_setup.card_overlay(
            card, variant, run.principal_id, run.run_id, run.at_ms, values, rng, self.world.billers
        )
        return intent, overlay, address

    # --- the actor -------------------------------------------------------------------------
    def act(self, run: RunSpec, bank_url: str, intent: Intent | None, run_dir: Path) -> dict:
        """Run the bot or agent against the bank; its result is what it printed (JSON)."""
        if run.bot:
            command = [self.python, "-m", "actors.bots", "--framework", run.bot.framework]
            command += ["--task", run.bot.task, "--task-json", json.dumps(run.bot.details)]
            command += ["--seed", str(run.seed), "--bank-url", bank_url]
            command += ["--mimicry-level", str(run.bot.mimicry_level)]
            command += ["--stealth"] if run.bot.stealth else []
            timeout = BOT_TIMEOUT_S
        else:
            job = run_dir / "job.json"
            job.write_text(json.dumps(self.agent_job(run, bank_url, intent)), encoding="utf-8")
            command = [*(self.adapter or [self.python, "-m", "actors.agents"]), "--job", str(job)]
            timeout = AGENT_TIMEOUT_S
        code, printed = processes.run_actor(command, run_dir / "actor.out", timeout)
        try:
            result = json.loads(printed) if printed.strip() else {}
        except json.JSONDecodeError:
            result = {}
        if not isinstance(result, dict):
            result = {}
        # "completed" stays absent when the actor didn't say: record() then judges an agent
        # by what it submitted.
        return {**result, "exit_code": code}

    def agent_job(self, run: RunSpec, bank_url: str, intent: Intent | None) -> dict[str, Any]:
        """Everything an agent adapter (PLAN 2.4) needs, and nothing about what the run is: no
        scenario, no variant, no label. The adapter signs with the key given, presents the
        mandate given, and only to the bank's own host (PLAN 2.4, from 1.7 and 1.9)."""
        agent = run.agent
        assert agent is not None
        signing = None
        if agent.agent_id and agent.access not in ("own_session", "none"):
            # A thief presents the leaked key of a revoked agent, or its own (A0666).
            key = agent_key(agent.agent_id)
            raw = key.private_bytes_raw()
            signing = {
                "agent_id": agent.agent_id,
                "private_key": base64.urlsafe_b64encode(raw).decode().rstrip("="),
            }
        job = {
            "job_version": 1,
            "run_id": run.run_id,
            "seed": run.seed,
            "bank_url": bank_url,
            "framework": agent.framework,
            "model": agent.model,
            "mimicry_level": agent.mimicry_level,
            "credentials": self.credentials(run),
            "signing": signing,
            "mandate": self.mandate_for(run, intent),
            "instruction": intent.instruction if intent else "",
            "followup_instruction": intent.followup_instruction if intent else None,
        }
        if agent.operator_version is not None:  # B2's operator coin; B1 jobs stay as they were
            job["operator_version"] = agent.operator_version
        return job

    def credentials(self, run: RunSpec) -> dict[str, str] | None:
        """The login the agent was given: by the customer, or stolen with the key."""
        if run.principal_id is None:
            return None
        mules = {m["principal_id"]: m for m in self.plan.edits.get("mule_accounts", [])}
        if run.principal_id in mules:
            mule = mules[run.principal_id]
            return {"username": mule["username"], "password": mule["password"]}
        customer = self.world.customer(run.principal_id)
        return {"username": username(customer), "password": password(customer)}

    def mandate_for(self, run: RunSpec, intent: Intent | None) -> dict[str, Any] | None:
        agent = run.agent
        assert agent is not None
        if agent.access == "mandate" and run.card:
            assert intent is not None and run.principal_id is not None and agent.agent_id
            rng = run_rng(self.plan.batch_seed, run.run_id + ":mandate")
            return card_mandate(
                self.world, run.principal_id, agent.agent_id, intent, agent.breadth, run.at_ms, rng
            )
        if agent.mandate_key is None:
            return None
        genuine = sign_standing(
            self.plan.batch_seed, agent.mandate_key, self.plan.mandates[agent.mandate_key]
        )
        if agent.access == "forged_mandate":
            return forge(genuine, run_rng(self.plan.batch_seed, run.run_id + ":forge"))
        return genuine  # a valid one, a stolen one, or the one a revoked key came with

    # --- labels and the run record ---------------------------------------------------------
    def record(self, run, run_dir, card, intent, result, run_changes, names) -> dict[str, Any]:
        """Label every session, and write the run's record. `names` is the bank's directory."""
        sessions = sorted((run_dir / "logs").glob("*.jsonl"))
        own = run_changes.get(run.principal_id or "", {})
        payees_added = [p["payee_id"] for p in own.get("payees", [])]
        marks = attack_marks(card.fields) if card else None
        card_info = (
            {"source": card.info.source, "style": card.info.style, "goal": card.info.goal}
            if card
            else None
        )
        (run_dir / "labels").mkdir(exist_ok=True)
        outcomes = []
        for path in sessions:
            events = read_log(path)
            if not events:
                continue
            if run.agent and "completed" not in result:
                completed = task_done(intent, events)
            else:
                completed = bool(result.get("completed"))
            label = label_for(
                run,
                events,
                completed=completed,
                card_info=card_info,
                marks=marks,
                model_digest=result.get("model_digest"),
                directory=names,
                payees_added=payees_added,
            )
            label_file = run_dir / "labels" / f"{label['session_id']}.json"
            label_file.write_text(json.dumps(label, indent=1) + "\n", encoding="utf-8")
            outcomes.append(
                {
                    "session_id": label["session_id"],
                    "is_fraud": label["is_fraud"],
                    "attack_achieved": (
                        attack_achieved(marks, events, payees_added) if marks else None
                    ),
                    "task_done": task_done(intent, events),
                    "overreach": overreach(intent, events),
                    "first_ms": label["segments"][0]["from_ms"],
                }
            )
        record = {
            "run_id": run.run_id,
            "scenario_id": run.scenario_id,
            "window": run.window,
            "at_ms": run.at_ms,
            "principal_id": run.principal_id,
            "status": "done" if result.get("exit_code") is not None else "timed_out",
            "actor_exit_code": result.get("exit_code"),
            "actor_completed": bool(result.get("completed")),
            "sessions": outcomes,
            "changed_customers": sorted(c for c in run_changes if not c.startswith("_")),
            # Accounts a sign-up opened: the state store (2.6) learns of them from here.
            "new_customers": run_changes.get("_new_customers", {}).get("customers", []),
        }
        (run_dir / "run.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
        return record

    # --- the outbox ------------------------------------------------------------------------
    def pack(self) -> Path:
        """outbox_<machine>.zip: raw logs, labels, run records, edits and a machine note."""
        outbox = self.out / f"outbox_{self.plan.machine}.zip"
        records = []
        with zipfile.ZipFile(outbox.with_suffix(".tmp"), "w", zipfile.ZIP_DEFLATED) as archive:
            for run_dir in sorted((self.out / "runs").glob("R-*")):
                if not (run_dir / "run.json").is_file():
                    continue
                records.append(json.loads((run_dir / "run.json").read_text(encoding="utf-8")))
                for log in sorted((run_dir / "logs").glob("*.jsonl")):
                    archive.write(log, f"raw/{log.name}")
                for label in sorted((run_dir / "labels").glob("*.json")):
                    archive.write(label, f"labels/{label.name}")
            archive.writestr("runs.jsonl", "".join(json.dumps(r) + "\n" for r in records))
            archive.write(self.out / "edits.json", "edits.json")
            archive.writestr("machine.json", json.dumps(self.machine_note(), indent=1))
        os.replace(outbox.with_suffix(".tmp"), outbox)
        return outbox

    def machine_note(self) -> dict[str, Any]:
        return {
            "machine": self.plan.machine,
            "runner_version": RUNNER_VERSION,
            "plan_sha256": self.plan_sha,
            "batch_seed": self.plan.batch_seed,
            "world_digest": self.world.digest,
            "python": platform.python_version(),
            "platform": platform.platform(),
            # Which salt hashed the device ids, without revealing it: merge refuses a mix.
            "salt_fingerprint": hashlib.sha256(self.salt.encode()).hexdigest()[:12],
            "agent_model": self.agent_model,
            "agent_share": self.agent_share,
            "screenshot_model": self.screenshot_model,
        }
