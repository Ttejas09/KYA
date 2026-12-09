# Contracts changelog

Every change to `contracts/` gets an entry here, a version bump, and updated examples and tests in the same commit (see `contracts/AGENTS.md`).

## 1.1.0 (2026-12-09, PLAN step 0.3)

- **`mandate.schema.json`:** the full mandate format from design p.11, with limits in whole rupees.
- **The canonical form:** RFC 8785, with the `KYA-MANDATE-v1` label in front. Explained in `MANDATE.md`; test vectors in `examples/canonical_vectors.json`.
- **`event.base.schema.json`:**
  - `action`, `currency`, `merchant_category` and `key_thumbprint` are now shared definitions that the mandate reuses.
  - `agent_mandate` stays an open object **on purpose**: forged mandates must still produce valid logs, so the lanes can block them.
- **`examples/mandate.example.json`:** has a placeholder signature until PLAN 1.1. The example session now carries this full mandate.
- Nothing changed for the bank team: every 1.0.0 log is still valid.

## 1.0.0 (2026-12-09, PLAN step 0.2)

- **`event.base.schema.json`:** the brief's six event types and their fields, plus `event_id` and the transaction's `action`, `rail` and `payee_type`.
- **`event.extended.schema.json`:** eleven more event types and optional details objects (design p.10–11).
- **`agent_mandate`:** stays an open object until `mandate.schema.json` arrives in PLAN step 0.3.
- **`examples/all_event_types.json`:** one example of every event type.
- **`EVENTS.md`:** a guide to all of the above for people.
