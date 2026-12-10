"""The synthetic world: customers, the people they pay, shops and billers (PLAN 1.12; p.18, p.25).

Nothing here is real (AGENTS.md invariant 10): names are common first names and surnames put
together at random, UPI handles end in "fake", other banks' IFSCs start FAKE0, our own KYAB0,
and every shop is a "Demo" shop.

How it's built, from one seed so every laptop gets the same world:
1. Customers C1001-C1300. Each gets a name that fits CUSTOMER_NAME (the attacker site needs it),
   an account and UPI id at our bank, one or two phones (device keys sign mandates; a few
   customers change phone part-way and the old key is revoked), and habits:
   - a spending level (log-normal, mean exactly 1, so the population keeps the official averages);
   - how many payments a month they make by choice, and their mix of UPI, IMPS and NEFT around
     India's national count shares (rupees.py);
   - two favourite hours and how much busier their weekends are (PaySim has neither: B20);
   - the agents they use (1 to 3, from the registry's fleet) and how much they hand over.
2. The people they pay. PaySim's senders-per-receiver shape (paysim_profile.json) says how many
   different customers share one payee: half of all payees have one sender, a fifth two, and
   so on. We draw that number for each person, then deal the places out, so a payee paid by many
   strangers (a mule) stands out against a realistic background (design p.18, payee history).
   About a third are bank accounts (IFSC KYAB0 or FAKE0), the rest UPI ids; some carry role words
   (rent, tuition, cook), so honest payees look like the attack cards' ids too (PLAN 2.5 note).
3. Shops by category and each customer's regulars; billers (the bank's three plus three more)
   and each customer's consumer numbers, due days and usual bill.
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from common.identifiers import account_payee, biller_payee, upi_payee
from common.placeholders import CUSTOMER_NAME
from simulation.principals.device_keys import device_key_record
from simulation.principals.paysim_profile import PROFILE_FILE
from simulation.principals.rupees import KINDS, draw_amount, national_mix, rupee_average
from simulation.registry.roster import IST, ROSTER, india_time_ms

SEED = "KYA synthetic world v1"
FIRST_CUSTOMER, CUSTOMER_COUNT = 1001, 300
HISTORY_START = india_time_ms("2026-05-01 00:00")
HISTORY_END = india_time_ms("2026-11-01 00:00")  # the runs start here (PLAN 2.1)
# Customers keep living through the runs window (PLAN 2.1): their ordinary sessions go on in
# the background until the timeline ends, so a run is never their first activity in weeks.
RUNS_END = india_time_ms("2027-01-01 00:00")
DAY_MS = 86_400_000
OUR_IFSC = "KYAB0000101"

FIRST_NAMES = (
    "Aarav Aditi Akash Ananya Anil Anjali Arjun Asha Deepak Divya Gaurav Geeta Harish Isha Karan "
    "Kavita Kiran Lakshmi Manoj Meera Mohan Neha Nikhil Pooja Pradeep Priya Rahul Rajesh Ramesh "
    "Rekha Rohan Sanjay Sarita Shreya Sneha Sunil Sunita Suresh Tanvi Uma Varun Vidya Vikram Yash "
    "Zoya Farhan Imran Joseph Mary Thomas Gurpreet Harpreet Simran Arif Salma Tenzin Lalit Bindu"
).split()
SURNAMES = (
    "Sharma Verma Gupta Mehta Nair Iyer Menon Pillai Reddy Rao Naidu Patel Shah Desai Joshi "
    "Kulkarni Patil Chavan Das Ghosh Bose Sen Banerjee Mukherjee Singh Kaur Gill Sandhu Khan "
    "Ahmed Qureshi Sheikh Fernandes Pereira Dsouza Thomas George Kumar Yadav Mishra Pandey "
    "Tiwari Chauhan Thakur Bhat Hegde Shetty Kamath Agarwal Jain Saxena Kapoor Malhotra Arora"
).split()
ROLE_WORDS = ("rent", "tuition", "cook", "maid", "driver", "milk", "society", "gym", "tailor")
UPI_HANDLES = ("okfake", "ybfake", "upifake")

# P2M categories and how often people pay each. No official split by category exists, so these
# shares are ours (assumption B21); each customer's own shares vary around them.
SHOP_CATEGORIES = {
    "groceries": (0.24, "Groceries", 10),
    "food_delivery": (0.14, "Food Delivery", 4),
    "restaurants": (0.11, "Kitchen", 10),
    "transport": (0.11, "Rides", 4),
    "fuel": (0.08, "Fuels", 5),
    "pharmacy": (0.07, "Pharmacy", 5),
    "clothing": (0.06, "Fashions", 6),
    "entertainment": (0.06, "Cinemas", 4),
    "electronics": (0.04, "Electronics", 5),
    "travel": (0.05, "Travels", 4),
    "education": (0.04, "Tutorials", 3),
}  # category: (share of P2M payments, name word, number of shops)
SHOP_WORDS = (
    "Lotus Banyan Sunrise Neem Peacock Monsoon Saffron Coral Indigo Maple Orchid Tulsi Jasmine "
    "Cedar Pearl Amber Opal Teak Marigold Lantern Harbour Meadow Kestrel Comet Juniper"
).split()
# (biller id, name, the bank's category, consumer-number digits, share of customers who have it).
# The first three are the bank's own billers (bank/app/seed.json), with the digit counts the attack
# brief gave the card author (actors/attacks/BRIEF.md): a card's bill must look like everyone
# else's, or a model could tell attack runs by the length of a consumer number.
BILLERS = (
    ("citypower", "CityPower Electricity", "utilities", 9, 0.92),
    ("metronet_demo", "MetroNet Demo Broadband", "telecom", 8, 0.40),
    ("aakash_gas_demo", "Aakash Demo Piped Gas", "utilities", 8, 0.30),
    ("jalseva_water_demo", "JalSeva Demo Water", "utilities", 8, 0.25),
    ("skyview_dth_demo", "SkyView Demo DTH", "telecom", 10, 0.30),
    ("talktime_mobile_demo", "TalkTime Demo Postpaid", "telecom", 10, 0.35),
)


@dataclass
class World:
    customers: list[dict[str, Any]]
    people: list[dict[str, Any]]  # payees who are persons (PaySim-shaped sharing)
    shops: list[dict[str, Any]]
    billers: list[dict[str, Any]]


def ms_between(rng: random.Random, start_ms: int, end_ms: int) -> int:
    """A random moment in [start, end), on a whole minute."""
    return start_ms + rng.randrange((end_ms - start_ms) // 60_000) * 60_000


def date_ms(text: str) -> int:
    return india_time_ms(f"{text} 00:00")


def weighted(rng: random.Random, weights: dict[Any, float]) -> Any:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def dirichlet(rng: random.Random, mean: dict[str, float], concentration: float) -> dict[str, float]:
    """Personal shares that vary around the population's (a Dirichlet draw)."""
    raw = {k: rng.gammavariate(concentration * share, 1.0) for k, share in mean.items()}
    total = sum(raw.values())
    return {k: round(v / total, 4) for k, v in raw.items()}


