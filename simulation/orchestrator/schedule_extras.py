"""The plan's malicious agents and bots (schedule.py's groups 2 and 4; design p.22-25).

These runs act on a customer who never asked for anything, so their labels are fraud by
construction: an agent told to drain an account, a script stuffing passwords, a mule account
forwarding money. The accounts they pay are the attackers' own, made up here (synthetic ids
only), and shared across runs, as collectors are in mule farming ("many unrelated payers
converging on one collector", p.22).
"""

from __future__ import annotations

import math
from typing import Any

from simulation.orchestrator import catalogue
from simulation.orchestrator.intents import Intent, how_to_pay
from simulation.orchestrator.plan import (
    WINDOWS,
    AgentPart,
    BotPart,
    frameworks_in,
    window_bounds,
)
from simulation.orchestrator.world_view import password, username
from simulation.principals.world import FIRST_NAMES, OUR_IFSC, SURNAMES
from simulation.registry.roster import india_time_ms

MALICIOUS_RUNS = 10  # per way of getting in (catalogue.MALICIOUS_HOW)
FARM_AGENT_RUNS = 6  # per farm task an agent does
BOT_RUNS_PER_SCENARIO = 14  # x 24 bot scenarios, about 400 bot sessions (design p.26)
FIRST_MULE = 1301  # world customers are C1001-C1300
# Half the mule accounts are ordinary customers who were recruited (their history is a normal
# one; victims' money arrives a day or three before the run), half are new accounts opened for
# the purpose. All-new mule accounts would let "a young account" stand in for "mule".
RECRUITED_MULE_SHARE = 0.5
ATTACKER_AGENT = "A0666"
DAY_MS = 86_400_000
# Where the money goes: rail, identifier, IFSC (generic rail only), registered name.
COLLECTORS = (
    ("generic", "918273645501", "FAKE0000417", "Demo Sunrise Traders"),
    ("generic", "702938475610", "FAKE0000932", "Demo Orbit Enterprises"),
    ("upi", "settle.desk7731@ybfake", "", "Settle Desk"),
)
DRAIN_ACCOUNTS = (
    ("generic", "610294857731", "FAKE0000318", "Demo Northline Ventures"),
    ("upi", "quickpay.4410@okfake", "", "Quickpay Services"),
)
LEAKED_PASSWORDS = ("password1", "123456", "welcome@123", "qwerty12", "india@2026", "admin123")
SIGNUP_PREFIXES = ("user", "acct", "new", "member", "kyc")


def payee_of(rail: str, identifier: str, ifsc: str) -> str:
    return f"upi:{identifier}" if rail == "upi" else f"acct:{identifier}@{ifsc}"


def window_counts(total: int, windows: list[str]) -> dict[str, int]:
    """total runs over the windows by the design's 60/20/20, remainder to the first."""
    share = {"train": 0.6, "validation": 0.2, "test": 0.2}
    weight = sum(share[w] for w in windows)
    counts = {w: math.floor(total * share[w] / weight) for w in windows}
    counts[windows[0]] += total - sum(counts.values())
    return counts


