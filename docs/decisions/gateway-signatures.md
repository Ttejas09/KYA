# The gateway: which requests are checked, the signature policy, and what gets logged

- **Date:** 2026-12-10 (PLAN step 1.9). The lead said "go" on the recommended options; the lead can still change any of them.
- **Design ref:** p.14 (request signatures, Web Bot Auth, the gateway logs `verified`, `failed` or `absent` plus the thumbprint; checks: signature verifies, timestamps fresh and never reused), p.6 (conflicts table: "the mock bank's gateway verifies each request signature and logs the result and key thumbprint as event fields"), p.28 (we build the gateway logging ourselves)
- **Standard read:** `draft-meunier-webbotauth-httpsig-protocol-00` (IETF, 26 June 2026), which replaces `draft-meunier-web-bot-auth-architecture`. Read on 2026-12-10 from [ietf.org](https://www.ietf.org/archive/id/draft-meunier-webbotauth-httpsig-protocol-00.html). Its rules we rely on:
  - Sec 4.2: agents MUST include `created`, `expires`, `keyid` and `tag`; the tag MUST be `web-bot-auth`; `keyid` is a JWK SHA-256 thumbprint. "It is RECOMMENDED the expiry to be no more than 24 hours."
  - Sec 4.2.3: the nonce is a base64url random byte array (64 bytes RECOMMENDED); the client MUST keep it unique within the signature's validity window; origins MAY prevent reuse.
  - Sec 4.4 and 5.11: what an origin does with a failed signature is local policy.
  - Sec 5.1: an origin SHOULD refuse signatures sent over an unsecured channel.

## 1. Which requests get an `agent_identity` event

**Decision:** every **agent request**, meaning one that carries a `Signature` or `Signature-Input` header, or a `KYA-Mandate` header. That is EVENTS.md's own wording ("gateway, on every agent request"). A person's browser or a plain script carries none of these, and gets no event.

**Options considered:** an event on *every* request (`absent` for people). Rejected:
- it adds an `absent` line to every human page view and says nothing more. To the scorer, no identity event and `absent` both mean "no proof of identity", and missing evidence is never safety (invariant 3);
- it would also make 10 of the 11 goldens unlike real logs. Only G06, an agent in the customer's own browser, has a hand-written `absent`.

An unsigned request that presents a mandate **does** get `absent`: a mandate whose holder can't prove who they are is evidence the authenticity lane needs.

**Once a visit has made an agent request, every later request in it gets an event** (`absent` if unsigned). So the last `agent_identity` before a payment is always that payment's own check. Found by the independent review: an unsigned payment used to sit right after an earlier request's `verified` event and look covered by it. Before the visit's first agent request there are no identity events at all, so a person's part of a mixed session stays as it was.

## 2. The gateway logs; it never rejects

**Decision:** whatever it finds, the request goes on to the route. The scorer reads the event and decides (`AGENT_KEY_UNKNOWN`, `AGENT_REVOKED`, a bad or replayed signature → block, PLAN 2.11).

**Why:** design p.6. It is the same rule as for the mandate (1.7): the bank is a courier, not a judge. A payment sent with a forged signature must reach the log, or the scorer could never block it and the dataset would never contain it.

## 3. The signature policy (stricter than the draft, as Sec 4.4 allows)

| Rule | Ours | The draft |
|---|---|---|
| Parameters | `created`, `expires`, `keyid` (a thumbprint), `nonce`, `tag="web-bot-auth"`; `alg` if present must be `ed25519` | `created`, `expires`, `keyid`, `tag` MUST; nonce SHOULD |
| Nonce | 22–128 base64url characters; our agents send 64 random bytes (86 characters) | 64 bytes RECOMMENDED |
| Validity | `expires − created` from 1 to **300 seconds**; our agents use 60 | expiry RECOMMENDED ≤ 24 hours |
| Clock skew | 5 seconds at each end | not specified |
| Covered | method, host, path always; **the query** when the URL has one; **the body's `Content-Digest` and its `Content-Type`** when there is a body; **`kya-mandate`** when the header is present | `@authority` (or `@target-uri`) MUST |
| Body | the gateway reads it only with a declared `Content-Length` of at most 64 KiB; chunked or larger is `malformed`, never read | not specified |

**Why stricter:**
- **The nonce is required** because design p.14 blocks any reused signature, and reuse can only be told apart with a nonce.
- **The window is 5 minutes** so the nonce memory stays small, and a captured signature dies fast. Our agents sign each request as they send it (draft Sec 5.10).
- **The query, body, body type and mandate are covered** because each one changes what the bank does. A signature that left one out would let it be swapped in transit while still saying "verified". The mandate rule is PLAN 1.7's.
  - **`Content-Type` was added after the review.** A multipart note holding `&amount_inr=9000&…` becomes a different payment if the type is switched to a URL-encoded form.
  - **The session cookie is not covered.** Which account pays is bound by the mandate instead, whose principal must be the account's (PLAN 2.9).
- **The digest is checked whenever it is covered, even against an empty body.** A genuine payment resent with its body stripped used to pass and use up the nonce, so the real payment then looked like the replay (review). An empty `Content-Digest` header now vouches for nothing (`common/http_signatures.py`).
- **The body is read only within the cap,** so a `Signature` header can't make the bank hold an endless body (invariant 11, review).

The rules live in one file, `common/web_bot_auth.py`. The agents' signer (2.4) and the gateway read the same constants.

## 4. The order of the checks

`absent` → `malformed` (including our policy) → `unknown_key` (the registry as of now) → `bad_signature` (including another host's signature, or a body that doesn't match its digest) → `revoked_key` → `expired` → `replayed_nonce` → `verified`.

- **The form is judged before the key**, so a malformed signature never reaches the registry lookup.
- **`revoked_key` comes after the signature check**, so it means "genuinely signed by a revoked key".
- **Only a verified request uses up its nonce.** A forger who changes the body can't burn the agent's nonce.
- **Only a verified request names its agent** (`agent_id`). A failed one might be a replay or a forgery by anyone, so it carries only the thumbprint it claimed, and only when that thumbprint is 43 characters of base64url.

## 5. Rebuilding the request as the bank received it

- The path comes from the **raw** bytes (`scope["raw_path"]`); Starlette's `request.url.path` decodes `%2F`. The query comes from the raw query string.
- **The `Host` header must be a plain `host[:port]`, and the raw path must start with `/`.** Otherwise the request has no usable host: `malformed`. The URL is built as scheme://Host + path, so a Host holding `/`, `?` or `#` would move part of it into the path the signature sees, while the bank routes the real one (review).
- **The middleware reads the routed path from `scope["path"]`,** never from `request.url`, which older Starlette builds from the Host header. On Starlette 0.41 a crafted Host made the gateway skip a forged payment entirely (review).
- A header that arrives several times is joined with `", "` (RFC 9421 §2.1). Names are lower-cased first.
- **The bank's own names come from the socket the request arrived on** (`scope["server"]`), never from the `Host` header, which the sender chooses. On a loopback socket, `127.0.0.1`, `localhost` and `[::1]` all count, and an IPv4 client on a dual-stack socket (`::ffff:127.0.0.1`) counts as its IPv4 address. So a genuine signature made for the attacker site (another port, PLAN 1.10) fails here as `bad_signature`.
- **The gateway's clock never runs backwards.** It uses the latest time it has seen, so a time-sync step back can't make an expired signature, whose nonce was already forgotten, fresh again (review).

## 6. The registry file

`data/state/agent_registry.json`, written by `python kya.py registry write` (now the default target) and **committed**, so the bank starts with it. `tests/test_agent_registry_file.py` fails if it drifts from the roster.

The bank **refuses to start** without it. An empty registry would quietly log every agent as `unknown_key`.

## Known limits (simulation, documented)

- **Plain HTTP on localhost.** The draft says an origin SHOULD refuse signatures over an unsecured channel (Sec 5.1). Ours runs on the loopback interface of one laptop, where nothing is in transit. A deployed bank would require TLS.
- **The nonce memory is in memory.** After a restart, a signature captured before it could be replayed within its remaining validity (at most 5 minutes). A deployed gateway would keep it in a shared store.
- **Linking a payment to its signature check:** the identity event is logged before the request's own events, so the scorer takes the last `agent_identity` before a transaction in the same visit (PLAN 2.11). Two requests of one visit racing each other could interleave. Agents send requests one at a time, and a contract field linking events of one request would close the gap if ever needed.

## What the independent review found (all fixed, each with a test; the reviewer's repro scripts were rerun against the fix)

| Finding | Fix |
|---|---|
| On an older Starlette allowed by our pins, a crafted `Host` made the middleware skip a forged payment, which then inherited the previous `verified` | routed path from `scope["path"]`; strict Host |
| An unsigned payment after signed requests looked covered by their `verified` | every request in an agent visit gets an event |
| A signed payment resent with an empty body passed and burned the nonce | digest checked whenever covered; empty digest header matches nothing |
| `Signature: x` made the bank read an endless body | read only a declared length ≤ 64 KiB |
| `Content-Type` wasn't signed, so a multipart note could become a different payment | `content-type` covered with any body |
| A Host with `/` or `?` moved path text into what was checked | strict Host, path must start with `/` |
| Clock stepped back → an old signature verified again | the gateway's clock never runs backwards |
| A dual-stack socket failed every genuine agent | IPv4-mapped address unwrapped |

## How to say it to judges

> "Every request an agent sends is signed with its registered key, the Web Bot Auth way. Our gateway rebuilds exactly what was signed from the bytes it received, checks it against the registry as it stood at that second, and writes the result into the session log: verified, or failed with the reason. It never decides anything itself. That's the scorer's job, so even a forged payment reaches the log and gets blocked there. Replays die twice: each nonce is single-use, and a signature lives five minutes at most."
