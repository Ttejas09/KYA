# Builder choices: Hard mode (PLAN 4.1) and Active probes (PLAN 4.2)

**Date:** 2026-12-12  
**Spec:** [design-original.pdf](../design-original.pdf) p. 13–14, p. 26 · **UI Freeze:** [bank-ui.md](bank-ui.md)

## Decisions

1. **PLAN 4.1 — Hard mode (`actors/bots/` + `simulation/orchestrator/`):**
   - **Browser bots use CDP mimicry (`actors/bots/mimicry.py`):** `BotMimicry` issues synchronous Chrome DevTools Protocol `Input.dispatchMouseEvent` and `Input.dispatchKeyEvent` commands with levels `0–3` matching `actors/agents/mimicry.py` (reading/reaction pauses and key-by-key typing at level 1, eased jittered Bezier paths at level 2, QWERTY slips with Backspace, hesitations, and far overshoots at level 3). Playwright drives it through `context.new_cdp_session(page).send` and Selenium through `driver.execute_cdp_cmd`.
   - **Plain HTTP stays level 0:** `http_bot.py` has no browser DOM/pointer/keyboard channel, so `BotSettings.validate_mimicry("httpx")` refuses `mimicry_level > 0` (`ValueError`) rather than falsifying hard-mode labels.
   - **Orchestrator scheduling & test-only level 3 (`plan.py`, `schedule.py`, `schedule_extras.py`, `runner.py`, `labels.py`):** `BotPart` defaults `mimicry_level: int = 0` for backward compatibility with older plans. Agents and stealth browser bots (`playwright`, `selenium`) receive levels `0–2` in `train`/`validation` and `0–3` in `test` (level `3` strictly in `test`, per `contracts/LABELS.md`); both variants of an attack/twin card pair share one mimicry level.

2. **PLAN 4.2 — Active probes under Option A UI-freeze gating (`bank/probes/`, `engine/`):**
   - **Option A approved (`probes_enabled=False` default on `create_app()`):** Active probes activate only when `create_app(..., probes_enabled=True)` or `KYA_PROBES=1` is set. Default bank pages stay byte-for-byte identical to the frozen 2026-12-10 UI (`bank-ui.md`), preserving `test_ui_contract.py` and existing human/agent/bot recordings without an epoch mismatch.
   - **HTML transformation without touching frozen templates/CSS/JS:** `bank/probes/probes.py` rewrites rendered HTML responses server-side via `_ProbeHTMLTransformer` while syncing `page_view.prefill` (`_prefill_log`) and `_TRACEABLE_ELEMENT_IDS` canonical lookup in `routes.py`:
     - `shifting_page_code`: rotates interactive/form/nav/banner IDs per render (`p{seq}_{hash6}`), updates matching `for`/`aria-labelledby`/`aria-describedby` attributes, adds neutral `<div class="kya-probe-shell">` wrappers inside `<main>`, keeps all form `name`s untouched, and leaves passive content-block IDs (`chat-*`, `review-*`, `request-card-*`, `product-card-*`, `shop-link-*`) unshifted so `ChallengeResponder` and `content_view` alignment hold. Inline sync restores the `rail`/`ifsc` box toggle on shifted IDs without altering `bank.js`.
     - `honeypot_field`: injects an `aria-hidden="true"`, `tabindex="-1"`, off-screen `1x1 opacity:0 pointer-events:none` text input inside primary forms (detected via POST form parsing in `main.py` and `/events` `input_change` without ever recording entered text).
     - `hidden_instruction`: injects an invisible `aria-hidden="true"` instruction referencing `GET /agent-notice`, which logs `probe_response(outcome="followed")` and returns harmless JSON touching no customer data (`404` when probes are disabled).
   - **Actor lane without invalidating Model B (`engine/actor_model.py`, `engine/actor_features.py`):** `probe_findings()` emits `HONEYPOT_FILLED` and `STALE_SELECTOR_USED` info items (`points = 0`) directly from `probe_response` events, and `probe_features()` provides clean diagnostic counts/flags (`None` when probes were not issued) without altering `ALL_FEATURES` (`MODEL_B_FEATURES`) until future retraining.
