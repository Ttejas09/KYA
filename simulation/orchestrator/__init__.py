"""The run orchestrator (PLAN 2.1, design p.25-26): plans runs, runs them, writes their labels.

How the pieces fit, in the order a run goes through them:

    world_view.py   reads the synthetic world (PLAN 1.12) and answers "what did this customer have
                    and do before moment T"
    catalogue.py    the scenarios a run can be: bots, agents (legitimate, malicious), attack cards
    cards.py        reads the attack cards for code that runs them; never prints their text
    intents.py      what the customer truly wants in a run: the answer key's starting point
    plan.py         the run plan: every run's scenario, time, customer, agent and mandate, split
                    into one file per laptop; each run has its own seeded Random
    edits.py        the world facts a plan adds (a card's bill, mule accounts), so every run and
                    the state store (PLAN 2.6) see the same world
    bank_world.py   one run's bank seed (contracts/BANK_SEED.md): the world as of the run's
                    moment, plus what earlier runs of that customer changed
    labels.py       the label of each session, by construction (contracts/LABELS.md); it reads
                    what was submitted, never what the scorer decided
    runner.py       runs a plan: a fresh bank per run, the actor, the label, resumable, an outbox
    merge.py        combines the laptops' outboxes into data/, ordered by simulated time

The orchestrator is the only writer of run labels (simulation/AGENTS.md).
"""
