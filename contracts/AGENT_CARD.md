# The agent card: a guide for people

An **agent card** is one entry in our local agent registry (design p.14), in the style of a Web Bot Auth signature-agent card. When a request comes in signed, the bank's gateway looks the key up here.

- **Machine-checkable version:** [agent_card.schema.json](agent_card.schema.json)
- **Example:** [examples/agent_card.example.json](examples/agent_card.example.json)
- **Check a file:** `python kya.py validate --card <file>` (one card, or a list of cards)

| Field | Meaning |
|---|---|
| `agent_id` | The agent's id; mandates name it |
| `operator_id`, `operator_name` | Who runs the agent. Reputation is kept per agent and per operator (design p.15). |
| `declared_framework` | What the operator **says** the agent runs on. It's a claim, never ground truth; the true framework is only in the label. |
| `keys` | Public Ed25519 keys as JWKs. More than one allows key rotation. **Private keys are never stored here**, and the schema rejects them. |
| `status`, `registered_at`, `revoked_at` | `active` or `revoked`. The revocation time is kept, so a replay can tell whether the agent was still valid during a past session. |

**Key ids are fingerprints.** Each key's `kid` must equal its RFC 7638 thumbprint: SHA-256 of `{"crv","kty","x"}` in canonical form, base64url-encoded (`common/jwk.py`). Anyone can recompute it, so a key can't claim another agent's name.

Our code is checked against the worked example in RFC 8037: public key `11qYAYKx…URo` gives `kPrK_qmx…rS4k`. The example agent A0007 uses that published test key, so its card, the mandate's `agent_key_thumbprint` and the session's `agent_identity` event all show the same fingerprint (`common/tests/test_examples_agree.py`).

*This key is a public test key from an RFC. It's fine for examples and must never be used for anything real.*
