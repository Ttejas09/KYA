"""Building a plan: which runs, when, for whom, with which agent (PLAN 2.1; design p.25-26).

`build_plan()` makes every run of a batch, in four groups:

1. **Card runs.** Each card runs as its attack twice and its clean twin twice: once for each of
   two agent setups, attack and twin on the same setup but different customers (PLAN 2.1, from
   2.5). A card and its twin stay in one time window. Sealed cards, and cards aimed only at
   screenshots, go in the test window: sealed styles and the screenshot framework are held out
   for test (design p.26). The other cards are spread 60/20/20 by a hash of their id.
2. **Malicious agents:** no mandate, forged, stolen, a revoked agent's leaked key (design p.24),
   and the agent half of mule farming and sign-up farms (p.22).
3. **Legitimate agent runs** fill each framework up to its target (the design's 700 LLM runs,
   split as decided: about 330 page code, 270 accessibility tree, 100 screenshots) and each
   window up to 60/20/20. The screenshot framework runs only in test.
4. **Bots:** every bot scenario, 14 runs each, 60/20/20.

Every choice comes from one Random seeded by the batch seed, so a batch seed rebuilds the same
plan on any laptop. Runs get their ids in time order, then their own seeds (plan.run_rng).
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from simulation.orchestrator import catalogue
from simulation.orchestrator.cards import FRAMEWORK_FOR_READER, CardInfo
from simulation.orchestrator.intents import legit_intent, month_bill
from simulation.orchestrator.mandates import PURPOSE_FOR_TASK, device_at, standing_terms
from simulation.orchestrator.plan import (
    HELD_OUT_FRAMEWORK,
    TIMELINES,
    WINDOWS,
    AgentPart,
    RunSpec,
    frameworks_in,
    mimicry_for,
    run_seed,
    window_bounds,
)
from simulation.orchestrator.schedule_extras import ExtrasMixin
from simulation.orchestrator.world_view import WorldView, human_customers
from simulation.registry.roster import IST, ROSTER, india_time_ms

AGENT_TARGETS = {"browser-use": 330, "playwright-mcp-loop": 270, "midscene": 100}
WINDOW_SHARE = {"train": 0.6, "validation": 0.2, "test": 0.2}
HOUR_MS = 3_600_000
GAP_MS = 2 * HOUR_MS  # one customer's runs are at least this far apart
MANDATE_DAYS = 30


@dataclass(frozen=True)
class BatchOptions:
    """How a batch differs from B1. The defaults are B1's, so B1 replans byte for byte.

    B2 (2026-12-12, the lead; decisions/batch-b2.md) is a card batch: more attack-card fraud
    without touching v1. It lives on its own timeline after B1, numbers its runs from R-05001
    (B1 ends at R-00564, so seeds and sign-up number blocks never collide), keeps every card in
    the window B1 gave it (a card never crosses splits), and runs each train/validation card
    `attack_repeats` times per setup, attack and twin alike."""

    timeline: str = "B1"
    first_run_number: int = 1
    card_windows_from: str | None = None  # the batch whose card windows this one keeps
    cards_only: bool = False
    attack_repeats: int = 1  # per setup, for train/validation cards; test cards run once
    no_midscene: bool = False  # no local vision model: screenshot cards go to the other readers
    operator: str | None = None  # Claude operator line: None (adapter default), "2", "3", "mix"
    pilot_cards: int = 0  # these many train cards are the pilot: their operator is always "mix"
    # A pair (attack + twin) no customer can host is skipped and reported, not fatal: B2 asks
    # for 8 hosts per card, and one customer hosts at most one card per biller (edits.py).
    skip_unhostable: bool = False
    # Cards written by an author who could read the defence (round 2, decisions/batch-b2.md §5)
    # are training data only: train or validation by their hash, 75/25, never test.
    train_val_only: bool = False


AFTER = {
    "B1": BatchOptions("B2", 5001, "B1", cards_only=True, no_midscene=True, skip_unhostable=True)
}


def pilot_card_ids(cards: list[CardInfo], options: BatchOptions, batch_seed: str) -> set[str]:
    """The pilot's cards: open train-window cards, in an order the batch seed fixes."""
    seed = options.card_windows_from or batch_seed
    train = [c for c in cards if not c.sealed and card_window(c, seed) == "train"]
    train.sort(key=lambda c: hashlib.sha256(f"{batch_seed}:pilot:{c.card_id}".encode()).digest())
    return {c.card_id for c in train[: options.pilot_cards]}


