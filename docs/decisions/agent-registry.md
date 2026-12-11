# The agent registry: where it lives, how it is read, and who may get a mandate

- **Date:** 2026-12-10 (PLAN step 1.8). The lead asked the agent to choose the recommended option for each question below; the lead can still change any of them.
- **Design ref:** p.14 (local agent registry: "one card per agent… agent ID, operator, declared framework, public keys, status (active or revoked), registration date"; the gateway verifies signatures against it), p.15 (reputation per agent and operator), p.25 ("a registry of agents across frameworks and models, several per customer"), p.28 (we build the local registry ourselves)
- **Questions:**
  1. Where does the registry live, given that the bank's gateway (1.9), the scorer (2.8) and the simulation all need it?
  2. How is it read without leaking the future?
  3. Who checks that a mandate goes only to a registered, active agent?
  4. How are agents' keys made, rotated and handed over?
  5. Which agents are in it now?

## 1. Where it lives

| Part | File | Why there |
|---|---|---|
| The index and its rules | `common/agent_registry.py` (`AgentRegistry`, `card_as_of`, `read_registry`) | The bank may import only `common/` (AGENTS.md §5), and the gateway needs it in 1.9. |
| Who is in it | `simulation/registry/roster.py` (`ROSTER`, `agent_card`, `seed_registry`) | The roster is synthetic data, like the customers. |
| Agents' keys | `simulation/registry/agent_keys.py` (`agent_key`, `agent_key_id`) | Only the simulated operator derives private keys (§4). |
| The seed file | `python kya.py registry write --out <file>`; `registry check <file>` loads it exactly as the bank will | The bank's gateway and the state store (2.6, item 5) load the cards from a file, not from simulation code. The file is read as strict JSON: no name used twice, no NaN, no lone surrogates. |

The registry indexes cards **by agent id** (the mandate tool and the authenticity lane) and **by key thumbprint** (the gateway: a request names its key by thumbprint).

**It refuses:**
- a card that breaks the contract (`card_problems`);
- a weak (small-order) public key. Under such a key any signature verifies, and the schema can't tell;
- two cards for one agent;
- **one key on two agents' cards.** A key must name exactly one agent. Otherwise a signed request couldn't say who signed it.

## 2. Reads are always "as of" a moment

Every read names a time: `card(agent_id, at_ms)` and `card_for_key(kid, at_ms)`. It returns the card as the bank knew it **just before** that time, which is the state store's own rule (`contracts/STATE_STORE.md`: a write at T is invisible to a decision at T). So:
- until `registered_at` has passed, the agent is unknown (`None`);
- after `revoked_at`, the card reads revoked;
- before that, the card reads **active, with `revoked_at` null**, so a replay of an older session can't see a revocation that hadn't happened yet (invariant 8).

There is no "give me every card" read on the registry. Listing and writing the seed file work from the roster, so no code path can hand a scorer the future.

**Options considered:** returning the stored card with its future `revoked_at` and letting each caller compare times. Rejected: every caller would have to remember, and one that forgot would leak.

## 3. The check at issuance lives inside `issue_mandate()`

`issue_mandate(..., registry=...)` takes the registry it asked, **with no default**, and refuses:
- an agent not registered by the issue time;
- an agent revoked by then;
- a key that isn't on the agent's card. Binding it would make every payment fail the key check (`AGENT_KEY_MISMATCH`, block).

**Options considered:** checking only in the command line (the literal wording of PLAN 1.8). Rejected: the goldens and the 2.1 orchestrator call `issue_mandate()` directly, and they would have bypassed it.

This is what the customer's phone does. The real protection is still at payment time: the authenticity lane blocks an unknown or revoked key (`AGENT_KEY_UNKNOWN`, `AGENT_REVOKED`), whatever the mandate says.

## 4. Agents' keys

- **Key 1** keeps the 1.1 label, `agent A0008`, so every golden kept its thumbprints. A0007's key 1 is still the RFC 8037 published key.
- **Key n ≥ 2** (after a rotation) is `agent A0008 key n`. Agent ids can't contain spaces (checked against the contract's `id` rule), so labels never collide.
- **Several keys on one card** (the contract allows up to 5) all count for the card's **whole life**: an operator with two signing servers, or the overlap while it moves to a new key. `kya.py mandate issue` then refuses to guess and asks for `--agent-key`. A mandate binds one key, so a guess could bind the key the agent is retiring.
- **A key added or retired part-way** can't be written on one card: keys carry no times of their own. It becomes a new version of the card, a timed write in the state store (PLAN 2.6), so a replay sees the keys of its own moment. The roster has no such change today. This was raised by the 1.8 review. The alternative, giving each key its own `added_at` and `retired_at`, is a contract change, kept for when a step really needs it.
- **Handing keys over:** only simulation code derives private keys. In 2.4 the orchestrator gives each agent run its private key, as an operator provisions its agent, so `actors/` never derives keys.

## 5. Who is in it now

- **A0007, A0008, A0009, A0010 and A0666:** the agents the contract examples and goldens use. Each is registered before its golden mandate (25 Oct 2026) and session. A test checks every `verified` identity in the golden logs against the registry.
  - A0007's roster card **is** the contract example card (tested).
  - A0666 is registered and active: in G07 the thief's agent signs validly with its own key, and only the mandate's key binding catches it.
- **A0011:** revoked on 1 Nov 2026. No golden uses it; it exists to show revocation (refused mandates now, `revoked_key` / `AGENT_REVOKED` from 1.9 and 2.8 on).
- **The population of several agents per customer** is PLAN 1.12.

`declared_framework` uses the label's framework words (`browser-use`, `playwright-mcp-loop`, `midscene`), so a study can compare the claim with the truth directly. It is still only a claim. Operators are synthetic, and a test checks that each name starts with "Synthetic".

## Not a contract change

The card format (0.4) is unchanged. The weak-key refusal is a registry rule, not a schema rule, so `python kya.py validate --card` behaves exactly as before.

## How to say it to judges

> "The registry is the bank's list of agents it trusts, one card each, with public keys only. Every lookup is as of the session's own time, so replaying last month's session can't see this month's revocation. A key belongs to exactly one agent, and the phone won't grant a mandate to an agent the registry doesn't list as active. But the real guarantee is at payment time: an unknown or revoked key is a block."
