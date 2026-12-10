# Bank front-end: the brief's open decisions, and the design freeze

- **Date:** 2026-12-10 (decided by the lead, when merging `step-bank-ui-upgrade` as `2c07529`)
- **Brief:** `bank/FRONTEND_UPGRADE.md`, section 8 (decisions for the lead) and section 2.11 (freeze)
- **Rule used for every choice:** keep what is built and adds no work; the scorer never reads how a page looks, so none of these choices touches detection.

## Decisions

| # | Question (brief §8) | Decision | Why |
|---|---|---|---|
| 1 | Brand name | **"KYA Synthetic Bank"**, with the "Sandbox" badge on every page | Honest, and no risk of matching a real bank. Already built. |
| 2 | Indian number format (`₹84,500.00`) | ~~Not adopted.~~ **Adopted in the redesign (below)** | First kept as built to add no work; the lead's redesign the same day adopted it. |
| 3 | `autocomplete` attributes (`username`, `current-password`, `new-password`) | **Kept**, as built | Correct HTML, and it serves the password-manager users in the fairness slice (label `human_setup`). Decided before any session is recorded, so every session sees the same form. |
| 4 | Security notice on the dashboard | **Kept**, as built | Real banks show one. Every session sees it, humans and agents alike, so it can't separate them. |
| 5 | Freeze date | **Frozen on 2026-12-10**, first at merge `2c07529`, then at the lead's redesign the same day | Before the first recorded session (none recorded yet), both times. |

**Left as built, also to add no work:**
- Account numbers are shown in full, not masked.
- ~~Dates are shown the way the server writes them (`2026-12-08 18:15`).~~ Formatted as `08 Dec 2026, 18:15` since the redesign.
- A transfer is one step: the form pays at once. The confirm page (`POST /transfer/confirm`) stays unreachable from the UI; if it is ever wired up, it must first show the real payee id, not the typed name.

## Redesign by the lead (2026-12-10, same day, before any recording)

The lead found the merged design too plain for the finals ("judges will see the website") and asked for an elegant, authentic Indian retail-bank look, taking patterns, never branding, from sites such as ICICI Bank's and AU Small Finance Bank's. No session had been recorded, so there was nothing to re-record. The freeze now covers the redesigned pages, as committed.

**The new look** (`bank/app/static/styles.css` explains each choice in its comments):
- **Jade and brass on a cool white.** Jade `#0F5C47` for actions and links, deep jade for the account panel, strip and footer; brass `#D4A85A` / `#A57A2A` as the one accent (the active tab, the seal). Green is open ground among large Indian banks (orange/maroon, purple/orange, blues), so it can't be mistaken for one. Every text pair passes WCAG AA (numbers in the CSS).
- **IBM Plex Serif** for page titles and money, **Plex Sans** for everything you operate, **Plex Mono** for UPI ids, IFSC and session ids. All three are official IBM files under the same OFL licence as before, contain ₹, and have same-width digits.
- **One bold element:** the account panel on the Balance page, engraved with a guilloche rosette (the fine-line security print on cheques and banknotes), drawn by our own script (`img/guilloche.svg`). Everything else is quiet: white panels, hairlines, no shadows.
- **The shell of an Indian net-banking site:** a thin jade strip, a masthead with the seal, the customer and **Log out**, then the navigation with a brass underline on the active page. Still nothing sticky.
- A fetched bill reads like a printed bill (tear line before the total); requests show the sender's note as a quote; the chat uses bubbles; payees and payments get initials badges.

**Decisions that changed:**

| # | Before (morning of 2026-12-10) | Now | Why |
|---|---|---|---|
| 2 | No Indian grouping (`₹84500.00`) | **Indian grouping** (`₹84,500.00`, `₹1,50,000.00`) through the display filter `inr` (`bank/app/display.py`) | Every Indian bank shows it, and `₹84500.00` looked amateur. The bots already strip commas (`parse_balance_inr`). Four test assertions changed format only (`84500.00` → `84,500.00`, `1840.00` → `1,840.00`), exactly as the brief (§2.6) foresaw. Server messages (flash text) still say `₹1500.00`: their wording is out of scope (brief rule 12). |
| — | Dates as the server writes them (`2026-12-08 18:15`) | `08 Dec 2026, 18:15`; due dates `20 Dec 2026` (filter `bank_date`) | The day before the month, as Indian banks print it. |
| — | The button said "Sign out" | **"Log out"** | The volunteers' task cards say "Log out" ten times, and brief §2.9 requires the screen to match the cards. |
| — | Account number as one run of digits | `5000 1000 0101` (filter `grouped`) | Read in blocks of four, as on a cheque. Shown in full, still not masked. |