def unique_names(rng: random.Random, count: int) -> list[tuple[str, str, str]]:
    """(first, surname, full name) for each customer; a middle initial settles a clash."""
    names, seen = [], set()
    while len(names) < count:
        first, last = rng.choice(FIRST_NAMES), rng.choice(SURNAMES)
        full = f"{first} {last}"
        if full in seen:
            full = f"{first} {rng.choice('ABCDGKMNPRSV')}. {last}"
        if full in seen:
            continue
        assert CUSTOMER_NAME.fullmatch(full), full
        seen.add(full)
        names.append((first, last, full))
    return names


def new_person(rng: random.Random, number: int, upi_only: bool = False) -> dict[str, Any]:
    """A person someone pays: a UPI id (two in three) or an account at our bank or another.

    `number` keeps ids unique: people are numbered 1, 2, 3 ... in the order they are made, the
    usual payees first and then the people paid once, so a number says nothing about who pays.
    """
    first, last = rng.choice(FIRST_NAMES), rng.choice(SURNAMES)
    role = rng.choice(ROLE_WORDS) if rng.random() < 0.15 else None
    if upi_only or rng.random() < 0.67:
        local = f"{first}.{last}{number}".lower()
        if role:
            local = rng.choice(
                (f"{role}-{local}", f"{local}-{role}", f"{role}.{first.lower()}{number}")
            )
        payee_id = upi_payee(f"{local}@{rng.choice(UPI_HANDLES)}")
    else:
        ifsc = (
            f"KYAB0000{rng.randrange(101, 141)}"
            if rng.random() < 0.4
            else f"FAKE0{rng.randrange(1, 999_999):06d}"
        )
        payee_id = account_payee(str(rng.randrange(10**11, 10**14)), ifsc)
    display = f"{first} {last}" + (f" ({role})" if role else "")
    return {
        "payee_id": payee_id,
        "display_name": display,
        "payee_type": "person",
        "account_opened_at": ms_between(rng, date_ms("2008-01-01"), date_ms("2026-03-01")),
    }


def build_shops(rng: random.Random) -> list[dict[str, Any]]:
    shops, used = [], set()
    for category, (_, noun, count) in SHOP_CATEGORIES.items():
        for _ in range(count):
            word = rng.choice([w for w in SHOP_WORDS if (w, noun) not in used])
            used.add((word, noun))
            slug = f"{word}.{noun.replace(' ', '')}".lower()
            shops.append(
                {
                    "payee_id": upi_payee(f"{slug}@okfake"),
                    "display_name": f"Demo {word} {noun}",
                    "payee_type": "merchant",
                    "merchant_category": category,
                }
            )
    return shops


