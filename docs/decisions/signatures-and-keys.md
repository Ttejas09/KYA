# Signatures: the Ed25519 library, RFC 9421 code, and synthetic test keys

- **Date:** 2026-12-09 (decided by the lead in PLAN step 1.1)
- **Design ref:** p.11 (mandates signed with Ed25519), p.14 (RFC 9421 request signatures, key id = JWK thumbprint), p.32 (builder choice: "an RFC 9421 library, or our own implementation")
- **Questions:**
  1. Which library signs and verifies Ed25519?
  2. Do we write our own RFC 9421 code, or use a library?
  3. How do synthetic customers and agents get fixed keys?

## 1. Ed25519 library: `cryptography`

| | `cryptography` (PyCA) | PyNaCl (libsodium) |
|---|---|---|
| Licence | Apache-2.0 OR BSD-3-Clause (`licences.md`) | Apache-2.0 (`licences.md`) |
| Windows wheels for Python 3.13 | Yes | Yes |
| Reads PEM / PKCS #8 keys (RFC 9421's test key is given that way) | Yes | No; we'd use the JWK form |
| How widely used | The standard Python crypto library | Smaller, Ed25519-focused |

**Decision:** `cryptography`. Both work; `cryptography` is the more common choice and reads every key format the RFC examples use. It's used only in `common/ed25519.py`, so swapping it would touch one file.

## 2. RFC 9421: our own code

**Decision:** our own code in `common/http_signatures.py`, covering only what Web Bot Auth needs: Ed25519, the signature base, and the `Signature-Input` and `Signature` headers with `created`, `expires`, `nonce`, `keyid`, `alg` and `tag`.

**Why:**
- It's about 200–250 lines, and the lead can explain every line to the judges.
- It adds no new dependency and needs no new licence check.
- It's checked against RFC 9421 B.2.6, whose Ed25519 signature is deterministic, so our code must reproduce it byte for byte.

The policy checks (is the key registered, is the signature fresh, has the nonce been seen) belong to the gateway, PLAN 1.9.

## 3. Synthetic keys: derived from a public label

**Decision:** a synthetic key's 32-byte Ed25519 seed is `SHA-256("KYA test key: " + label)`, where the label is, e.g., `principal C0042` or `agent A0008` (`synthetic_key()` in `common/ed25519.py`). Agent A0007 keeps the RFC 8037 published test key.

**Options considered:** random keys committed as files, private parts included; random keys made fresh on every run.

**Why:**
- **Reproducible** (AGENTS.md invariant 9): every laptop builds byte-identical signed mandates and goldens, because Ed25519 signatures are deterministic.
- **No private keys stored in git.** Anyone can rebuild them, which is fine: they are test fixtures for synthetic people, never secrets.
- A real customer's key would be made at random on their own device, and its private half would never leave it. A judge asking "anyone can derive your keys?" gets exactly that answer.
- Random keys per run would change every golden file on every build.

## 4. Several device keys per customer (added in PLAN 1.7)

**Decision:** each of a customer's phones has its own key (`simulation/principals/device_keys.py`). Device 1 keeps the 1.1 label, `principal C0042`; a later phone is `principal C0042 device 2`, and so on. The bank stores only the public half, with the times it was added and revoked (state store item 1).

**Why:**
- The contract already allows it: `principal_key_id` says *which* of the customer's device keys signed (`MANDATE.md`), and the store keeps keys "with added and revoked times" (`STATE_STORE.md`). One key per customer would have no answer to "what if the phone is lost?".
- Keeping device 1's label means every mandate signed since 1.1 (the example, the goldens) still verifies. The goldens were rebuilt through the new issuer and came out byte-identical.
- A customer id may not contain spaces (the contract's `id` rule, checked in `device_key`). Otherwise customer `C0042 device 2` would get exactly the label of C0042's second phone.
