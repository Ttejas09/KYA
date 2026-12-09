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

## Step 0.3 — Mandate schema and signed form (2026-12-09)
- **Built:**
  - `contracts/mandate.schema.json`: every field from design p.11, limits in whole rupees.
  - `common/canonical.py`: the exact bytes that get signed.
  - `contracts/MANDATE.md`: the human guide.
  - The example mandate and hand-written canonical test vectors.
  - `mandate_problems()` and `python kya.py validate --mandate`.
  - 56 new tests.
- **Why:** a signature covers bytes, not meaning. Without one agreed byte form, the same mandate could sign differently on two laptops, and a genuine mandate would be "forged".
- **Key ideas:**
  - The signed bytes = the label `KYA-MANDATE-v1` + canonical JSON (RFC 8785: keys sorted, no spaces, UTF-8), without the signature field.
  - No decimals in signed data.
  - A broken mandate is **evidence, not a broken log**. The log accepts it, so the authority lane can see it and block it.
- **Judge question → answer:**
  - *"Can a hijacked agent raise its own spending limit?"*
  - No. The limit is inside the signed bytes. Changing ₹5,000 to ₹50,000 changes the bytes, so the customer's signature no longer verifies, and that's an automatic block. `test_changing_any_signed_field_changes_the_bytes` shows it for the limit, the payee and the expiry.
