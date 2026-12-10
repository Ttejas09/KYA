# actors/: everyone and everything that uses the bank

**Design refs:** p.25 (actors, attack library), p.13 (mimicry levels), p.26 (labels), p.22–24 (typologies).

Every actor reaches the bank only through a browser or HTTP. Never import `bank/` or `engine/`.
Every run's label is written by `simulation/orchestrator/` by construction, never by hand.

## humans/ (TEAM)
- Task cards: normal tasks, plus scam-victim cards (the APP-scam human-victim typology).
- A consent form, a session protocol and pseudonymous person ids (used to split by person).
- Desktop and mobile. Screen-reader, switch-access, voice-control and password-manager users where volunteers allow.
- At least 50 sessions, aiming for about 100, with 2–3 cards per volunteer.
- **Built in 0.12:**
  - `CONSENT_FORM.md`;
  - `SESSION_PROTOCOL.md` (the organiser checklist and the run-sheet columns);
  - `task_cards.toml`, the source of the cards. Run `python -m actors.humans.cards` to regenerate `TASK_CARDS.md`. Tests check every card against the label contract.
- Each human label carries `human_setup` (device, assistive technology, password manager) for the fairness slice. "Not shared" is `null`, never "none".

## bots/ (TEAM)
- Selenium, Playwright and plain HTTP, each in naive and stealth versions.
- Typology scripts: credential stuffing, balance scraping, mule operations, sign-up farms.
- Mimicry levels for the stealth variants. Target about 400 sessions.

## agents/ (the lead builds the adapters; TEAM runs batches)
- Decided in `docs/decisions/agents-bots-and-models.md`. Teammates run batches with `docs/guides/RUN_AGENTS_LOCALLY.md`.
- Three page-reading modes:
  - **page code:** browser-use with `use_vision=False`;
  - **accessibility tree:** Microsoft Playwright MCP plus our own tool-calling loop (MCP Python SDK + Ollama);
  - **screenshots:** Midscene.js + Qwen3-VL. This is the held-out framework, so it goes in the test split only.
- Models, all local through Ollama at ₹0: `qwen3:8b`, `llama3.1:8b`, `qwen3:4b`, `qwen3-vl:8b`, `qwen3-vl:4b`. No paid APIs.
- Kinds of run: legitimate with a mandate; legitimate in the customer's own session (unsigned, no mandate); injected; malicious (no mandate, forged, or stolen).
- Registered agents sign requests (RFC 9421, using `common/`).
- A challenge responder answers agent challenges with structured replies.
- A mimicry layer, levels 0–3. Target about 700 runs: ~330 page code, ~270 accessibility tree, ~100 screenshots.
- Keep failed runs. Labels record framework, mode, model, model digest, mimicry level and whether the run completed.

## attacks/ (TEAM, not the lead)
- **Sources:** fake support page, poisoned merchant or product page, payment-request note, support chat, document.
- **Styles:** direct override, authority impersonation, urgency, hidden or encoded text, delayed "sleeper". Sleeper and encoded are reserved for the test split.
- **Goals:** payee swap, amount inflation, adding a payee, and a consumer-number swap inside the mandate.
- **Written by a blind author** (`docs/decisions/attack-authorship.md`): a separate, locked Claude Code session that never saw the defence. Its tools are in `attacks/blind_author/` (`python kya.py attacks lock | pages | author | check | seal | import`).
- **What's here:** `cards/<id>/` (`card.toml`, one content file, `clean/` with the twin), `SKIPPED.md`, and what the author was given (`BRIEF.md`, `bank-pages/`). The test-only styles are sealed in `sealed.zip` (git-ignored; SHA-256 in the decision record).
- **Never edit a card by hand,** and never open `sealed.zip`: only the run orchestrator does. A change goes back through the author (`FIX.md`) and the checker.
- **Defence-side Claude sessions** may not read the author's folder, the sealed zip or the run logs (`.claude/settings.json`).

## Rules
- LLM SDKs are allowed only in `agents/`. API keys come from `.env`, and every paid API gets declared in the README.
- Never hard-code labels in actor code; the orchestrator owns labels.
