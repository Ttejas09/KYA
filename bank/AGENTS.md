# bank/: the mock bank (the test arena)

**Owner:** TEAM-ready (the lead reviews the gateway, telemetry privacy and probes).
**Design refs:** p.24–25 (bank, rails, telemetry), p.14 (gateway), p.13 (probes), p.17–18 (step-up, challenge), p.7 (added flows).

## Layout

```
bank/
  app/         flows: login, balance view, add payee, fund transfer, merchant payment (the brief's five)
               + bill payment with bill fetch, payment requests with notes, sign-up, support chat (design additions)
  rails/       UPI-style, BBPS-style, generic (no name lookup); every transaction carries rail + payee_type
  gateway/     verifies RFC 9421 request signatures against the agent registry; logs agent_identity
               (PLAN 1.9: gateway.py checks, received.py rebuilds the request as received; run by the
               middleware in app/main.py before each route; registry from data/state/agent_registry.json)
               (verified / failed / absent + thumbprint); calls jobs/name_lookup and jobs/bill_fetch, logs results as events
  telemetry/   telemetry.js: page views, clicks (coords + target box), sampled mouse_move, scroll, keystroke timing
               (dwell, flight, backspace flag — never the key), input_change.source, referrer_origin, prefill, content_view
  probes/      shifting page code, honeypot field, harmless hidden instruction (/agent-notice)
  stepup/      intent-confirming step-up on a device-bound channel the agent cannot read
  challenge/   issues structured agent challenges; logs agent_reply events
  tests/
```

## Rules

- **Before changing how any page looks, read [FRONTEND_UPGRADE.md](FRONTEND_UPGRADE.md).** It lists everything bots, telemetry, the privacy filter, tests and task cards depend on.
- **The design is frozen (2026-12-10).** Templates, CSS, images and `bank.js` change only with the lead's approval and a plan to re-record ([decisions/bank-ui.md](../docs/decisions/bank-ui.md)). Server logic fixes are still fine.
- **Links fill forms** by field `name` (`/transfer?amount_inr=500`), through `_PREFILL_FIELDS` in `app/routes.py`; never a password or hidden field. A test keeps that table equal to the templates' fields. A link fills only what a browser would show (`_shown_value`: an option of the list, a valid number, no empty value), and the page and `page_view.prefill` share that one answer, under element ids. If PLAN 4.2 changes ids, the table follows them; the names never change.
- **Forms sent from other sites are refused** (403, no cookie change): `from_another_site` in `app/main.py`. The attack brief promises this. Outside a live visit (a browser never sends the visit cookie with one) the attempt is logged nowhere, so it can't open a stray visit.
- **Support-chat scripts:** a seed file may give `support_scripts_by_customer`; those replies come first, in order, then the usual ones (`BankStore.next_support_reply`). That is how the orchestrator places a support-chat card or its twin (PLAN 1.10, 2.1).

- **Output contract:** every session log validates against `contracts/` schemas, and the tests check this.
- The server logs page_view, form_submit, api_call and transaction events itself, so plain-HTTP bots that run no JS still produce logs.
- Every piece of third-party text the bank shows is logged as `content_view`, and its write goes to `jobs/injection_scan/`.
- **Tests never write into `data/raw/`** (the real dataset). The log folder comes from `KYA_LOG_DIR` when set, and the root `conftest.py` sets it to a temporary folder for every test run.
- **Payee ids** are built only with `common/identifiers.py` (through `format_payee_id`); input that can't be a payee gets a form error, never a saved payee.
- **Mandates:** an agent presents its mandate in the `KYA-Mandate` request header. Every payment's `transaction` event carries it as `agent_mandate`, exactly as presented and never judged (`read_mandate_headers` in `common/mandate_header.py`, called in `_log_transaction_intent`). Rules: `contracts/MANDATE.md`.
- **Signatures:** every agent request (a signature or a `KYA-Mandate` header) gets one `agent_identity` event, logged before the request's own events. The gateway **never rejects** a request: the scorer decides. Read the path from the raw bytes, never trust the `Host` header for the bank's own name, and keep the policy in `common/web_bot_auth.py` ([decisions/gateway-signatures.md](../docs/decisions/gateway-signatures.md)).
- **Privacy:** never record which key was pressed. All customers, names, merchants and money are synthetic, and typed values are fake.
- **Fairness:** probes change nothing a person can see or hear. Check this with a real screen reader.
- The bank calls the engine only over `POST /score`, never by importing it.
