"""The run plan: what every run will be, written before anything runs (PLAN 2.1).

A plan lists runs in simulated-time order. `python kya.py plan` writes one file per laptop,
`plan_<machine>.json`, and `python kya.py run --plan <file>` runs one of them.

Three rules make the plan safe to split across laptops:

1. **Each run has its own seeded Random,** `random.Random(f"{batch_seed}:{run_id}")`, never a
   shared one (PLAN 2.1, from 1.7): two runs drawing from one seed would issue mandates with the
   same id and nonce.
2. **A customer's runs all go to one laptop,** in time order, because each run starts from what
   the customer's earlier runs left behind (bank_world.py). Different customers never share
   state, so laptops never need to talk to each other.
3. **The plan names the world and the cards it was made from** (their digests). A laptop whose
   world or cards differ refuses to run, rather than record sessions nobody can rebuild.

A card run holds only the card's id and variant. Its instruction, payees and amounts are read
from the card when the run starts (cards.py), so no card text sits in a plan file.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from simulation.orchestrator.intents import Intent
from simulation.registry.roster import india_time_ms

PLAN_VERSION = 1
# The design's split on the simulated timeline, test last (p.26, "about 60/20/20"): 36, 12 and
# 12 days. The dataset builder (PLAN 2.15) assigns the splits; the plan puts each run in the
# window its split will be, so held-out runs can be placed in test from the start.
WINDOWS = (
    ("train", "2026-11-01 00:00", "2026-12-07 00:00"),
    ("validation", "2026-12-07 00:00", "2026-12-19 00:00"),
    ("test", "2026-12-19 00:00", "2027-01-01 00:00"),
)
# B2, the card batch (2026-12-12, the lead): the same 36/12/13-day windows, after B1's last day.
# Nothing of B2 happens before 1 Jan 2027, so the point-in-time store shows v1's sessions exactly
# what it showed them before B2 existed (v1's frozen results can't move).
WINDOWS_B2 = (
    ("train", "2027-01-01 00:00", "2027-02-06 00:00"),
    ("validation", "2027-02-06 00:00", "2027-02-18 00:00"),
    ("test", "2027-02-18 00:00", "2027-03-03 00:00"),
)
TIMELINES = {"B1": WINDOWS, "B2": WINDOWS_B2}
AGENT_FRAMEWORKS = ("browser-use", "playwright-mcp-loop", "midscene")
HELD_OUT_FRAMEWORK = "midscene"  # the screenshot reader: test only (design p.26)


def window_bounds(name: str, timeline: str = "B1") -> tuple[int, int]:
    """A window's [start, end) in milliseconds, on a batch's timeline."""
    for window, start, end in TIMELINES[timeline]:
        if window == name:
            return india_time_ms(start), india_time_ms(end)
    raise ValueError(f"no window called {name!r}")


def frameworks_in(window: str) -> list[str]:
    """The agent frameworks that may run in a window: the held-out one only in test."""
    return [f for f in AGENT_FRAMEWORKS if window == "test" or f != HELD_OUT_FRAMEWORK]


def mimicry_for(window: str, rng: random.Random) -> int:
    """Assign hard-mode mimicry 0-2 in train/validation and 0-3 (level 3 test-only) in test."""
    levels = (0, 1, 2, 3) if window == "test" else (0, 1, 2)
    return rng.choice(levels)


@dataclass
class BotPart:
    """A scripted bot: which one, and the task details it is handed (actors/bots TaskSpec)."""

    framework: str
    stealth: bool
    task: str
    details: dict[str, Any]
    mimicry_level: int = 0


@dataclass
class AgentPart:
    """An LLM agent. framework and model are the truth for the label, never the card's claim.

    `agent_id` is whose signing key the requests carry (None: unsigned). `mandate_key` names a
    standing mandate: runs with the same key present the same signed mandate, so the mandate's
    period and daily counters add up across them (design p.15).
    """

    agent_id: str | None
    framework: str
    model: str
    mimicry_level: int
    access: str
    mandate_key: str | None = None
    breadth: str | None = None  # "narrow": named payees only; "broad": any payee in scope
    # The Claude operator line's version (actors/agents/models.py). None: the adapter's default.
    # A card's attack and twin always get the same one, so it can never hint at the label.
    operator_version: int | None = None


@dataclass
class RunSpec:
    run_id: str
    scenario_id: str
    at_ms: int
    window: str
    principal_id: str | None
    seed: int
    bot: BotPart | None = None
    agent: AgentPart | None = None
    intent: Intent | None = None
    card: dict[str, str] | None = None  # {"card_id": ..., "variant": "attack" | "twin"}

    def to_json(self) -> dict[str, Any]:
        data = asdict(self)
        data["intent"] = self.intent.to_json() if self.intent else None
        # Written only when set, so a B1 plan is still written byte for byte as recorded.
        if data["agent"] and data["agent"]["operator_version"] is None:
            del data["agent"]["operator_version"]
        return data

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> RunSpec:
        return cls(
            **{
                **data,
                "bot": BotPart(**data["bot"]) if data["bot"] else None,
                "agent": AgentPart(**data["agent"]) if data["agent"] else None,
                "intent": Intent.from_json(data["intent"]) if data["intent"] else None,
            }
        )


@dataclass
class Plan:
    batch_seed: str
    machine: str
    world_digest: str
    cards_digest: str
    runs: list[RunSpec]
    mandates: dict[str, dict[str, Any]] = field(default_factory=dict)
    edits: dict[str, Any] = field(default_factory=dict)
    timeline: str = "B1"
    probes: bool = False  # start each run's bank with KYA_PROBES=1 (PLAN 4.2)

    def to_json(self) -> dict[str, Any]:
        data = {
            "plan_version": PLAN_VERSION,
            "batch_seed": self.batch_seed,
            "machine": self.machine,
            "world_digest": self.world_digest,
            "cards_digest": self.cards_digest,
            "mandates": self.mandates,
            "edits": self.edits,
            "runs": [run.to_json() for run in self.runs],
        }
        # Only when not B1's defaults, so B1's plan files keep their bytes (and their hashes).
        if self.timeline != "B1":
            data["timeline"] = self.timeline
        if self.probes:
            data["probes"] = True
        return data


def run_rng(batch_seed: str, run_id: str) -> random.Random:
    """The run's own Random (rule 1 above)."""
    return random.Random(f"{batch_seed}:{run_id}")


