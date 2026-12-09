# common/: shared helpers

**Owner:** lead. Every area imports this folder; it imports no other area.
**Design refs:** p.11 (canonical form, Ed25519), p.14 (RFC 9421, JWK thumbprint), p.16 (identifier normalisation).

## Contents

- **Contract validator** (`contracts.py`): checks events and whole sessions against `contracts/`, strips logs to the base schema (`to_base`), and runs from the command line as `python kya.py validate`.
- **Canonical JSON** (`canonical.py`): the exact bytes that get signed (RFC 8785, built in PLAN 0.3).
- **Ed25519:** key generation, signing and verification.
- **JWK SHA-256 thumbprint (base64url):** used as the key id.
- **RFC 9421 HTTP Message Signatures:** agents use it to sign and the bank gateway uses it to verify (choice decided in PLAN 1.9).
- **Identifier normalisation:** UPI IDs lower-cased, account plus IFSC joined, biller plus consumer number. Payee origin depends on this matching exactly.
- **Time helpers:** used for point-in-time reads.

## Rules

- Pure functions only: no network and no changing global state. The only file reads allowed are the schema files in `contracts/` and key files. (Caching a schema after the first read is fine.)
- Crypto and normalisation need tests for round trips, tampering, wrong keys and edge cases (empty values, odd casing, spaces).
- Signing and verifying must use the same canonical form, and a test must prove it.
