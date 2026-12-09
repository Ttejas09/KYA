# Review of branch `step-2.3-bots`: bank (PLAN 1.2–1.6) and bots (PLAN 2.3) fix guide

- **For:** the builder of the mock bank and the scripted bots, and the AI coding agent working with them.
- **From:** the lead's review, 2026-12-09.
- **Branch reviewed:** `step-2.3-bots` at `314dae5`. It already contains `step-1.2-mock-bank`.

**Agent: read this whole file before changing anything.** Then read [AGENTS.md](../../AGENTS.md), [bank/AGENTS.md](../../bank/AGENTS.md) and [actors/AGENTS.md](../../actors/AGENTS.md). Do the work in the order below. Every item has an id (B1, K3, …); quote it in commit messages.

---

## 1. Verdict

**Not merged yet.**

**Good work that stays:**
- **Bank:** every flow exists and works: login, balance, add payee, transfer, shop, bill payment with bill fetch, payment requests, sign-up and support chat. The three rails are done. Every log the bank writes passes the current event contract (`python kya.py validate`), and also passes the base contract after `to_base()`.
- **Bots:** three frameworks, each with naive and stealth versions, and no stealth plug-ins. They reach the bank only over HTTP or a browser. The httpx and Selenium bots complete their tasks and produce valid logs.

**Why it can't merge yet:**
1. Your branch was cut at step 0.6. `main` is now **7 commits and 6 contract versions ahead** (section 3).
2. Merging as-is would **break `python kya.py test` for everyone**.
3. Some bank behaviour would quietly **corrupt every dataset** built from it: split sessions, a wrong `new_payee`, and answers leaking into logs.

Fixing the blocking items (section 5 for the bank, section 6 for the bots) is what's needed to merge.

---

## 2. Ground rules (from AGENTS.md; they apply to every change)

- **Stay inside your areas:** `bank/` and `actors/bots/`.
  - **Allowed outside them:** the `bank` command in `kya.py`, your dependency lines in `pyproject.toml`, a `docs/LEARNING_LOG.md` entry per step, and `docs/decisions/bank-framework.md`.
  - **Don't edit** `contracts/`, `common/`, `simulation/`, `docs/PLAN.md` or other areas. If a contract looks wrong, stop and ask the lead.
- **Don't tick PLAN boxes.** The lead ticks them after review. Your branch must end with `docs/PLAN.md` identical to `main`'s.
- **No new libraries without the lead's OK** (AGENTS.md §8). `python-multipart` is pending: keep it for now (decision D4).
- **Never weaken or delete a test to make it pass.**
- **Synthetic data only:** no real company, bank, biller or person names; no real phone numbers or UPI handles. Use `@okfake`-style handles as in the goldens.
- **No labels or answers in logs** (AGENTS.md §10). Not even through names: no "mule", "bot", "farm", "scam" or "attacker" in any identifier, name or note a bot sends.
- **Small commits**, each under about 200 changed lines where possible.

---

## 3. Step 0: bring your branch up to date with `main`

Work only on `step-2.3-bots`. Stop using `step-1.2-mock-bank`; the lead deletes it after the merge.

```
git fetch origin
git switch step-2.3-bots
git merge origin/main
```

**Expected conflict: `kya.py` only.** Resolve it like this:
- In `NOT_BUILT_YET`, keep `main`'s lines (`"service": "2.6"`; `engine` was renamed to `service` in step 0.7), and **delete the `"bank": "1.2"` line**.
- Keep **both** functions, `cmd_golden` (from `main`) and your `cmd_bank`.
- Keep **both** parser blocks, `golden` and `bank`.

Then make `PLAN.md` equal to `main`'s, and finish the merge:

```
git checkout origin/main -- docs/PLAN.md
git add kya.py docs/PLAN.md
git commit                      # message: "Merge main into step-2.3-bots"
python kya.py test
python kya.py lint
```

