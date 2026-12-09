# Contracts changelog

Every change to `contracts/` gets an entry here, a version bump, and updated examples and tests in the same commit (see `contracts/AGENTS.md`).

## 1.0.0 (2026-12-09, PLAN step 0.2)

- **`event.base.schema.json`:** the brief's six event types and their fields, plus `event_id` and the transaction's `action`, `rail` and `payee_type`.
- **`event.extended.schema.json`:** eleven more event types and optional details objects (design p.10–11).
- **`agent_mandate`:** stays an open object until `mandate.schema.json` arrives in PLAN step 0.3.
- **`examples/all_event_types.json`:** one example of every event type.
- **`EVENTS.md`:** a guide to all of the above for people.
