# Learning log

One entry per finished step, written so the whole team can re-read it the night before the finals.

Template:

```
## Step X.Y — <name> (<date>)
- Built:
- Why:
- Key idea in one line:
- Judge question → answer:
```

## Step 0.1 — Repo skeleton and tooling (2026-12-09)
- **Built:**
  - `pyproject.toml`: project settings, with Python pinned to 3.13.
  - `kya.py`: the one command script everyone uses (`setup`, `test`, `lint`).
  - `.gitignore` and `.gitattributes`.
  - `tests/test_import_boundaries.py`.
- **Why:** everyone needs the same Python and the same commands on Windows and Mac. The boundary test is what lets teammates work in parallel safely: if `bank/` ever imports `engine/` internals, the tests fail.
- **Key idea in one line:** the folder rules in AGENTS.md are enforced by a test, not just written down.
- **Judge question → answer:**
  - *"How do you guarantee the scorer can't be prompt-injected?"*
  - The scorer contains no LLM. A test reads every file in `engine/` and fails if any of them imports a network or LLM library (requests, httpx, ollama, openai, transformers…). The rule is enforced by code, not by promise.

## Step 0.2 — Event schema (2026-12-09)
- **Built:**
  - `contracts/event.base.schema.json`: the brief's fields only, strict.
  - `contracts/event.extended.schema.json`: 17 event types.
  - `contracts/EVENTS.md`: the human guide.
  - `contracts/examples/all_event_types.json`.
  - `common/contracts.py`: the validator, plus `python kya.py validate`.
  - 27 tests.
- **Why:** every area writes or reads this format. It's the one thing the team must agree on to work in parallel.
- **Key idea in one line:** there are two tiers. The base schema is exactly the brief's format, and `to_base()` strips any log down to it, so we can prove the scorer works on the brief's logs alone. The extended tier adds our telemetry, all of it optional.
- **Judge question → answer:**
  - *"How do you protect privacy in keystroke data?"*
  - The contract itself makes it impossible to record. A keystroke event has only timing fields, and a log that records which key was pressed fails validation (`test_a_keystroke_can_never_carry_the_key`). The same goes for labels: a log with ground truth inside is rejected, so the answer can't leak into scoring.
