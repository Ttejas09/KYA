# The mandate: a guide for people

A **mandate** is the customer's signed permission slip for one AI agent (design p.11). It's inspired by AP2's intent mandate: the customer states, in advance, what the agent may do without them.

- **Machine-checkable version:** [mandate.schema.json](mandate.schema.json)
- **Example:** [examples/mandate.example.json](examples/mandate.example.json)
- **Check a file:** `python kya.py validate --mandate <file>`

## Fields (design p.11)

| Group | Field | Meaning |
|---|---|---|
| Identity | `mandate_id`, `version` | The mandate's id; `version` is the format version (1) |
| | `principal_id`, `principal_key_id` | The customer, and which of their device keys signed it |
| | `agent_id`, `agent_key_thumbprint` | The one agent allowed to use it, and its request-signing key |
| Purpose | `purpose_code`, `purpose_text` | `utility_bill`, `merchant_purchase`, `transfer` or `payment_request`, plus a short note |
| Scope | `permitted_actions` | Which kinds of payment: `transfer`, `merchant_payment`, `bill_payment`, `request_payment` |
| | `currency` | Normally `INR` |
| | `max_amount_per_txn` | Largest single payment, in whole rupees |
| | `max_total_per_period`, `period` | Most it may spend per `day`, `week` or `month`, in whole rupees |
| | `max_txn_per_day` | Most payments per day |
| | `allowed_merchant_categories` | Categories a merchant payment may be in |
| Payee binding | `allowed_payees` | Exact payee identifiers, e.g. `bbps:citypower/123456789` |
| Validity | `issued_at`, `valid_from`, `expires_at` | Times in milliseconds, like event timestamps |
| | `nonce` | A random value, so no two mandates are ever identical |
| | `step_up_above` (optional) | Above this amount, the customer must approve each payment |
| Proof | `signature` | Ed25519 signature by the customer's device key |

## What the rules mean

- **Limits are whole rupees.** Signed data never contains decimal numbers, because different programs can write the same decimal differently, and then the signature wouldn't match.
- **Periods are calendar periods in India time** (Asia/Kolkata): a calendar day, a Monday-to-Sunday week, a calendar month.
- **An empty `allowed_payees` list** means any payee in the allowed categories (design p.11). That makes the mandate *broad*, which raises its blast radius (design p.16).
- **`allowed_merchant_categories`** only applies to payments that have a merchant category. An empty list means no merchant payments are allowed.
- **A well-formed mandate** also passes three common-sense checks:
  - `issued_at ≤ valid_from < expires_at`;
  - the per-payment limit is no larger than the period limit;
  - `step_up_above`, if set, is below the per-payment limit.

## A bad mandate still gets logged

The event log records the mandate **exactly as the agent presented it**, without checking it, so a forged or broken mandate still produces a valid log. That's deliberate. If the log were rejected, the scorer would never see the attack, so it couldn't block it. Checking the mandate is the authority lane's job (PLAN 2.9): a malformed or badly signed mandate gets **block**.

## Exactly what gets signed

A signature covers bytes, not meaning, so the signer and the verifier must turn the mandate into **identical bytes**. The signed bytes are:

```
KYA-MANDATE-v1\n  +  canonical JSON of the mandate, without its "signature" field
```

1. **The label** `KYA-MANDATE-v1` and a newline go first. A mandate signature can then never be passed off as a signature for something else, such as a signed web request.
2. **Canonical JSON** follows RFC 8785: keys sorted, no spaces, UTF-8 (`common/canonical.py`). Hand-written test vectors are in [examples/canonical_vectors.json](examples/canonical_vectors.json).
3. **The signature** is Ed25519 over those bytes, written as base64url with no padding (86 characters).

**What this buys us:** if an agent changes even one character (₹5,000 to ₹50,000, a different payee, an expiry 1 ms later), the bytes change, the signature check fails, and the payment is blocked. `common/tests/test_canonical.py` proves the bytes change in each of those cases.

**Signing and checking** are `sign_mandate` and `mandate_signature_valid` in `common/ed25519.py`. The device writes its own key id into `principal_key_id` before signing, so the key id is covered by the signature too. A check fails if the key it's given isn't the one `principal_key_id` names, and malformed input counts as a failed check, never as an error.

**Synthetic keys.** Synthetic customers and agents have fixed keys, so every laptop builds the same signed mandates. A key's 32-byte seed is the SHA-256 of a public label, e.g. `KYA test key: principal C0042`. These are test fixtures, never secrets; a real customer's key would be made at random on their own device. The example mandate is genuinely signed by C0042's synthetic key, and `common/tests/test_examples_agree.py` verifies it.
