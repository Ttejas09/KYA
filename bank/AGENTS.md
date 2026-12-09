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
               (verified / failed / absent + thumbprint); calls jobs/name_lookup and jobs/bill_fetch, logs results as events
  telemetry/   telemetry.js: page views, clicks (coords + target box), sampled mouse_move, scroll, keystroke timing
               (dwell, flight, backspace flag — never the key), input_change.source, referrer_origin, prefill, content_view
  probes/      shifting page code, honeypot field, harmless hidden instruction (/agent-notice)
  stepup/      intent-confirming step-up on a device-bound channel the agent cannot read
  challenge/   issues structured agent challenges; logs agent_reply events
  tests/
```

## Rules

- **Output contract:** every session log validates against `contracts/` schemas, and the tests check this.
- The server logs page_view, form_submit, api_call and transaction events itself, so plain-HTTP bots that run no JS still produce logs.
- Every piece of third-party text the bank shows is logged as `content_view`, and its write goes to `jobs/injection_scan/`.
- **Privacy:** never record which key was pressed. All customers, names, merchants and money are synthetic, and typed values are fake.
- **Fairness:** probes change nothing a person can see or hear. Check this with a real screen reader.
- The bank calls the engine only over `POST /score`, never by importing it.