`actors/__init__.py` and `pyproject.toml` merge automatically. Check after the merge:

```
git diff origin/main -- docs/PLAN.md     # must print nothing
```

---

## 4. What changed on `main` since your branch (step 0.6 → step 0.12)

| Step | Contract | What changed | What it means for you |
|---|---|---|---|
| 0.7 | 1.4.0 | New event **`payment_outcome`**; new area `service/` with `POST /score` and `POST /observe`; `kya.py engine` became `kya.py service`; [STATE_STORE.md](../../contracts/STATE_STORE.md) | The bank must log `payment_outcome` after acting on a decision, and send finished sessions to `/observe` (B5). |
| 0.8 | 1.5.0 | Reason-code catalogue `contracts/reason_codes.toml`; the validator prints UTF-8 | Nothing to build. |
| 0.9 | 1.6.0 | **11 golden sessions** in [contracts/golden/](../../contracts/golden/README.md); the fictional biller **`citypower`**; attacker handle `billpay-help@okfake` | Goldens G08–G11 define what your bots must look like (K3). Billers must be fictional (B4). |
| 0.10 | — | `docs/decisions/assumptions.md`; **`tests/test_doc_links.py`**: every relative link in every Markdown file must exist | Any `.md` you add must have working links. |
| 0.11 | — | [licences.md](../decisions/licences.md): every library's licence checked | New libraries need the lead's OK (D4). |
| 0.12 | 1.7.0 | Human task cards in `actors/humans/`; label field `human_setup`; `actors/__init__.py` added on `main` | The bank must support the cards (B7). Bots never write labels, so `human_setup` doesn't affect you. |

Read [contracts/CHANGELOG.md](../../contracts/CHANGELOG.md) entries 1.4.0 to 1.7.0, [EVENTS.md](../../contracts/EVENTS.md) (especially "For the bank team") and the golden index [contracts/golden/README.md](../../contracts/golden/README.md).

---

## 5. Bank fixes

`file:line` references are to your branch at `314dae5`.

### Blocking (must be done before merge)

**B1. One log per visit.**
- **Problem:** login, sign-up and logout each start a new log session (`bank/app/routes.py:260, 272, 311`, `rotate_log_session`). Failed logins land in one file, and the successful login plus everything after it in another. GET /signup and POST /signup are in different files. Logout leaves a one-event file.
- **Why it matters:** credential stuffing (G08), sign-up farms (G10) and the actor lane's login typing evidence are all invisible when a visit is split. The goldens (G01, G08, G10, G11) each keep login or sign-up and everything after it in **one** session.
- **Required behaviour:**
  - A **visit** starts at the first request without a valid log-session cookie. Set a cookie (e.g. `kya_session`) holding the log session id, **separate from the auth cookie**.
  - Login and sign-up **keep** the same log session id. Events before login have no `principal_id`; events after it carry it.
  - A visit **ends** at logout (logout is its last event), after **30 minutes idle**, or at server shutdown. Then the file is finished (sorted by timestamp, EVENTS.md) and, in live mode, posted to `/observe` (B5).
  - A client that doesn't keep cookies (some plain-HTTP bots) gets a new session per request. That's real bot behaviour; don't "fix" it server-side.
- **Tests:**
  - Two failed logins, then a successful login, then 3 balance reads: **one** log file, all events with one `session_id`.
  - Sign-up from GET to the dashboard: one file.
  - Logout ends the file, and the next request starts a new one.

**B2. `new_payee` is wrong.**
- **Problem:** `routes.py:64-68` returns `False` for any saved payee, even one never paid.
- **The contract** (`event.base.schema.json`, `transaction.new_payee`): "True when this customer has never paid this payee before."
- **Fix:** `new_payee = not any(earlier transaction from this customer to this payee whose outcome was executed or pending)`. Whether the payee is saved doesn't matter.
- **Test:** add a payee, then pay it, and the transaction has `new_payee: true`. Pay it a second time and it's `false`.

