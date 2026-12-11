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

## Issuing a mandate (PLAN 1.7)

The customer's phone issues the mandate: `issue_mandate()` in `simulation/mandates/issue.py`. It rewrites every bound payee in its one spelling (`EVENTS.md`), adds a new `mandate_id`, a nonce and the time, then signs with the customer's device key. Before handing the mandate over, it checks three things: the mandate is well formed, its signature verifies, and it fits in the `KYA-Mandate` header (below). If any check fails, nothing is issued.

- **From the command line:** `python kya.py mandate issue --principal C0101 --agent A0008 … --out m.json` writes a signed mandate and prints it in words. `python kya.py mandate check m.json` shows what the authority lane will find; it finds the signing device from `principal_key_id`, or takes `--device N`. Change one character in the file and the check fails.
- **Repeatable ids:** `--seed N` with `--issued-at` writes the same file every time. The seed is mixed with the customer, device and agent, so customers issued with the same seed still get different mandate ids and nonces.
- **Device keys** (`simulation/principals/device_keys.py`): each of a customer's phones has its own key. Device 1 is `principal C0042` (the key used since 1.1); a new phone is `principal C0042 device 2`. The bank stores only the public half, with the times it was added and revoked (`STATE_STORE.md`, item 1), so a lost phone can be revoked while the new one keeps working.

## How an agent presents its mandate (PLAN 1.7)

The agent sends the mandate in a request header (decided by the lead: [mandate-header.md](../docs/decisions/mandate-header.md)):

```
KYA-Mandate: <base64url, without padding, of the mandate's JSON in UTF-8>
```

- **The agent** sends it with its requests; sending it on every request of the visit is simplest. `encode_mandate_header()` in `common/mandate_header.py` writes the value. base64url is used because a header must be plain ASCII, while `purpose_text` may hold ₹ or Hindi.
- **Only to the bank.** The header shows the customer's payees, limits and purpose, so the agent sends it only on requests to the bank's own host, never to any other site, an attacker's page included. A copied mandate still can't make anyone else's agent look genuine: a request must be signed with the key the mandate names (design p.14; golden G07 is blocked for exactly this). But the details are the customer's own, so they must not leak.
- **The bank**, when it logs a payment, copies the mandate into the `transaction` event's `agent_mandate` exactly as presented (`read_mandate_headers()`). Other events never carry it.
- **No header** means no `agent_mandate`. An agent acting without a mandate gets at least a step-up (`MANDATE_ABSENT`, design p.15).
- **Size:** at most 12,288 characters. A typical mandate is about 1,000. One binding 50 payees as long as real ones get (18-digit accounts, 20-digit consumer numbers) and 50 categories, with a 200-character Hindi purpose, is about 6,800. The format itself allows more: 50 payees of 160 characters, 50 categories of 39 characters and that purpose come to 15,418. So well formed isn't enough; `issue_mandate()` also refuses a mandate that wouldn't fit.
- **A header the bank can't read** is still logged, as `{"unreadable_mandate": "<reason>"}`. The reason is one of:
  - `too_large`;
  - `several` (more than one `KYA-Mandate` header);
  - `not_base64url`;
  - `not_json`, which includes JSON that isn't strict: a name used twice in one object, a number too large for a float such as `1e400`, or half of a UTF-16 surrogate pair. Canonical JSON (RFC 8785) is defined only for strict JSON (I-JSON, RFC 7493), and a log holding such a value couldn't even be sent to the scorer;
  - `not_an_object`;
  - `too_deep` (nested more than 8 levels).

  It isn't a well-formed mandate, so the payment is blocked (`MANDATE_MALFORMED`). Dropping it instead would turn a broken mandate into no mandate, which is only a step-up. An agent could also send `{"unreadable_mandate": …}` as its mandate on purpose; that's harmless, because it's still not a well-formed mandate and still gets a block.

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
