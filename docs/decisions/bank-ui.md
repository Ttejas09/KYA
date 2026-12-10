# Bank front-end: the brief's open decisions, and the design freeze

- **Date:** 2026-12-10 (decided by the lead, when merging `step-bank-ui-upgrade` as `2c07529`)
- **Brief:** `bank/FRONTEND_UPGRADE.md`, section 8 (decisions for the lead) and section 2.11 (freeze)
- **Rule used for every choice:** keep what is built and adds no work; the scorer never reads how a page looks, so none of these choices touches detection.

## Decisions

| # | Question (brief §8) | Decision | Why |
|---|---|---|---|
| 1 | Brand name | **"KYA Synthetic Bank"**, with the "Sandbox" badge on every page | Honest, and no risk of matching a real bank. Already built. |
| 2 | Indian number format (`₹84,500.00`) | **Not adopted.** Amounts stay `₹84500.00` | It needs a new display filter and changes two test strings. The plain-HTTP bot's balance regex and every test already match the current form. |
| 3 | `autocomplete` attributes (`username`, `current-password`, `new-password`) | **Kept**, as built | Correct HTML, and it serves the password-manager users in the fairness slice (label `human_setup`). Decided before any session is recorded, so every session sees the same form. |
| 4 | Security notice on the dashboard | **Kept**, as built | Real banks show one. Every session sees it, humans and agents alike, so it can't separate them. |
| 5 | Freeze date | **Frozen on 2026-12-10**, at merge `2c07529` | Before the first recorded session (none recorded yet). |

**Left as built, also to add no work:**
- Account numbers are shown in full, not masked.
- Dates are shown the way the server writes them (`2026-12-08 18:15`).
- A transfer is one step: the form pays at once. The confirm page (`POST /transfer/confirm`) stays unreachable from the UI; if it is ever wired up, it must first show the real payee id, not the typed name.

## What the freeze means

- Templates, CSS, images and `bank.js` don't change from here on without the lead's approval **and** a plan to re-record. Layout shapes behaviour, so sessions recorded on two designs would let the actor model learn "which design" instead of "who is driving" (brief §2.11).
- Fixes to server logic (`routes.py`, `rails/`) are not design changes and stay allowed.
- `bank/tests/test_ui_contract.py` and the browser bot tests keep the frozen pages from drifting.

## The brief's "Done when" (section 7)

| Item | Status |
|---|---|
| The rules on one screen hold; `test_ui_contract.py` enforces 2.2–2.5 | Yes (strengthened in review: duplicate ids, clickables without an id, all 13 pages) |
| Tests, browser tests and lint pass | Yes: on main, 787 tests, 28 of 28 browser bot tests, lint clean |
| Screenshots of every page at 1440 and 390 px approved | Reviewed during the merge review (all pages at 7 sizes in Chromium); the lead accepted the merge |
| Keyboard, zoom, no-JavaScript, offline and screen-reader checks | Keyboard, no-JavaScript and offline checked by script; 360 px checked. Zoom and screen reader **not done** |
| Every asset credited, every licence recorded | Yes (`docs/decisions/licences.md`, `bank/app/static/img/CREDITS.md`) |
| Design frozen, freeze date in `docs/CONTEXT.md` | Yes, 2026-12-10 |
