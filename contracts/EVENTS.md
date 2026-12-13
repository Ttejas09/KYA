# The event contract: a guide for people

The machine-checkable versions are [event.base.schema.json](event.base.schema.json) and [event.extended.schema.json](event.extended.schema.json).
**Check any log with:** `python kya.py validate <file>`. Add `--base` to check against the base schema only.
**A complete example:** [examples/all_event_types.json](examples/all_event_types.json).

## A session log

- One file holds one session: a JSON list of events in time order (`.json`), or one event per line (`.jsonl`).
- **Every event has:**
  - `session_id`
  - `event_id`, unique within the session
  - `timestamp_ms`, on the server clock
  - `event_type`
- **Optional on any event:** `page`, `element_id`, `device`, `client`. The extended schema adds `principal_id` and `agent_id`.
- **Rule of thumb:** an event of type T may carry a details object named T. For example, a `click` event carries `click: {...}`.
- **Base vs extended:**
  - *Base* means exactly the brief's fields (design p.10).
  - *Extended* means our documented additions (design p.10–11). Every addition is optional.
  - `to_base()` in `common/contracts.py` strips a log back to base, so we can show the scorer also works on the brief's format alone.

## Event types

| Type | Tier | Written by | Details object |
|---|---|---|---|
| `page_view` | base | telemetry.js on page load (attach `device` and `client`) | `page_view`: referrer_origin, prefill (optional) |
| `click` | base | telemetry.js | `click`: x, y, button, target box (optional) |
| `keystroke` | base | telemetry.js | `keystroke`: dwell_ms, flight_ms, backspace (optional; **never the key**) |
| `form_submit` | base | telemetry.js | none |
| `api_call` | base | bank server, for every API request | `api_call`: method, path, status, duration_ms (optional) |
| `transaction` | base | bank server, when a payment is submitted, **before** it runs | `transaction` (required), plus `agent_mandate` when the agent presented one in the `KYA-Mandate` header ([MANDATE.md](MANDATE.md)) |
| `mouse_move` | extended | telemetry.js, in batches of at most 200 samples | `mouse_move.points[]`: dt_ms, x, y |
| `scroll` | extended | telemetry.js | `scroll`: dx, dy, viewport_top, viewport_height |
| `input_change` | extended | telemetry.js, whenever a field's value changes | `input_change`: source (typed / pasted / programmatic / autofill), length, value |
| `content_view` | extended | bank server, when it shows third-party text | `content_view`: content_id, source, text, identifiers, injection_flag |
| `probe_issued`, `probe_response` | extended | bank server (PLAN 4.2) | probe_id, probe, outcome |
| `agent_identity` | extended | gateway, on every agent request (PLAN 1.9) | signature, key_thumbprint, failure_reason |
| `name_lookup` | extended | gateway (PLAN 3.13) | payee_id, result |
| `bill_fetch` | extended | bank server | payee_id, status, amount_due |
| `agent_challenge`, `agent_reply` | extended | bank server (PLAN 3.10) | challenge_id, question / claimed_source, cited_event_id, mandate_field |
| `payment_outcome` | extended | bank server, **after** it acts on the decision | transaction_event_id, decided_action, status (executed / declined / pending). **The scorer never reads it**; only the after-session updaters do (`STATE_STORE.md`). |

## Payee identifiers

A payee identifier is always written as `scheme:value`, in its one normalised spelling, so the same payee always matches itself (payee origin, design p.16). Build ids only with `common/identifiers.py`; `normalise_payee_id()` rewrites an existing id.

| Scheme | Example | Meaning | Rule |
|---|---|---|---|
| `upi` | `upi:ramesh@okfake` | UPI ID | lower case (p.16) |
| `acct` | `acct:1234567890@FAKE0001234` | account number @ IFSC | digits only (spaces and hyphens removed), then `@`, then the IFSC in upper case: 4 letters, `0`, 6 letters or digits (RBI) |
| `bbps` | `bbps:citypower/123456789` | biller / consumer number | biller id lower case; consumer number upper case (spaces removed) |
| `merchant` | `merchant:m-0042` | our merchant id | lower case |

**In one line:** names typed online are lower case; codes printed on paper (IFSC, consumer numbers) are upper case. Spaces around a value are trimmed. Spaces inside are removed only from account and consumer numbers, because people type numbers in groups. Anywhere else a space inside is refused, because joining `ramesh k@bank` into `rameshk@bank` could turn one payee into another. Anything that can't be a payee is refused. Why IFSC is upper case: `docs/decisions/payee-identifiers.md`.

## Privacy rules (the schema rejects logs that break them)

- Never record **which key** was pressed. A keystroke carries timing only, and a `key` field fails validation.
- `value` is recorded **only** for payee-identifier and amount fields. It's `null` for every other field, and never a password.
- Device and network details are salted **hashes**, never raw IDs or IPs.
- **No labels inside logs.** Unknown fields are rejected, so ground truth can't leak into scoring.
- All customers, names, accounts and money are synthetic.

## Timestamps

Timestamps are milliseconds since 1970 on the **bank server's clock**. When a page loads, telemetry.js asks the server for its time and corrects its own clock by the difference. The bank writes each log sorted by timestamp.

## Arrival order (1.12.0)

- **The bank numbers each visit's events as they reach it:** `event_id` is `e` and a number (`e0001`, `e0002` …), counting up in arrival order. The goldens' `e001` … follow the same rule.
- The log is sorted by **timestamp**, not arrival. A telemetry batch can arrive after a payment was scored and still sort before it (81 events in the first 85 recorded visits did).
- **What the scorer saw for a payment** is exactly the visit's events numbered up to the payment's own `transaction` event: the bank writes that event, then sends what had arrived by then. `events_seen_by_scorer(log, transaction_event_id)` in `common/contracts.py` gives that list. Replays for training and evaluation must use it, never "the log up to the payment".
- **Bounded (1.13.0).** The bank sends that list bounded: `scorer_input(log, transaction_event_id)` in `common/scoring_input.py` thins mouse samples to 1,000 per visit and keeps a long visit's last 3,000 events plus every event the server wrote. The engine applies the same bounds again, which changes nothing. Replays call `scorer_input` on the finished log, so they read the same events and carry the same input hash. Without the bound, a visit padded with telemetry grew past the service's body limit, and a block fell back to the bank's step-up.

## For the bank team (PLAN 1.5 and 1.6)

1. `telemetry.js` sends the browser events in the table above to `POST /events`, in small batches.
2. The server logs `api_call`, `transaction`, `content_view` and `bill_fetch` itself. **After acting on a decision, it logs `payment_outcome`:**
   - allow → executed, or declined if the payment rails refuse it (too little balance, say);
   - block → declined;
   - step-up → executed if the customer approves, declined if not;
   - hold → pending.
3. **When a session ends, send the finished log to the service's `POST /observe`.** That's how the scorer's memory learns (`STATE_STORE.md`).
   - **A session that made no payment is scored first (1.19.0):** if it tried to bank (a login attempt, a sign-up, or any event naming a customer), the bank sends its bounded log (`common/scoring_input.py` `bounded`) to `POST /score`, decided at its last event, then `/observe`. The bank acts on nothing; the visit is over.
   - **Both endpoints take the body `{"events": [...]}`** (frozen in 1.12.0): `/score` gets `scorer_input(...)` for the payment (above), `/observe` the finished visit, `payment_outcome` included. The answers are listed in `STATE_STORE.md`; any answer but a decision means step-up.
4. Write one `.jsonl` file per session to `data/raw/`.
5. Check every file with `python kya.py validate data/raw/<file>.jsonl`.
