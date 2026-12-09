# contracts/: the shared interface

**Owner:** lead. Everyone reads these files; only the lead changes them.
**Design refs:** p.10–11 (event schemas), p.11 (mandate), p.12 (output), p.14 (agent card), p.19–21 (evidence, reason codes), p.26 (labels), p.5 and p.18–19 (state store).

## What lives here

```
contracts/
  event.base.schema.json        the brief's base event schema (+ event_id, rail, payee_type)
  event.extended.schema.json    our documented extensions; every field optional
  mandate.schema.json           mandate fields + canonical-form rules (the exact bytes that get signed)
  agent_card.schema.json        agent registry card (Web Bot Auth signature-agent card style)
  label.schema.json             per-session and per-segment labels (kept apart from the logs)
  evidence.schema.json          evidence-ledger item
  decision.schema.json          output: five top-level fields + details
  state_store.md                what the state store holds, who writes each item, when, and the point-in-time read rule
  reason_codes.yaml             catalogue: stable id → plain-language template
  EVENTS.md                     the event contract explained for people (start here)
  MANDATE.md                    the mandate and exactly what gets signed, explained for people
  AGENT_CARD.md, LABELS.md      the agent card and the session label, explained for people
  DECISION.md                   the scorer's output and the rules every decision obeys
  evidence.schema.json          one evidence-ledger item
  decision.schema.json          the scorer's output: five top-level fields + details
  examples/                     all_event_types.json, mandate.example.json, canonical_vectors.json,
                                agent_card.example.json, labels.example.json;
                                golden sessions + labels + expected action (step 0.9)
  CHANGELOG.md
```

## Rules

- Every field in the design's schema tables appears here, with base and extended fields clearly marked.
- Labels never appear in event schemas.
- No Python here. The Python models matching these schemas live in `common/`.
- Any change needs a version bump, a CHANGELOG line, and updated examples and tests in the same commit. The lead merges it and tells the team.
- Every area's output is validated against these schemas in `tests/`.