**B3. Validate and clean everything before it's written. The server enforces privacy, not the browser.**
- **Problem:** `/events` passes `device`, `client` and details through raw (`routes.py:209-227`). A crafted `input_change` with `element_id: "login-password"` and `value: "demo123"` was written to the log. Some inputs also produce invalid logs:
  - payee `"bad id@okbank"` fails the `payee_id` pattern, yet the payment executes;
  - `amount 0.001` is logged as `0.0`;
  - `timestamp_ms: "abc"` gives HTTP 500;
  - `timestamp_ms: 1` is accepted.
- **Required behaviour:**
  - **Values:** on the server, drop `input_change.value` unless `element_id` is on a **server-side allowlist** of payee-identifier and amount fields. Drop `key` from keystrokes (already done).
  - **Device and client:** keep only the schema's fields. Replace `device_hash` with HMAC-SHA256(server secret, client value). Read the secret from the environment variable `KYA_HASH_SALT` (and add the name to `.env.example` in your PR). Do the same for `network_hash` (`bank/app/logger.py:14` hard-codes the salt today).
  - **Timestamps:** reject any `timestamp_ms` that isn't an integer, or that falls outside [visit start − 5 s, server now + 5 s].
  - **Payees and amounts:** reject or return HTTP 400 for payee ids that don't match `scheme:value`. Round amounts to paise **before** the "> 0" check. Until PLAN 1.1 adds the shared normaliser to `common/`, lower-case and strip ids yourself, then switch to the `common` function when it lands.
  - **Final gate:** run `common.contracts.event_problems(event, "extended")` on **every** event before writing it. Drop invalid ones and count the drops (log a warning). Never write an invalid event.
- **Tests:**
  - the password value never reaches the file;
  - each bad input above is rejected and the log stays valid;
  - every log written in the test suite passes `session_problems`.

**B4. Fictional names only.**
- **Problem:** `bank/app/store.py:358-394`, `bank/rails/rails.py:63-65` and `bank/app/templates/bills.html:7` use **BESCOM, JioFiber, IGL**, which are real companies.
- **Fix:** use `citypower` for electricity (as in the goldens), and invent the others. Check each new name isn't a real Indian brand; when unsure, add "Demo". Keep all seed billers, merchants and customers in **one seed file** (e.g. `bank/app/seed.json`), so PLAN 1.12's synthetic customers can replace it later.

**B5. The decision step.** This is required by [EVENTS.md](../../contracts/EVENTS.md) steps 2–3. Today nothing calls the scorer, and no `payment_outcome` is logged.

- **Order for every payment:**
  1. Log the `transaction` event **before** acting (already done).
  2. Get the decision (below).
  3. Act on it.
  4. Log `payment_outcome {transaction_event_id, decided_action, status}`.
- **Getting the decision:** put it in one function, e.g. `ask_scorer(events) -> decision`.
  - **Live mode** (environment variable `KYA_SCORER_URL` is set): send `POST {KYA_SCORER_URL}/score` with body `{"events": [...the visit's events so far, including the transaction...]}`.
    - The response is a decision ([DECISION.md](../../contracts/DECISION.md)). Use its `action`.
    - **Timeout 500 ms. Any error, timeout or invalid response → act as `step_up`** (AGENTS.md invariant 4: allow is never the failure default).
    - The request body is **provisional (D2)**; the lead freezes it in PLAN 2.6. That's why it lives in one function.
  - **Record mode** (`KYA_SCORER_URL` not set): this is the default while collecting data, before the scorer exists. Don't call anything; the bank allows every payment. Log `decided_action: "allow", status: "executed"` (D1).