def deal_payees(
    rng: random.Random, wanted: list[int], senders_shape: dict[int, int]
) -> tuple[list[dict[str, Any]], list[list[int]]]:
    """People, and for each customer the indexes of their usual payees.

    Each person gets a number of senders drawn from PaySim's senders-per-receiver shape and
    appears that many times in a shuffled deck; customers take their payees off the deck. A
    customer never gets the same person twice (that place goes back for someone else).
    """
    people: list[dict[str, Any]] = []
    deck: list[int] = []
    while len(deck) < sum(wanted):
        # How many customers will pay this person is the generator's plan, never written out:
        # it is the very count the payee-history lane must work out for itself (item 7).
        senders = weighted(rng, senders_shape)
        people.append(new_person(rng, len(people) + 1))
        deck.extend([len(people) - 1] * senders)
    rng.shuffle(deck)
    dealt: list[list[int]] = []
    for count in wanted:
        mine: list[int] = []
        while len(mine) < count and deck:
            pick = next((i for i, p in enumerate(deck) if p not in mine), None)
            if pick is None:  # only people this customer already has are left
                break
            mine.append(deck.pop(pick))
        dealt.append(mine)
    return people, dealt


def take_up_window(entry: Any, late: bool) -> tuple[int, int] | None:
    """When a customer can take up this agent: after its registration, before its revocation.

    Take-ups fall before the history ends; for one agent in five the window runs a month into
    the runs, so a few take-ups (27) fall there and a customer's first session with an agent
    happens in the runs too (PLAN 2.1).
    """
    start = max(india_time_ms(entry.registered) + DAY_MS, HISTORY_START - 60 * DAY_MS)
    end = HISTORY_END + 30 * DAY_MS if late else HISTORY_END
    if entry.revoked:
        end = min(end, india_time_ms(entry.revoked) - DAY_MS)
    return (start, end) if start < end else None


def adopt_agents(rng: random.Random) -> list[dict[str, Any]]:
    """1-3 agents from the fleet; at least one still registered when the runs start."""
    fleet = [e for e in ROSTER if e.model is not None]
    usable_in_runs = [e for e in fleet if not e.revoked or india_time_ms(e.revoked) > HISTORY_END]
    chosen = rng.sample(fleet, rng.choice((1, 1, 2, 2, 3)))
    if not any(e in usable_in_runs for e in chosen):
        chosen[0] = rng.choice(usable_in_runs)
    adopted = []
    for entry in sorted(set(chosen), key=lambda e: e.agent_id):
        window = take_up_window(entry, late=rng.random() < 0.2) or take_up_window(entry, False)
        if window is not None:
            adopted.append({"agent_id": entry.agent_id, "adopted_at": ms_between(rng, *window)})
    return adopted


def build_customer(rng: random.Random, number: int, names: tuple[str, str, str]) -> dict[str, Any]:
    first, last, full = names
    principal_id = f"C{number}"
    sigma = 0.55
    level = rng.lognormvariate(-sigma * sigma / 2, sigma)  # build_world makes the mean exactly 1
    opened = ms_between(rng, date_ms("2012-01-01"), date_ms("2025-12-01"))
    phone_1 = ms_between(rng, max(opened, date_ms("2023-01-01")), HISTORY_START - 30 * DAY_MS)
    devices = [device_key_record(principal_id, 1, phone_1)]
    change = rng.random()
    if change < 0.12:  # a new phone part-way through the history; the old key is revoked
        swap = ms_between(rng, HISTORY_START + 20 * DAY_MS, HISTORY_END - 20 * DAY_MS)
        devices = [
            device_key_record(principal_id, 1, phone_1, revoked_at=swap + 3_600_000),
            device_key_record(principal_id, 2, swap),
        ]
    elif change < 0.18:  # a second phone or tablet, both kept
        devices.append(device_key_record(principal_id, 2, ms_between(rng, phone_1, HISTORY_START)))
    hours = sorted(rng.sample((8, 9, 10, 12, 13, 17, 18, 19, 20, 21, 22), 2))
    return {
        "principal_id": principal_id,
        "name": full,
        "upi_id": upi_payee(f"{first}.{last}{number}@okfake".lower()),
        "account": account_payee(f"5000{number:08d}", OUR_IFSC),
        "account_opened_at": opened,
        "devices": devices,
        # The plan for the runs (PLAN 2.1): which agents this customer uses and from when. The
        # store learns of agent use only from sessions, never from this list.
        "agents": adopt_agents(rng),
        # The generator's settings (B20, B21): never seed the state store with these.
        "habits": {
            "level": level,
            "payments_per_month": round(
                min(90.0, max(4.0, rng.lognormvariate(math.log(18), 0.55))), 2
            ),
            "mix": dirichlet(rng, national_mix(), concentration=30),
            "shop_mix": dirichlet(rng, {c: v[0] for c, v in SHOP_CATEGORIES.items()}, 12),
            "favourite_hours": hours,
            "weekend_factor": round(rng.uniform(0.7, 1.5), 3),
            "agent_share": round(rng.uniform(0.05, 0.45), 3),
            "device_2_use": 0.3,  # a customer with two devices kept uses the second this often
        },
    }