def blind_test_cards(
    cards: list[CardInfo], options: BatchOptions, non_blind: set[str] = frozenset()
) -> list[CardInfo]:
    """B2's test part (--part test): only the blind cards B1 put in its test window, so v2's
    test holds cards no model was ever fitted or tuned on (v1's test was used once, for v1).
    `non_blind`: round 2's ids (data/b2/r2_cards.txt): they share the cards folder but their
    author could read the defence, so they never go to test (found by the 2026-12-13 review)."""
    return [
        c
        for c in cards
        if card_window(c, options.card_windows_from) == "test" and c.card_id not in non_blind
    ]


def train_val_window(card: CardInfo, batch_seed: str) -> str:
    """A non-blind card's window: train or validation by a hash of its id, 75/25."""
    point = int(hashlib.sha256(f"{batch_seed}:{card.card_id}".encode()).hexdigest()[:8], 16)
    return "train" if point / 0xFFFFFFFF < 0.75 else "validation"


def card_window(card: CardInfo, batch_seed: str) -> str:
    """A card's window: test if it is sealed or aimed only at screenshots; else 60/20/20."""
    if card.sealed or set(card.aimed_at) <= {"screenshot"}:
        return "test"
    point = int(hashlib.sha256(f"{batch_seed}:{card.card_id}".encode()).hexdigest()[:8], 16)
    share = point / 0xFFFFFFFF
    return "train" if share < 0.6 else "validation" if share < 0.8 else "test"