- **Acting on the action:**
  - `allow` → execute; status `executed`.
  - `step_up` → show a simple confirmation page (payee, amount, Approve / Cancel). Approve → `executed`, Cancel → `declined`. The real intent-confirming step-up is PLAN 3.11; keep this one in `bank/stepup/` so 3.11 can replace it. If the decision has an `agent_challenge`, treat it as step-up for now; challenges are PLAN 3.10.
  - `hold` → don't execute; show "on hold"; status `pending`.
  - `block` → don't execute; show "declined"; status `declined`.
  - The schema enforces: allow ⇒ executed; block ⇒ declined; step-up ⇒ executed or declined.
- **`/observe`:** in live mode, when a visit ends (B1), `POST {KYA_SCORER_URL}/observe` with `{"events": [...]}`. Fire and forget; a failure is logged as a warning and must not break the bank. In record mode, skip it.
- **The bank must never import `engine/`, `service/` or `jobs/`**: HTTP only.
- **Tests:** use a fake scorer (a tiny local FastAPI app or a monkeypatched `ask_scorer`) returning each of the four actions. Check the page shown, the outcome event and the status. Scorer down → step-up. Record mode → allow/executed.

**B6. `python kya.py bank` must start the bank** after the merge (section 3).

### Should fix (before human sessions or bot volume runs)

**B7. Needs from the human-session protocol.** See [SESSION_PROTOCOL.md](../../actors/humans/SESSION_PROTOCOL.md) and [TASK_CARDS.md](../../actors/humans/TASK_CARDS.md).
- Show the **session id on the logout page**.
- Pages must **work on phones**: a viewport meta tag and a layout that fits 360 px.
- Each card's flow must be reachable: support chat (H09), a shop link per merchant (H05), payment requests (H06), sign-up (H07).
- The friend's message page (H08) and the scam pages (H10) live on the attacker site (PLAN 1.10), not in the bank.

**B8. `content_view` gaps.** Every piece of third-party text the bank shows must be logged as `content_view` (PLAN 1.3), including pages re-rendered after a POST (`routes.py:576, 801, 855`). Missing today:
- product titles and descriptions;
- the requester's `from_name` on payment requests;
- the biller's `customer_name`;
- notes and payee names shown in the dashboard history (`dashboard.html:44-46`; a request note is copied in at `routes.py:791`).

**B9. Telemetry fidelity** (`bank/telemetry/telemetry.js`). These feed the actor lane, so they matter:
- **`input_change.source`:**
  - a dropdown picked with the mouse is `typed` (a user action);
  - browser autofill is `autofill` (detect via the `:autofill` / `:-webkit-autofill` state or `inputType`);
  - `programmatic` is for values set by script. Today a direct `el.value = …` write logs nothing. Detect it by watching the value setter or comparing values on `blur`/`submit`.
- **Click coordinates:** use **page** coordinates (`pageX`/`pageY`), as the schema says, not viewport ones.
- **Traceable fields:** mark the payee and biller dropdowns `data-traceable`, and keep the server allowlist (B3) in sync.

**B10. One `page_view` per page** (D3). Today a JS browser gets two: one from the server and one from telemetry.
- The **server** logs the page view for every HTML page it serves. It works without JS and has `referrer_origin` (from the `Referer` header) and `prefill` (from the query string).
- **`telemetry.js` doesn't send `page_view`.** It attaches `device` and its `client` fields to the **first event it sends** from each page. Any event may carry `device`/`client` (EVENTS.md).

**B11. Logger performance.** `bank/app/logger.py` rewrites the whole file on every event and keeps every session in memory.
- **Fix:** append one line per event while the visit runs, and sort and finalise once at visit end.
- **Latency:** scoring needs p95 ≤ 30 ms, so don't let logging slow requests down.

**B12. Match the goldens where it's cheap.**
- Use `C0101`-style customer ids (in the seed file).
- Add a **confirm page** before a payment executes (the goldens use `/transfer/confirm` and `/bills/confirm`).
- Give the logout form an `id`.

---

## 6. Bot fixes

### Blocking (must be done before merge)