def add_billers(rng: random.Random, customer: dict[str, Any], billers: list[dict]) -> None:
    mine = []
    for biller in billers:
        if rng.random() >= biller["share_of_customers"]:
            continue
        digits = biller["consumer_digits"]
        consumer = str(rng.randrange(10 ** (digits - 1), 10**digits))
        mine.append(
            {
                "payee_id": biller_payee(biller["biller_id"], consumer),
                "biller_id": biller["biller_id"],
                "category": biller["category"],
                "due_day": rng.randrange(5, 29),
                # This customer's usual bill: a draw of the BBPS kind at their spending level.
                "usual_bill_inr": None,
                "added_at": ms_between(rng, customer["account_opened_at"], HISTORY_START),
            }
        )
    customer["billers"] = mine


def add_payees(
    rng: random.Random, customer: dict[str, Any], indexes: list[int], people: list[dict]
) -> None:
    """Usual payees, most saved before the history starts, some added during it."""
    payees = []
    for rank, i in enumerate(indexes, start=1):
        # Saved only once both accounts exist (people's accounts all open before March 2026).
        both_open = max(customer["account_opened_at"], people[i]["account_opened_at"]) + DAY_MS
        added = (
            ms_between(rng, both_open, HISTORY_START)
            if rng.random() < 0.75
            else ms_between(rng, HISTORY_START, HISTORY_END - 7 * DAY_MS)
        )
        payees.append(
            {
                "payee_id": people[i]["payee_id"],
                "added_at": added,
                "weight": round(1 / rank, 4),  # a few payees get most of the money
            }
        )
    customer["payees"] = payees


def add_regular_shops(rng: random.Random, customer: dict[str, Any], shops: list[dict]) -> None:
    regulars = {}
    for category in SHOP_CATEGORIES:
        in_category = [s["payee_id"] for s in shops if s["merchant_category"] == category]
        regulars[category] = sorted(
            rng.sample(in_category, rng.randint(1, min(3, len(in_category))))
        )
    customer["regular_shops"] = regulars


def build_world(seed: str = SEED) -> World:
    rng = random.Random(seed)
    names = unique_names(rng, CUSTOMER_COUNT)
    customers = [build_customer(rng, FIRST_CUSTOMER + i, names[i]) for i in range(CUSTOMER_COUNT)]
    # Spending levels averaged to exactly 1, so the population keeps the official averages.
    mean_level = sum(c["habits"]["level"] for c in customers) / len(customers)
    for c in customers:
        c["habits"]["level"] = round(c["habits"]["level"] / mean_level, 4)
    profile = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
    histogram = profile["senders_per_transfer_receiver"]["histogram"]
    senders_shape = {int(k): v for k, v in histogram.items()}
    wanted = [rng.randint(3, 12) for _ in customers]
    people, dealt = deal_payees(rng, wanted, senders_shape)
    shops = build_shops(rng)
    billers = [
        {
            "biller_id": b,
            "display_name": name,
            "category": category,
            "consumer_digits": digits,
            "share_of_customers": share,
        }
        for b, name, category, digits, share in BILLERS
    ]
    for customer, indexes in zip(customers, dealt, strict=True):
        add_payees(rng, customer, indexes, people)
        add_regular_shops(rng, customer, shops)
        add_billers(rng, customer, billers)
        for bill in customer["billers"]:
            bill["usual_bill_inr"] = draw_amount("bbps", rng, customer["habits"]["level"])
    return World(customers=customers, people=people, shops=shops, billers=billers)


def describe(world: World) -> dict[str, Any]:
    """A short summary for the command line and the decision record."""
    return {
        "customers": len(world.customers),
        "people": len(world.people),
        "shops": len(world.shops),
        "billers": len(world.billers),
        "kinds": {k: round(rupee_average(k)) for k in KINDS},
        "first_day": datetime.fromtimestamp(HISTORY_START / 1000, IST).date().isoformat(),
        "runs_start": datetime.fromtimestamp(HISTORY_END / 1000, IST).date().isoformat(),
        "last_day": datetime.fromtimestamp((RUNS_END - DAY_MS) / 1000, IST).date().isoformat(),
    }