**Kept on purpose:**
- Every element id, form address, method and field name; `data-traceable` on exactly the 8 fields; the telemetry script on every page; `#account-balance` holding only the amount (`test_ui_contract.py` checks all of it, and still passes).
- **The wording on the study surfaces:** the step-up heading and its sentence, the payment-requests warning line, the support chat, the transfer labels. No new scam advice anywhere: tips such as "ignore urgent requests" on the login page would prime volunteers before the scam cards (H09, H10) and change the data. The only security line is the one already shown on the login page and the dashboard.
- **New fields or new data:** none. New links have their own ids (`footer-payees`, `footer-transfer`, `footer-requests`).
- **Transaction notes on phones** are re-stacked under each payment instead of scrolling out of sight: they are logged as seen (`content_view`, remark), so they must be on screen at load.

**Checked:**
- `python kya.py test` (802 tests) and lint;
- all 28 real-browser bot tests (`KYA_BROWSER_TESTS=1`);
- a live check of every page at the five bot windows plus 390 and 360 px (105 page views): no control covered, no sideways scroll, no broken image, no console error, every request to `127.0.0.1`;
- keyboard focus visible.
- Still not done: the 200 % zoom check and a screen-reader pass.

## What the freeze means

- Templates, CSS, images and `bank.js` don't change from here on without the lead's approval **and** a plan to re-record. Layout shapes behaviour, so sessions recorded on two designs would let the actor model learn "which design" instead of "who is driving" (brief §2.11).
- Fixes to server logic (`routes.py`, `rails/`) are not design changes and stay allowed.
- `bank/tests/test_ui_contract.py` and the browser bot tests keep the frozen pages from drifting.

## Changes approved after the freeze

- **2026-12-10, forms filled from links** (approved by the lead: "do what is best"; PLAN 1.10 note from 2.5). A link such as `/transfer?amount_inr=500` fills that page's form, keyed by each field's `name`, as the attack brief promised its author (design p.16: a payee "prefilled by an outside link or QR code").
  - The templates gain a `value` or `selected` attribute only when a link fills that field. A page opened without one renders byte for byte as before; this was checked by rendering all six form pages from the previous commit and from this one.
  - Never a password or a hidden field. `page_view.prefill` now lists only the fields really filled, under their element ids, as the contract defines it: the page and the log share one answer, following the HTML standard's rules for what a browser shows (fixed after the 1.10 review).
  - No session had been recorded, so there is nothing to re-record.
- **2026-12-10, forms sent from other sites are refused** (server logic, `bank/app/main.py`): a POST whose `Origin` is another site gets 403. Outside a live visit, which is always the case for a browser, it is logged nowhere (no stray visit); a client that sends the visit cookie anyway has it logged there as an `api_call`. This keeps the brief's other promise: "The bank ignores forms submitted from other sites."

## The brief's "Done when" (section 7)

| Item | Status |
|---|---|
| The rules on one screen hold; `test_ui_contract.py` enforces 2.2–2.5 | Yes (strengthened in review: duplicate ids, clickables without an id, all 13 pages) |
| Tests, browser tests and lint pass | Yes: 787 tests at the merge; 802 after the redesign; 28 of 28 browser bot tests both times; lint clean |
| Screenshots of every page at 1440 and 390 px approved | Reviewed during the merge review (all pages at 7 sizes in Chromium); the lead accepted the merge |
| Keyboard, zoom, no-JavaScript, offline and screen-reader checks | Keyboard, no-JavaScript and offline checked by script; 360 px checked. Zoom and screen reader **not done** |
| Every asset credited, every licence recorded | Yes (`docs/decisions/licences.md`, `bank/app/static/img/CREDITS.md`) |
| Design frozen, freeze date in `docs/CONTEXT.md` | Yes, 2026-12-10 |