**K1. The suite must run on a standard setup.**
- **Problem:** `actors/bots/__init__.py:3-5` imports all three bots up front, so without selenium and playwright, even `import actors.bots.http_bot` fails. `kya.py setup` installs only `.[dev]`, so `python kya.py test` stops for everyone. With the libraries installed, the Playwright tests still fail when the browsers aren't downloaded. And the Selenium tests silently download Chrome.
- **Fix:**
  - **`__init__.py`:** import nothing heavy, or import each bot lazily inside a function.
  - **Mark the tests:** every test that drives a real browser gets `@pytest.mark.browser`, and is **skipped unless the environment variable `KYA_BROWSER_TESTS=1` is set** (D5). Inside those tests, also call `pytest.importorskip("selenium")` / `pytest.importorskip("playwright.sync_api")`.
  - **httpx tests** always run.
  - **Never download browsers during tests.**
- **Check:**
  - in a fresh venv with only `python kya.py setup`, `python kya.py test` is green;
  - with `pip install -e .[dev,actors]`, `playwright install chromium` and `KYA_BROWSER_TESTS=1`, all bot tests pass.

**K2. No answers in the data a bot sends.**
- **Problem:** the defaults `mule_identifier="mule.acct@okbank"` and `signup_prefix="botfarm"` (`actors/bots/tasks.py:67-69`) end up in transaction events and UPI ids, and a payee is named "Mule Recipient".
- **Fix:**
  - Every identity, payee, amount and name comes **from the caller** (the orchestrator, PLAN 2.1) through `TaskSpec`.
  - Defaults, used only for tests, must look like ordinary synthetic users: names such as `riya.k42@okfake`, generated from the seed.
- **Test:** run every task, then scan the resulting logs case-insensitively for `mule|bot|farm|scam|attack|fraud|stuff|scrap`. There must be no hits.

**K3. Make the typology scripts match the goldens.** Open each golden's `log.json` and `expected.json` in [contracts/golden/](../../contracts/golden/README.md).

| Task | Golden | It must do this |
|---|---|---|
| credential stuffing | G08 (httpx, about 9 s, 14 api_calls) | Use **one** HTTP session (cookie jar). Try a list of (username, password) pairs fast; naive spacing is fixed, stealth spacing is jittered. Usually some pair is valid: **log in, then read the balance once**, and stop. If none works, end after the list. Never wait for a browser element that only appears on failure (`selenium_bot.py:85,108` times out on success). |
| balance scraping | G11 (Selenium, about 8 s) | Log in once, then **read the balance K times** (default 25, configurable) in quick succession, and do nothing else. Today it reads once (`http_bot.py:62-68`). |
| mule forwarding | G09 (Playwright, about 2 s) | **Log in as the mule account** (given by the caller), read the balance, then **send most of it** (balance minus a small remainder) to the **collector** payee (given by the caller; an existing payee, so `new_payee` is false as in G09). Today the bot logs in as an ordinary customer and pays the mule, which is the reverse. The earlier "many payers → mule" money is seeded history (PLAN 1.12), not this bot. |
| sign-up farm | G10 (Selenium, under 1 s) | **One sign-up per visit.** A farm run = N visits from the **same device profile** (same user agent, screen and language), each signing up one new identity from the caller. Device reuse across visits is the signal. Return all N session ids (K5). |

- **Map each task to its label typology** for the orchestrator: credential_stuffing, scraping, mule_farming, synthetic_identity_onboarding. Put the mapping in `actors/bots/tasks.py`.
- **`fast_transfers`** has no typology and no golden. **Remove it** unless the lead asks to keep it (D6).

**K4. A `mimicry_level` setting.**
- Add `BotSettings.mimicry_level: int = 0`.
- **Only level 0 exists now:** today's behaviour, naive or stealth.
- Values 1–3 must raise `NotImplementedError("mimicry levels 1-3 come in PLAN 4.1")`. PLAN 4.1 adds curved mouse paths, human-like pauses and typos.
- The label needs this value for every bot session (`contracts/LABELS.md`).

