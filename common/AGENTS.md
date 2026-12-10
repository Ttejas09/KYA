# common/: shared helpers

**Owner:** lead. Every area imports this folder; it imports no other area.
**Design refs:** p.11 (canonical form, Ed25519), p.14 (RFC 9421, JWK thumbprint), p.16 (identifier normalisation).

## Contents

- **Contract validator** (`contracts.py`): checks events and whole sessions against `contracts/`, strips logs to the base schema (`to_base`), and runs from the command line as `python kya.py validate`.
- **Decision maths** (`decision_math.py`, built in PLAN 0.6): the brief's cost matrix, the cheapest action, strictest-of and the trust score. The engine, the evaluation and the validator must all use this one copy.
- **Reason codes** (`reason_codes.py`, built in PLAN 0.8): loads and checks `contracts/reason_codes.toml`, fills in templates (`render_code`), formats rupees with Indian grouping (`format_inr`), and checks evidence against its catalogue entry.
- **Canonical JSON** (`canonical.py`): the exact bytes that get signed (RFC 8785, built in PLAN 0.3).
- **Ed25519** (`ed25519.py`, built in PLAN 1.1): keys, signing and verification, signing and checking mandates, and synthetic test keys derived from a public label. Checked against RFC 8037 and RFC 8032 vectors.
- **JWK SHA-256 thumbprint** (`jwk.py`, built in PLAN 0.4): the key id. Checked against the RFC 8037 worked example.
- **RFC 9421 HTTP Message Signatures** (`http_signatures.py`, built in PLAN 1.1; our own code, Ed25519 only): agents use `sign_request` and the bank gateway uses `verify_request`, plus `content_digest` (RFC 9530) for the body. Reproduces RFC 9421 B.2.6 byte for byte. The headers are read and written by `structured_fields.py`, a deliberately small RFC 8941 subset that refuses everything else. Freshness, nonces and the registry are the gateway's checks (PLAN 1.9).
- **Web Bot Auth** (`web_bot_auth.py`, built in PLAN 1.9): `sign_agent_request` signs a request the way our agents must (keyid = thumbprint, tag `web-bot-auth`, created and expires at most 5 minutes apart, a 64-byte nonce), covering the method, host and path plus the query, the body's `Content-Digest` and the `KYA-Mandate` header whenever present (`required_components`). The gateway checks against the same constants. Decision: `docs/decisions/gateway-signatures.md`.
- **The mandate header** (`mandate_header.py`, built in PLAN 1.7): agents write their mandate into the `KYA-Mandate` request header with `encode_mandate_header`; the bank reads it with `read_mandate_headers` and attaches it to the payment exactly as sent. A header it can't read becomes `{"unreadable_mandate": "<reason>"}`, never an error. Rules in `contracts/MANDATE.md`.
- **The agent registry** (`agent_registry.py`, built in PLAN 1.8): `AgentRegistry` indexes agent cards by agent id and by key thumbprint. Every read names a moment and gets the card as the bank knew it just before then (the state store's rule), so a future revocation never shows. It refuses broken cards, weak keys, two cards for one agent and one key on two agents. `read_registry` loads the seed file written by `python kya.py registry write`. Decision: `docs/decisions/agent-registry.md`.
- **Identifier normalisation** (`identifiers.py`, built in PLAN 1.1): `upi_payee`, `account_payee`, `biller_payee`, `merchant_payee` and `normalise_payee_id`. UPI IDs lower-cased; account digits joined to an upper-case IFSC; biller (lower) plus consumer number (upper). Payee origin depends on this matching exactly; the rules are in `contracts/EVENTS.md`.
- **Time helpers:** used for point-in-time reads.

## Rules

- Pure functions only: no network and no changing global state. The only file reads allowed are the schema files in `contracts/` and key files. (Caching a schema after the first read is fine.)
- Crypto and normalisation need tests for round trips, tampering, wrong keys and edge cases (empty values, odd casing, spaces).
- Signing and verifying must use the same canonical form, and a test must prove it.
