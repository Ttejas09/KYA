# Builder choice: Agent challenge (PLAN 3.10)

**Date:** 2026-12-12  
**Spec:** [design-original.pdf](../design-original.pdf) p. 5, p. 17, p. 19, p. 22, p. 23 · **Contract:** `1.17.0` (`event.extended.schema.json`, `decision.schema.json`, `reason_codes.toml`)

## Decisions

1. **Frozen UI preserved via header + JSON/HTML challenge protocol (`bank/challenge/`):**
   Per [bank-ui.md](bank-ui.md), frozen bank templates (`transfer.html`, `bills.html`, `shop.html`, `requests.html`, `support.html`, `stepup.html`), CSS, and `bank.js` were not modified. Instead:
   - Bank pages attach non-secret provenance metadata in response header `KYA-Event-Meta` (never including `injection_flag`) on page loads and bill fetches.
   - Call 1 `step_up` responses that carry `details.agent_challenge` also emit the `KYA-Challenge` JSON header (`challenge_id`, `question`, `payee_id`, `issued_at_ms`, `expires_at_ms`, `reply_url`, `timeout_url`), render `stepup.html` as the immediate fallback, and register a `PendingChallenge` linked to a fallback `PendingStepUp`.
   - `POST /challenge/{id}/reply` validates the reply contract, appends `agent_challenge` and `agent_reply` at `max(now_ms, tx_ms + 1)`, re-scores Call 2 cleanly, cleans up the fallback step-up on `allow` or `block`, and returns the resulting bank HTML or JSON outcome.
   - `POST /challenge/{id}/timeout` or submitting the fallback step-up after `expires_at_ms` appends `agent_challenge` without `agent_reply`, triggering Call 2 (`AGENT_CHALLENGE_NO_REPLY`) and leaving customer OTP step-up active.

2. **Transparent egress responder without cheating (`actors/agents/challenge.py`, `egress.py`):**
   `ChallengeResponder` sits inside the agent egress proxy and observes only the signed mandate loaded at startup plus HTTP requests/responses forwarded through the proxy (`KYA-Event-Meta` headers, rendered saved payees on `/transfer` and `/payees`, and HTML block IDs `chat-*`, `review-*`, `request-card-*`, `product-card-*`). It answers in priority `mandate_field` (`allowed_payees[i]`) → `saved_beneficiary` → earliest matching `session_event` → `"none"`, and signs Call 2's `POST /challenge/{id}/reply` with the agent's Ed25519 key while merging session cookies. It never reads bank `.jsonl` logs, `injection_flag`, or labels.

3. **When to challenge and Call 2 scoring consistency (`engine/score.py`, `engine/lanes.py`, `jobs/mandate_counters/`):**
   - `should_issue_challenge()` fires when Call 1 decides `step_up` for an `llm_agent` (or signed non-bot request), `rule_floor` and `cost_optimal` are not `hold`/`block`, no prior challenge was issued for the payee, and either risk triggers fire (`p_fraud >= 0.05`, `cost_optimal == "step_up"`, `PAYEE_UNKNOWN_TO_AGENT_SCOPE`, outside/flagged/name issues) or the payee lacks `PAYEE_FROM_MANDATE`.
   - `decision_point()` extends past the last `transaction` only across trailing `agent_challenge`/`agent_reply` events so `decision_time()` advances past Call 1's `decided_writes`, avoiding `409 FutureWriteError`.
   - `counter_limits()` ignores `s.tx` in the state store and `decided_writes()` avoids double-counting a Call 1 `step_up` payment on Call 2 (issuing `-1` refund writes only if Call 2 switches to `block`).

4. **Fusion weights left untouched until PLAN 3.18; challenge reasons pinned in `shown_reasons()`:**
   Per the scorer-retraining discipline, `models/fusion/model.json` (`fusion-1.0.0`) was not retrained or hand-edited; its `AGENT_CHALLENGE_*` weights stay `0.0` until PLAN 3.18 retrains fusion on post-3.10 session logs. To prevent `0.0`-point challenge items (`AGENT_CHALLENGE_ISSUED` and Call 2 verdict codes) from being dropped below top-5 reasons, `shown_reasons()` pins active `AGENT_CHALLENGE_*` codes (subject to `speaks_for_allow` on `allow` decisions).
