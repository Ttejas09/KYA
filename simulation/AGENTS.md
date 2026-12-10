# simulation/: the synthetic world and the run orchestrator

**Owner:** lead. `population/` scripts are TEAM-ready.
**Design refs:** p.18 and p.25 (principals, PaySim seeding, agent registry), p.26 (labels, volume, generator), p.19 (legitimate mismatches).

## Layout

```
simulation/
  principals/    device_keys.py (PLAN 1.7): each customer's phone keys, which sign mandates, and the public
                 record the bank stores (state store item 1).
                 PLAN 1.12: paysim.py / paysim_profile.py / paysim_report.py (PaySim fetched, its shapes,
                 the provenance report docs/datasets/paysim.pdf); rupees.py (each payment kind's official
                 Indian average and the PaySim shape it borrows); world.py (300 customers C1001-C1300, the
                 people they pay, shops, billers); history.py (6 months of sessions, profile_of);
                 world_files.py (`python kya.py world write | check` -> data/state/world/)
  mandates/      issue.py (PLAN 1.7): issue_mandate(), what the customer's phone does when it grants an agent
                 a mandate; `python kya.py mandate issue | check` runs it from the command line
  registry/      agent_keys.py (PLAN 1.8): each agent's signing keys (key 1 = the 1.1 label; A0007 = the
                 RFC 8037 key). roster.py: the named agents, and (1.12) the fleet A0101-A0124 (3 operators
                 x every framework and model; 3 revoked part-way) that customers use; seed_registry().
                 `python kya.py registry list | card | write`
  orchestrator/  simulated timeline; picks principal, mandate, agent, task/attack; launches the actor; writes the label
  population/    population scenarios: thousands of cheap scripted sessions for mule farming and sign-up farms
  generator/     fitted generator; adds sessions to the TRAIN split only
  golden/        the golden sessions (PLAN 0.9): session.py turns a script of actions into contract-valid
                 events; scenarios.py holds the 11 scripts with their labels and expected answers;
                 `python kya.py golden` writes them to contracts/golden/
  scenarios/     legitimate name mismatches (a child paying a parent's bill, a shop's trading name), unavailable lookups
```

## Rules

- Fixed seeds. Every run can be rebuilt from its config.
- Generator output never enters the validation or test splits.
- The orchestrator is the only writer of labels for runs. The golden scripts write the labels of their own hand-designed sessions (origin `golden`, never in any split).
- All identities are synthetic, and PaySim is cited (licence checked in PLAN 0.11).
