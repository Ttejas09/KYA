# tests/: cross-area tests

**Owner:** lead. Unit tests live inside each area (`<area>/tests/`); this folder only holds tests that span areas.

- `test_import_boundaries.py`: enforces the "who may import whom" table in the root AGENTS.md.
- `test_contracts.py`: every area's output (bank logs, labels, decisions, evidence) validates against `contracts/`.
- `test_golden_end_to_end.py`: each golden session in `contracts/examples/` gets its expected action and at least 3 reason codes.
- `test_invariants.py`:
  - no network or LLM imports in `engine/`;
  - a degraded lane forces at least `step_up`;
  - a missing extended field never raises the score;
  - the same input always gives the same output.
