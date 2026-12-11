"""Which split each kept session belongs to (PLAN 2.15, design p.26), and the framework folds.

Runs keep the time window the plan gave them (decisions/orchestrator.md §1): 1 Nov to 6 Dec is
train, 7 to 18 Dec validation, 19 Dec to 1 Jan test, and every held-out run was planned inside
test. A card's attack and twin were planned in one window, so they stay together.

Volunteers are split by person, not by time (design p.26). All their visits happened on the
morning of 11 Dec, inside the validation window, so a time split would put every person in
validation. Volunteers who share a kept customer go together: 29 of the 40 kept customers have
two or three volunteers, and the state store builds one profile per customer, so splitting them
would let one person's visits shape the profile another person is tested against.

The groups are dealt out like cards: shuffled with a fixed seed, then largest first, each to the
split furthest below its share of volunteer sessions (60/20/20).

Leave-one-framework-out folds (design p.26): inside train + validation, one fold per bot or
agent framework, holding out that framework's sessions; volunteers are never held out.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict

from simulation.dataset.sources import DatasetSession

SHARES = {"train": 0.6, "validation": 0.2, "test": 0.2}
VOLUNTEER_SEED = "KYA dataset v1: volunteers"


def volunteer_groups(volunteers: list[DatasetSession]) -> dict[str, str]:
    """Each volunteer session's group: everyone joined to it through a shared kept customer."""
    # Union-find over people and customers: a visit joins its person to its customer.
    parent: dict[str, str] = {}

    def root(node: str) -> str:
        parent.setdefault(node, node)
        while parent[node] != node:
            node = parent[node]
        return node

    for session in volunteers:
        person, customer = root(f"P:{session.label['person_id']}"), root(f"C:{session.customer_id}")
        parent[max(person, customer)] = min(person, customer)

    # Name each group after the first customer in it, so the names read like the data.
    members: dict[str, list[str]] = defaultdict(list)
    for session in volunteers:
        members[root(f"C:{session.customer_id}")].append(session.customer_id or "")
    names = {top: min(customers) for top, customers in members.items()}
    return {s.session_id: names[root(f"C:{s.customer_id}")] for s in volunteers}


def assign_volunteer_splits(groups: dict[str, str]) -> dict[str, str]:
    """Each volunteer group's split: 60/20/20 of the volunteer sessions, as near as groups allow."""
    sizes = Counter(groups.values())
    order = sorted(sizes)
    random.Random(VOLUNTEER_SEED).shuffle(order)
    order.sort(key=lambda group: -sizes[group])  # stable sort: equal sizes keep the shuffle
    total, filled, split_of = len(groups), dict.fromkeys(SHARES, 0), {}
    for group in order:
        split = max(SHARES, key=lambda s: SHARES[s] * total - filled[s])
        split_of[group] = split
        filled[split] += sizes[group]
    return split_of


def assign_splits(kept: list[DatasetSession]) -> tuple[dict[str, str], dict[str, str]]:
    """The split of every kept session, and each volunteer session's group."""
    groups = volunteer_groups([s for s in kept if s.run_id is None])
    group_split = assign_volunteer_splits(groups)
    splits = {
        s.session_id: s.window if s.run_id is not None else group_split[groups[s.session_id]]
        for s in kept
    }
    return splits, groups


def framework_folds(kept: list[DatasetSession], splits: dict[str, str]) -> dict[str, list[str]]:
    """For each framework, the train + validation sessions its fold holds out."""
    folds: dict[str, list[str]] = defaultdict(list)
    for session in kept:
        framework = session.label["framework"]
        if framework and splits[session.session_id] in ("train", "validation"):
            folds[framework].append(session.session_id)
    return {framework: sorted(ids) for framework, ids in sorted(folds.items())}
