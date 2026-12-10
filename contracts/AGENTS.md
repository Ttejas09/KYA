# contracts/: the shared interface

**Owner:** lead. Everyone reads these files; only the lead changes them.
**Design refs:** p.10–11 (event schemas), p.11 (mandate), p.12 (output), p.14 (agent card), p.19–21 (evidence, reason codes), p.26 (labels), p.5 and p.16–19 (state store).

## What lives here

```
contracts/
  event.base.schema.json        the brief's base event schema (+ event_id, rail, payee_type)
  event.extended.schema.json    our documented extensions; every field optional
  mandate.schema.json           mandate fields; the signed form is explained in MANDATE.md
  agent_card.schema.json        agent registry card (Web Bot Auth signature-agent card style)
  label.schema.json             per-session labels (kept apart from the logs)
  evidence.schema.json          one evidence-ledger item
  decision.schema.json          the scorer's output: five top-level fields + details
  bank_seed.schema.json         what the mock bank knows when it starts; the orchestrator writes one per run (PLAN 2.1)
  reason_codes.toml             the reason-code catalogue: code, lane, direction, rule floor, sentence (PLAN 0.8)

  EVENTS.md                     the event contract explained for people (start here)
  MANDATE.md                    the mandate and exactly what gets signed
  AGENT_CARD.md, LABELS.md      the agent card and the session label
  DECISION.md                   the scorer's output and the rules every decision obeys
  STATE_STORE.md                the scorer's memory: what it holds, who writes it, the point-in-time rule
  BANK_SEED.md                  the bank's seed: its clock, what it shows and what it remembers

  golden/                       11 golden sessions (log + label + expected answer); index in golden/README.md
  examples/                     all_event_types.json, mandate.example.json, canonical_vectors.json,
                                agent_card.example.json, labels.example.json, decision.example.json,
                                bank_seed.example.json
  CHANGELOG.md
```

## Rules

- Every field in the design's schema tables appears here, with base and extended fields clearly marked.
- Labels never appear in event schemas.
- No Python here. The code that checks these contracts lives in `common/contracts.py`.
- Any change needs a version bump, a CHANGELOG line, and updated examples and tests in the same commit. The lead merges it and tells the team.
- Every area's output is validated against these schemas in `tests/`.