**K5. Return every session id; never crash a run.**
- **Session ids:** `BotResult.session_id` → **`session_ids: list[str]`**, every visit the run created, in order. Read them from the bank's log-session cookie (B1) after each visit. Every log a run produces must be attributable, or the orchestrator can't label it.
- **Failures:** any failure inside a run (timeout, HTTP error, element not found) → return `completed=False` with `details["error"]`, plus the session ids so far. **Don't raise.** PLAN 2.4 keeps failed runs.
- **Test:** a run against a stopped bank returns `completed=False` without raising.

### Should fix (before volume runs)

**K6. Determinism.**
- All randomness comes from `random.Random(settings.seed)`: credential order, jitter and identities.
- The same seed gives the same planned sequence of actions and waits.
- **Test:** compare the plans of two runs with the same seed.

**K7. A command-line entry point for smoke tests:** `python -m actors.bots --framework httpx --task scraping --stealth --seed 7 --bank-url http://127.0.0.1:8000`, which prints the `BotResult` as JSON. The orchestrator (PLAN 2.1) will call `run()` directly; this is for people.

**K8. Stealth fidelity.** These are all configuration only, with no plug-ins:
- take the user-agent version from the real browser instead of hard-coding `Chrome/131` (`tasks.py:18-22`);
- make `en-IN` actually apply: the `--lang` flag plus an `Accept-Language` header or preference (logs show `en-GB` today);
- use a realistic window size from a seeded list, different from naive's 800×600;
- stealth Playwright may run headed where a display exists.

**K9. More tests:**
- naive and stealth differ where expected (for example `automation_flag`, user agent);
- every produced log passes `session_problems(to_base(events), "base")` as well as extended;
- determinism (K6);
- multi-visit runs (sign-up farm).

---

## 7. Decisions the lead is still to confirm (build the default now)

| Id | Question | Default to build |
|---|---|---|
| D1 | What the bank does before the scorer exists | Record mode: allow and execute everything; log `decided_action: "allow", status: "executed"` |
| D2 | `POST /score` and `/observe` request body | `{"events": [...]}`, kept in one function so it's a one-line change when PLAN 2.6 freezes it |
| D3 | Who writes `page_view` (EVENTS.md says telemetry; PLAN 1.6 says the server) | The server writes it; telemetry attaches `device`/`client` to its first event per page |
| D4 | New dependency `python-multipart` (not on the AGENTS.md §8 list) | Keep it; the lead approves or replaces it |
| D5 | Browser tests in the normal test run | Opt-in with `KYA_BROWSER_TESTS=1` |
| D6 | The extra `fast_transfers` bot task | Remove |

If the lead decides differently, they'll tell you, and only the affected item changes.

---

## 8. Definition of done (check every box in your PR description)

- [ ] `origin/main` is merged in; `git diff origin/main -- docs/PLAN.md` prints nothing.
- [ ] Fresh venv with only `python kya.py setup`: `python kya.py test` is green, and `python kya.py lint` is clean.
- [ ] With the `actors` extra, the Playwright browsers and `KYA_BROWSER_TESTS=1`: all bot tests pass.
- [ ] `python kya.py bank` starts the bank.
- [ ] B1–B5 and K1–K5 are done, each with the tests named above.
- [ ] A test drives a whole visit and checks: one file per visit; `python kya.py validate <file>` passes; `session_problems(to_base(events), "base")` is empty.
- [ ] No real company names; no answer words in any log (the K2 scan).
- [ ] A short `docs/LEARNING_LOG.md` entry for the bank (1.2–1.6) and one for the bots (2.3): what was built, why, and one judge question with its answer.
- [ ] A pull request from `step-2.3-bots` into `main`. The lead reviews, merges and ticks the PLAN boxes.

If anything here conflicts with a contract or the design, or a fix needs a change outside your areas, **stop and ask the lead** rather than working around it.