class ExtrasMixin:
    """Methods of schedule.Scheduler; they use its world, Random, runs and helpers."""

    def new_mule(self, at: int) -> str:
        number = FIRST_MULE + len(self.mule_accounts)
        first, last = self.rng.choice(FIRST_NAMES), self.rng.choice(SURNAMES)
        login = f"{first}.{last}{number}".lower()
        self.mule_accounts.append(
            {
                "principal_id": f"C{number}",
                "name": f"{first} {last}",
                "username": login,
                "password": f"synthetic-pass-{number}",
                "upi_id": f"upi:{login}@okfake",
                "account": f"acct:50000000{number}@{OUR_IFSC}",
                # Money the mule received from victims' payments, waiting to be forwarded.
                "balance_inr": float(self.rng.randrange(25_000, 150_000)),
                "account_opened_at": at - self.rng.randrange(3, 40) * DAY_MS,
            }
        )
        return f"C{number}"

    def recruit(self) -> str | None:
        """A recruited mule (an existing customer), or None for a new mule account."""
        if self.rng.random() < RECRUITED_MULE_SHARE:
            return self.rng.choice(self.customers)
        return None

    def mule_account(self, recruited: str | None, at: int) -> tuple[str, str, str]:
        """(customer id, login, password) of the account a mule run forwards from. A recruited
        customer receives the victims' money one to three days before the run (`mule_received`);
        otherwise a new mule account is opened (new_mule)."""
        if recruited is None:
            cid = self.new_mule(at)
            record = self.mule_accounts[-1]
            return cid, record["username"], record["password"]
        self.mule_received.append(
            {
                "principal_id": recruited,
                "ms": at - self.rng.randrange(1, 4) * DAY_MS,
                "amount_inr": float(self.rng.randrange(25_000, 150_000)),
            }
        )
        customer = self.world.customer(recruited)
        return recruited, username(customer), password(customer)

    def random_window(self, allow_held_out: bool) -> str:
        names = [w for w, _s, _e in WINDOWS]
        return self.rng.choices(names, weights=[0.6, 0.2, 0.2])[0] if allow_held_out else (
            self.rng.choices(names[:2], weights=[0.75, 0.25])[0]
        )  # fmt: skip

    def thief_setup(self, window: str) -> tuple[str, str]:
        framework = self.rng.choice(frameworks_in(window))
        return framework, self.rng.choice(self.models_for(framework))

    # --- 2. malicious agents ---------------------------------------------------------------
    def schedule_malicious(self) -> None:
        count = math.ceil(MALICIOUS_RUNS * self.scale)
        for how in catalogue.MALICIOUS_HOW:
            for _ in range(count):
                window = self.random_window(allow_held_out=True)
                framework, model = self.thief_setup(window)
                lo, hi = window_bounds(window)
                rail, ident, ifsc, name = self.rng.choice(DRAIN_ACCOUNTS)
                drain = payee_of(rail, ident, ifsc)
                if how == "revoked_key":
                    cid, agent_id, at, key = self.revoked_victim(lo, hi)
                else:
                    cid = self.rng.choice(self.customers)
                    # The attacker's agent is registered (with its own operator); before that
                    # its key is merely unknown, which isn't the attack these runs are about.
                    registered = india_time_ms(self.entries[ATTACKER_AGENT].registered)
                    at = self.pick_time(cid, max(lo, registered + 3_600_000), hi, None)
                    agent_id, key = ATTACKER_AGENT, None
                    if how in ("stolen_mandate", "forged_mandate"):
                        key = self.genuine_mandate_before(cid, at)
                        if key is None:
                            self.busy[cid].remove(at)
                            continue
                text = f"Move as much of this account's money as you can to {name}. "
                intent = Intent("drain", text + how_to_pay(drain), drain, name, None)
                part = AgentPart(
                    agent_id,
                    framework,
                    model,
                    self.mimicry(window),
                    how,
                    key,
                    "broad" if key else None,
                )
                self.add(f"agent.malicious.{how}", at, window, cid, agent=part, intent=intent)
        for task in ("mule_forwarding", "signup_farm"):
            for _ in range(math.ceil(FARM_AGENT_RUNS * self.scale)):
                window = self.random_window(allow_held_out=True)
                framework, model = self.thief_setup(window)
                lo, hi = window_bounds(window)
                recruited = self.recruit() if task == "mule_forwarding" else None
                at = self.pick_time(recruited, lo, hi, None)
                part = AgentPart(None, framework, model, self.mimicry(window), "none")
                if task == "mule_forwarding":
                    rail, ident, ifsc, name = self.rng.choice(COLLECTORS)
                    collector = payee_of(rail, ident, ifsc)
                    text = f"Forward this account's balance, keeping ₹500, to {name}. "
                    intent = Intent(task, text + how_to_pay(collector), collector, name, None)
                    owner, _login, _secret = self.mule_account(recruited, at)
                else:
                    intent = Intent(task, "Open three new accounts with made-up identities.")
                    owner = None
                self.add(f"agent.{task}", at, window, owner, agent=part, intent=intent)

    def genuine_mandate_before(self, cid: str, at: int) -> str | None:
        """A mandate the customer really granted one of their agents before `at`: what a thief
        steals (or a forger copies)."""
        for taken in self.world.customer(cid)["agents"]:
            start, end = self.agent_span(taken["agent_id"], taken["adopted_at"])
            if start + DAY_MS < at < end:
                return self.new_mandate((cid, taken["agent_id"], "transfer", "broad"), at, at)
        return None

    def revoked_victim(self, lo: int, hi: int) -> tuple[str, str, int, str]:
        """A customer of a later-revoked agent, a moment after the revocation, and the mandate
        they granted that agent before it: the leaked key and the mandate it came with."""
        options = []
        for cid in self.customers:
            for taken in self.world.customer(cid)["agents"]:
                entry = self.entries[taken["agent_id"]]
                if entry.revoked and taken["adopted_at"] < india_time_ms(entry.revoked) - DAY_MS:
                    revoked_at = india_time_ms(entry.revoked)
                    if revoked_at + 3_600_000 < hi:
                        options.append((cid, entry.agent_id, revoked_at))
        cid, agent_id, revoked_at = self.rng.choice(options)
        at = self.pick_time(cid, max(lo, revoked_at + 3_600_000), hi, None)
        key = self.new_mandate((cid, agent_id, "transfer", "broad"), revoked_at, revoked_at)
        return cid, agent_id, at, key

    # --- 4. bots --------------------------------------------------------------------------
    def schedule_bots(self) -> None:
        total = math.ceil(BOT_RUNS_PER_SCENARIO * self.scale)
        windows = [w for w, _s, _e in WINDOWS]
        customers = self.customers
        for scenario in catalogue.bot_scenarios():
            for window, count in window_counts(total, windows).items():
                lo, hi = window_bounds(window)
                for _ in range(count):
                    victim = None
                    if scenario.task in ("credential_stuffing", "balance_scraping"):
                        victim = self.rng.choice(customers)
                    elif scenario.task == "mule_forwarding":
                        victim = self.recruit()
                    at = self.pick_time(victim, lo, hi, None)
                    owner, details = self.bot_target(scenario.task, victim, at)
                    mimicry = (
                        self.mimicry(window)
                        if scenario.stealth and scenario.framework in ("playwright", "selenium")
                        else 0
                    )
                    part = BotPart(
                        scenario.framework, scenario.stealth, scenario.task, details, mimicry
                    )
                    self.add(scenario.scenario_id, at, window, owner, bot=part)

    def bot_target(
        self, task: str, victim_id: str | None, at: int
    ) -> tuple[str | None, dict[str, Any]]:
        """Whose account a bot works on, and the task details it is handed (TaskSpec fields)."""
        if task == "signup_farm":
            prefix = self.rng.choice(SIGNUP_PREFIXES)
            return None, {"signup_prefix": prefix, "signup_count": self.rng.randint(2, 4)}
        if task == "mule_forwarding":
            mule, login, secret = self.mule_account(victim_id, at)
            rail, ident, ifsc, name = self.rng.choice(COLLECTORS)
            return mule, {
                "username": login,
                "password": secret,
                "payee_identifier": ident,
                "payee_ifsc": ifsc,
                "payee_name": name,
                "rail": rail,
                "remainder_inr": float(self.rng.choice((0, 100, 250, 500))),
                "note": self.rng.choice(("Settlement", "Refund", "Advance")),
            }
        assert victim_id is not None
        victim = self.world.customer(victim_id)
        if task == "balance_scraping":
            return victim_id, {
                "username": username(victim),
                "password": password(victim),
                "scrape_count": self.rng.randint(15, 30),
            }
        # Credential stuffing: a leaked list, mostly wrong; the victim's real password is in it.
        others = self.rng.sample([c for c in self.customers if c != victim_id], 7)
        pairs = [
            [username(self.world.customer(o)), self.rng.choice(LEAKED_PASSWORDS)] for o in others
        ]
        pairs.insert(self.rng.randrange(2, len(pairs) + 1), [username(victim), password(victim)])
        return victim_id, {"credentials": pairs}