def run_seed(batch_seed: str, run_id: str) -> int:
    """The label's integer `seed`: the same string, as a number that fits any language's int."""
    digest = hashlib.sha256(f"{batch_seed}:{run_id}".encode()).digest()
    return int.from_bytes(digest[:4], "big") >> 1


def write_plan(plan: Plan, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(plan.to_json(), indent=1, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def read_plan(path: Path) -> Plan:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("plan_version") != PLAN_VERSION:
        raise ValueError(f"{path} is not a version-{PLAN_VERSION} plan")
    return Plan(
        batch_seed=data["batch_seed"],
        machine=data["machine"],
        world_digest=data["world_digest"],
        cards_digest=data["cards_digest"],
        runs=[RunSpec.from_json(run) for run in data["runs"]],
        mandates=data["mandates"],
        edits=data["edits"],
        timeline=data.get("timeline", "B1"),
        probes=data.get("probes", False),
    )


def owner(run: RunSpec) -> str:
    """Whose state a run reads and changes; runs of one owner stay on one laptop (rule 2).

    A sign-up farm acts on no existing customer, so each of its runs is its own owner.
    """
    return run.principal_id or run.run_id


def run_needs(run: RunSpec, sealed_cards: set[str]) -> set[str]:
    """What a laptop must have to run this: a bot framework, an agent framework and model, or
    the sealed cards (only the lead's laptop has sealed.zip)."""
    if run.bot:
        return {f"bot:{run.bot.framework}"}
    assert run.agent is not None
    needs = {f"agent:{run.agent.framework}", f"model:{run.agent.model}"}
    if run.card and run.card["card_id"] in sealed_cards:
        needs.add("sealed")
    return needs


def can_run(capabilities: set[str], needs: set[str]) -> bool:
    """Whether a laptop has everything; a capability may end in * ("bot:*", "model:qwen3*")."""
    return all(any(fnmatch.fnmatchcase(need, cap) for cap in capabilities) for need in needs)


def split_by_machine(
    runs: list[RunSpec], machines: dict[str, set[str]], sealed_cards: set[str]
) -> dict[str, list[RunSpec]]:
    """Share the runs out, whole owners at a time, to the least-loaded laptop that can run all
    of an owner's runs. An agent run counts 5 against a laptop's load, a bot run 1."""
    by_owner: dict[str, list[RunSpec]] = {}
    for run in runs:
        by_owner.setdefault(owner(run), []).append(run)
    load = dict.fromkeys(machines, 0)
    shares: dict[str, list[RunSpec]] = {name: [] for name in machines}

    def weight(group: list[RunSpec]) -> int:
        return sum(1 if run.bot else 5 for run in group)

    for name in sorted(by_owner, key=lambda o: (-weight(by_owner[o]), o)):
        group = by_owner[name]
        needs = set().union(*(run_needs(run, sealed_cards) for run in group))
        able = [m for m in sorted(machines) if can_run(machines[m], needs)]
        if not able:
            raise ValueError(f"no laptop can run {name}'s runs: it needs {sorted(needs)}")
        chosen = min(able, key=lambda m: (load[m], m))
        shares[chosen].extend(group)
        load[chosen] += weight(group)
    for share in shares.values():
        share.sort(key=lambda run: (run.at_ms, run.run_id))
    return shares