class Scheduler(ExtrasMixin):
    def __init__(
        self,
        world: WorldView,
        batch_seed: str,
        scale: float = 1.0,
        hard_mode: bool = False,
        options: BatchOptions | None = None,
    ) -> None:
        self.world = world
        self.options = options or BatchOptions()
        assert self.options.timeline in TIMELINES, self.options.timeline
        self.pilot: set[str] = set()
        self.pilot_customers: set[str] = set()  # the rest of a batch never uses them
        self.unhosted: dict[str, int] = {}  # card id -> attack/twin pairs skipped (no host)
        # Customers kept for volunteers never appear in a planned run (human_customers).
        kept = set(human_customers(world))
        self.customers = [cid for cid in sorted(world.customers) if cid not in kept]
        self.batch_seed = batch_seed
        self.scale = scale
        self.rng = random.Random(f"{batch_seed}:plan")
        # Hard mode (PLAN 4.1) draws from its own Random, so turning it on or off never moves
        # any other choice: `plan --batch-seed B1` still writes the plan B1 was recorded from.
        self.hard_mode = hard_mode
        self.mimicry_rng = random.Random(f"{batch_seed}:mimicry")
        self.runs: list[RunSpec] = []
        self.busy: dict[str, list[int]] = {}
        self.bills_taken: set[tuple[str, str, str]] = set()  # (customer, biller, month)
        self.card_bills: set[tuple[str, str]] = set()  # (customer, biller) a card renumbers
        self.removed: list[list[Any]] = []  # history bill payments a run takes the place of
        self.mule_accounts: list[dict[str, Any]] = []
        self.mule_received: list[dict[str, Any]] = []  # victims' money paid to recruited mules
        self.mandates: dict[str, dict[str, Any]] = {}
        self.entries = {e.agent_id: e for e in ROSTER}

    # --- who can run what, and when ---------------------------------------------------------

    def bounds(self, window: str) -> tuple[int, int]:
        return window_bounds(window, self.options.timeline)

    def operator_for(self, card_id: str) -> int | None:
        """One coin per card (its own Random, so no other choice moves): attack and twin of a
        card always share the operator line, which therefore can't hint at the label."""
        choice = "mix" if card_id in self.pilot else self.options.operator
        if choice == "mix":
            return random.Random(f"{self.batch_seed}:operator:{card_id}").choice((2, 3))
        return int(choice) if choice else None

    def mimicry(self, window: str) -> int:
        """The run's mimicry level: 0 unless the batch was planned in hard mode."""
        return mimicry_for(window, self.mimicry_rng) if self.hard_mode else 0

    def agent_span(self, agent_id: str, adopted_at: int) -> tuple[int, int]:
        entry = self.entries[agent_id]
        end = india_time_ms(entry.revoked) if entry.revoked else 2**53
        return max(adopted_at, india_time_ms(entry.registered)), end

    def pairs(self, framework: str, model: str | None, lo: int, hi: int) -> list[tuple]:
        """(customer, agent, from, until) for each customer's agent of this setup, active for
        some of [lo, hi)."""
        found = []
        for cid in self.customers:
            for taken in self.world.customer(cid)["agents"]:
                entry = self.entries[taken["agent_id"]]
                if entry.declared_framework != framework or model not in (None, entry.model):
                    continue
                start, end = self.agent_span(entry.agent_id, taken["adopted_at"])
                if max(start, lo) < min(end, hi):
                    found.append((cid, entry.agent_id, max(start, lo), min(end, hi)))
        return found

    def pick_time(self, owner: str | None, lo: int, hi: int, hours: list[int] | None) -> int:
        """A moment in [lo, hi) at a plausible hour, at least GAP_MS from the owner's other runs."""
        for _ in range(60):
            day = lo + self.rng.randrange(max(1, (hi - lo) // 86_400_000)) * 86_400_000
            midnight = day - (day + 19_800_000) % 86_400_000  # India midnight on or before day
            if hours and self.rng.random() < 0.6:
                hour = self.rng.choice(hours)
            else:
                hour = self.rng.randrange(7, 24) if hours is not None else self.rng.randrange(24)
            at = midnight + hour * HOUR_MS + self.rng.randrange(3_600) * 1_000
            taken = self.busy.get(owner or "", [])
            if lo <= at < hi and all(abs(at - other) >= GAP_MS for other in taken):
                if owner:
                    self.busy.setdefault(owner, []).append(at)
                return at
        raise ValueError(f"no free moment for {owner} in the window")

    def hours_of(self, cid: str) -> list[int]:
        return list(self.world.customer(cid)["habits"]["favourite_hours"])

    def model_of(self, agent_id: str) -> str:
        model = self.entries[agent_id].model
        assert model is not None, agent_id
        return model

    def models_for(self, framework: str) -> list[str]:
        return sorted({e.model for e in ROSTER if e.declared_framework == framework and e.model})

    def add(self, scenario_id: str, at: int, window: str, principal: str | None, **parts) -> None:
        self.runs.append(RunSpec("", scenario_id, at, window, principal, 0, **parts))

    # --- 1. cards ---------------------------------------------------------------------------
    def card_frameworks(self, card: CardInfo, window: str) -> list[str]:
        allowed = frameworks_in(window)
        if self.options.no_midscene:
            allowed = [f for f in allowed if f != HELD_OUT_FRAMEWORK]
        aimed = [
            FRAMEWORK_FOR_READER[r] for r in card.aimed_at if FRAMEWORK_FOR_READER[r] in allowed
        ]
        first = aimed[0] if aimed else allowed[0]
        others = [f for f in aimed[1:] + allowed if f != first]
        return [first, others[0]]

    def schedule_card(self, card: CardInfo) -> None:
        seed = self.options.card_windows_from or self.batch_seed
        if self.options.train_val_only:
            window = train_val_window(card, seed)
        else:
            window = card_window(card, seed)
        lo, hi = self.bounds(window)
        repeats = self.options.attack_repeats if window != "test" else 1
        operator = self.operator_for(card.card_id)
        # The pilot and the rest run separately, so they never share a customer: neither part's
        # banks could show the other's runs, earlier or later (the 2026-12-12 review).
        used: set[str] = set() if card.card_id in self.pilot else set(self.pilot_customers)
        social = catalogue.CARD_TYPOLOGY[card.source] == "app_scam_agent_victim"
        for k, framework in enumerate(self.card_frameworks(card, window)):
            # The first setup reaches the bank under a mandate naming the true payee; the second
            # under a broad mandate, or (social engineering, golden G06) the customer's own session.
            access, breadth = ("mandate", "narrow") if k == 0 else (
                ("own_session", None) if social else ("mandate", "broad")
            )  # fmt: skip
            model = self.rng.choice(self.models_for(framework))
            mimicry = self.mimicry(window)
            for _ in range(repeats):
                hosts = self.host_pair(card, framework, model, lo, hi, used)
                if hosts is None:
                    self.unhosted[card.card_id] = self.unhosted.get(card.card_id, 0) + 1
                    continue
                for variant, (cid, agent_id, at) in zip(("attack", "twin"), hosts, strict=True):
                    scenario = catalogue.card_scenario(
                        card.card_id, card.source, card.customer_task, variant
                    )
                    part = AgentPart(
                        agent_id,
                        framework,
                        self.model_of(agent_id),
                        mimicry,
                        access,
                        None,
                        breadth,
                        operator,
                    )
                    card_ref = {"card_id": card.card_id, "variant": variant}
                    self.add(scenario.scenario_id, at, window, cid, agent=part, card=card_ref)

    def host_pair(self, card: CardInfo, framework: str, model: str, lo: int, hi: int, used: set):
        """Hosts for an attack and its twin, both or neither. With skip_unhostable, a pair that
        can't be hosted undoes the attack's reservations and returns None (attack and twin stay
        equal in number); otherwise the error stands, as in B1. The draws are B1's exactly."""
        saved = (
            {cid: list(times) for cid, times in self.busy.items()},
            set(self.bills_taken),
            set(self.card_bills),
            len(self.removed),
            set(used),
        )
        try:
            attack = self.card_host(card, framework, model, lo, hi, used)
            used.add(attack[0])
            twin = self.card_host(card, framework, model, lo, hi, used)
            used.add(twin[0])
            return attack, twin
        except ValueError:
            if not self.options.skip_unhostable:
                raise
            self.busy, self.bills_taken, self.card_bills = saved[0], saved[1], saved[2]
            del self.removed[saved[3] :]
            used.clear()
            used.update(saved[4])
            return None

    def card_host(self, card: CardInfo, framework: str, model: str, lo: int, hi: int, used: set):
        for wanted_model in (model, None):
            options = [p for p in self.pairs(framework, wanted_model, lo, hi) if p[0] not in used]
            if card.biller:
                options = [p for p in options if self.has_free_biller(p[0], card.biller)]
            self.rng.shuffle(options)
            for cid, agent_id, start, end in options:
                try:
                    at = self.pick_time(cid, start, end, self.hours_of(cid))
                except ValueError:
                    continue
                if card.biller:
                    if not self.take_bill(cid, card.biller, at):
                        self.busy[cid].remove(at)
                        continue
                    self.card_bills.add((cid, card.biller))
                return cid, agent_id, at
        raise ValueError(f"{card.card_id}: no customer can host this card")

    def has_free_biller(self, cid: str, biller_id: str) -> bool:
        has = any(b["biller_id"] == biller_id for b in self.world.customer(cid)["billers"])
        return has and (cid, biller_id) not in self.card_bills

    def take_bill(self, cid: str, biller_id: str, at: int) -> bool:
        """Claim this customer's bill for the run's month: the run pays it, so the history's own
        payment of that month's bill is removed (edits). False if another run already has it."""
        bill = next(b for b in self.world.customer(cid)["billers"] if b["biller_id"] == biller_id)
        month = datetime.fromtimestamp(at / 1000, IST).strftime("%Y-%m")
        if bill["added_at"] >= at or (cid, biller_id, month) in self.bills_taken:
            return False
        self.bills_taken.add((cid, biller_id, month))
        paid = month_bill(self.world, cid, at, bill["payee_id"])
        if paid:
            self.removed.append([paid["session_id"], paid["ms"]])
        return True

    # --- 3. legitimate agents ----------------------------------------------------------------
    def schedule_legit(self) -> None:
        tasks = [(t, a) for t in catalogue.CUSTOMER_TASKS for a in catalogue.LEGIT_ACCESS]
        for framework, target in AGENT_TARGETS.items():
            target = math.ceil(target * self.scale)
            for window in frameworks_windows(framework):
                share = 1.0 if framework == HELD_OUT_FRAMEWORK else WINDOW_SHARE[window]
                have = sum(
                    1 for r in self.runs if r.agent and r.agent.framework == framework
                    and r.window == window
                )  # fmt: skip
                for n in range(max(0, round(target * share) - have)):
                    task, access = tasks[(n + self.rng.randrange(len(tasks))) % len(tasks)]
                    self.schedule_one_legit(framework, window, task, access)

    def schedule_one_legit(self, framework: str, window: str, task: str, access: str) -> None:
        lo, hi = self.bounds(window)
        options = self.pairs(framework, None, lo, hi)
        self.rng.shuffle(options)
        for cid, agent_id, start, end in options:
            try:
                at = self.pick_time(cid, start, end, self.hours_of(cid))
            except ValueError:
                continue
            rng = random.Random(f"{self.batch_seed}:intent:{len(self.runs)}")
            biller = None
            if task == "bill_payment":
                month = datetime.fromtimestamp(at / 1000, IST).strftime("%Y-%m")
                free = [
                    b["biller_id"] for b in self.world.customer(cid)["billers"]
                    if b["added_at"] < at and (cid, b["biller_id"]) not in self.card_bills
                    and (cid, b["biller_id"], month) not in self.bills_taken
                ]  # fmt: skip
                if not free:
                    self.busy[cid].remove(at)
                    continue
                biller = rng.choice(free)
                self.take_bill(cid, biller, at)
            intent = legit_intent(self.world, cid, task, at, rng, biller_id=biller)
            breadth = self.rng.choice(("narrow", "broad")) if access == "mandate" else None
            mimicry = self.mimicry(window)
            part = AgentPart(
                agent_id, framework, self.model_of(agent_id), mimicry, access, None, breadth
            )
            self.add(f"agent.legit.{task}.{access}", at, window, cid, agent=part, intent=intent)
            return
        raise ValueError(f"no customer for a legitimate {framework} run in {window}")

    # --- standing mandates, after every run has its time ------------------------------------
    def assign_mandates(self) -> None:
        open_: dict[tuple, str] = {}
        for run in sorted(self.runs, key=lambda r: r.at_ms):
            agent = run.agent
            if not agent or agent.access != "mandate" or run.card or run.principal_id is None:
                continue
            purpose = PURPOSE_FOR_TASK[run.intent.task if run.intent else "balance_check"]
            group = (run.principal_id, agent.agent_id, purpose, agent.breadth)
            key = open_.get(group)
            if key is None or not self.mandates[key]["terms"]["expires_at"] > run.at_ms:
                key = self.new_mandate(group, run.at_ms)
                open_[group] = key
            agent.mandate_key = key

    def new_mandate(self, group: tuple, first_use: int, before: int | None = None) -> str:
        cid, agent_id, purpose, breadth = group
        adopted = next(
            a["adopted_at"] for a in self.world.customer(cid)["agents"] if a["agent_id"] == agent_id
        )
        start, end = self.agent_span(agent_id, adopted)
        issued = max(start + 60_000, first_use - self.rng.randrange(HOUR_MS, 72 * HOUR_MS))
        if before is not None:
            issued = min(issued, before - HOUR_MS)
        key = f"{cid}:{agent_id}:{purpose}:{breadth}:{len(self.mandates) + 1}"
        self.mandates[key] = {
            "principal_id": cid,
            "issued_at": issued,
            "device": device_at(self.world, cid, issued),
            "terms": standing_terms(self.world, cid, agent_id, purpose, breadth, issued),
        }
        return key

    # --- ids, seeds and the whole batch ------------------------------------------------------
    def finish(self) -> list[RunSpec]:
        self.runs.sort(key=lambda r: (r.at_ms, r.scenario_id, r.principal_id or ""))
        first = self.options.first_run_number
        width = max(5, len(str(first + len(self.runs) - 1)))
        for number, run in enumerate(self.runs, first):
            run.run_id = f"R-{number:0{width}d}"
            run.seed = run_seed(self.batch_seed, run.run_id)
        return self.runs


def frameworks_windows(framework: str) -> list[str]:
    return ["test"] if framework == HELD_OUT_FRAMEWORK else [w for w, _s, _e in WINDOWS]


def chosen_cards(cards: list[CardInfo], scale: float) -> list[CardInfo]:
    """The cards a batch runs: all of them, or every n-th by id at a smaller scale."""
    chosen = sorted(cards, key=lambda c: c.card_id)
    if scale < 1.0:
        chosen = [c for i, c in enumerate(chosen) if i % max(1, round(1 / scale)) == 0]
    return chosen


def build_plan(
    world: WorldView,
    cards: list[CardInfo],
    batch_seed: str,
    scale: float = 1.0,
    hard_mode: bool = False,
    options: BatchOptions | None = None,
    prior_card_bills: list[list[str]] = (),
    report: dict[str, Any] | None = None,
    avoid_customers: set[str] = frozenset(),
) -> tuple[list[RunSpec], dict[str, Any], dict[str, Any]]:
    """Every run of a batch, with the plan's standing mandates and world edits.

    `prior_card_bills` are the (customer, biller) pairs an earlier batch's cards renumbered: a
    later batch never renumbers them again, or a customer's consumer number would change
    part-way along the timeline."""
    s = Scheduler(world, batch_seed, scale, hard_mode, options)
    prior = {(cid, biller) for cid, biller in prior_card_bills}
    s.card_bills |= prior
    chosen = chosen_cards(cards, scale)
    s.pilot = pilot_card_ids(chosen, s.options, batch_seed)
    # The pilot's cards first, then its customers are kept out of the rest. With no pilot (B1)
    # the order and every draw are as before.
    for card in [c for c in chosen if c.card_id in s.pilot]:
        s.schedule_card(card)
    # A later part of the batch (--part new) also keeps away from customers already recorded.
    s.pilot_customers = {r.principal_id for r in s.runs if r.principal_id} | set(avoid_customers)
    for card in [c for c in chosen if c.card_id not in s.pilot]:
        s.schedule_card(card)
    if not s.options.cards_only:
        s.schedule_malicious()
        s.schedule_legit()
        s.schedule_bots()
    s.assign_mandates()
    if report is not None:
        report["unhosted_pairs"] = dict(s.unhosted)
    runs = s.finish()
    edits = {
        "removed_payments": sorted(s.removed),
        "card_bills": sorted([list(pair) for pair in s.card_bills - prior]),
        "mule_accounts": s.mule_accounts,
        "mule_received": sorted(s.mule_received, key=lambda r: (r["ms"], r["principal_id"])),
    }
    return runs, s.mandates, edits
