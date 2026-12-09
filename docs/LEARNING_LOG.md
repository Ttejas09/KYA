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
