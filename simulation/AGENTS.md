# simulation/: the synthetic world and the run orchestrator

**Owner:** lead. `population/` scripts are TEAM-ready.
**Design refs:** p.18 and p.25 (principals, PaySim seeding, agent registry), p.26 (labels, volume, generator), p.19 (legitimate mismatches).

## Layout

```
simulation/
  principals/    a few hundred synthetic customers with months of history seeded from PaySim distributions:
                 usual payees, spend per category (median + spread), usual days/hours, devices, session rhythm, agents used
  registry/      agents across frameworks and models, several per customer; keys and agent cards
  orchestrator/  simulated timeline; picks principal, mandate, agent, task/attack; launches the actor; writes the label
  population/    population scenarios: thousands of cheap scripted sessions for mule farming and sign-up farms
  generator/     fitted generator; adds sessions to the TRAIN split only
  scenarios/     legitimate name mismatches (a child paying a parent's bill, a shop's trading name), unavailable lookups
```

## Rules

- Fixed seeds. Every run can be rebuilt from its config.
- Generator output never enters the validation or test splits.
- The orchestrator is the only writer of labels.
- All identities are synthetic, and PaySim is cited (licence checked in PLAN 0.11).
