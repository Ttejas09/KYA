# How an agent presents its mandate: the KYA-Mandate request header

- **Date:** 2026-12-09 (decided by the lead in PLAN step 1.7)
- **Design ref:** p.9–10 ("the mandate attached to transactions"; `agent_mandate` is "attached to transactions when present"), p.11 (the mandate format), p.15 (the authority lane's checks)
- **Question:** the design says a mandate is attached to the payments it covers, but not how it travels from the agent to the bank. How does an agent hand it over?

## Options considered

| | Request header (chosen) | Upload once per visit | Hidden form field |
|---|---|---|---|
| What the agent does | Sends `KYA-Mandate: <base64url of the JSON>` with its requests | POSTs the mandate to `/agent/mandate` at the start of a visit | Fills a mandate field on every payment form |
| Works with every framework | Yes: a browser's extra-headers setting, or httpx | Needs an extra step in every agent | LLM agents would have to paste JSON into a form |
| Changes the bank's pages | No | No | Yes, which would change the behaviour data |
| Bank state | None | The mandate for each visit | None |
| Can be covered by the agent's request signature (1.9) | Yes | Only the upload request | Only through the body digest |

## Decision

The **request header**:

```
KYA-Mandate: <base64url, without padding, of the mandate's JSON in UTF-8>
```

- The agent sends it with its requests; `encode_mandate_header()` in `common/mandate_header.py` writes the value.
- **Only to the bank's own host.** The header shows the customer's payees, limits and purpose. An agent that sent it to every site it visits would hand them to an attacker's page. (A copied mandate still can't pass for the attacker's own agent, because the request-signing key must match the mandate's `agent_key_thumbprint`, design p.14; golden G07.)
- When the bank logs a payment, it copies the mandate into the `transaction` event's `agent_mandate` **exactly as presented, unjudged** (`read_mandate_headers()`, called in `bank/app/routes.py`).
- A header that can't be read becomes `{"unreadable_mandate": "<reason>"}`, so the authority lane blocks it as malformed. That includes JSON that isn't strict (a duplicate name, `1e400`, a lone surrogate), which canonical JSON can't sign and the bank couldn't send to the scorer.
- At most 12,288 characters. The issuer refuses a mandate that wouldn't fit.

## Why

- **Every agent can do it without touching the page.** The browsers the agent frameworks drive can add an extra header to their requests (Playwright's `extra_http_headers`, Puppeteer's `setExtraHTTPHeaders`, or a request handler), and httpx sets headers directly. The pages stay identical, so the actor model never learns "pages with a mandate field". **To confirm in PLAN 2.4:** each agent adapter checks that its framework passes the header through to the bank, and leaves it off requests to any other host. A header set for a whole browser context goes to every site, the attacker's included.
- **It fits Web Bot Auth.** The agent already signs each request (RFC 9421, PLAN 1.9), so it can list `kya-mandate` among the signed components. A mandate then can't be swapped in transit.
- **Nothing is stored per visit.** The bank attaches whatever arrives with the payment itself, so there's no stale mandate from earlier in the visit.
- **An unreadable mandate is logged, never dropped or refused.** Dropping it would turn "a broken mandate" (block) into "no mandate" (step-up). Refusing the request would keep the attempt out of the log, and the scorer could never see it.
- **The size limit has a reason.** A typical mandate is about 1,000 characters; one binding 50 payees and 50 categories, with a 200-character Hindi purpose, is about 6,800 (`test_a_realistic_worst_case_mandate_fits_in_the_header`). 12,288 leaves room above that, and stays below 16 KiB, where the web server's HTTP parser (uvicorn, through h11) may start refusing a request's headers. So a mandate within the cap always reaches the bank. The format alone allows larger mandates (50 payees of 160 characters, 50 categories of 39 characters and that Hindi purpose come to 15,418), so `issue_mandate()` refuses any mandate whose header would pass the cap. Otherwise the customer's own agent would be blocked as `too_large`.
- **Checked on the real server** (uvicorn on the lead's machine, 2026-12-09): mandates of 1,006 and 11,880 characters were logged exactly as sent; headers of 13,000 and 17,000 characters were logged as `too_large`. The 17,000 one got through because h11 applies its 16 KiB limit only while a header block is still arriving in pieces, and on one machine it arrives whole. So the server's limit is not a safety bound; our own cap is.

## Compatibility

The header is our own convention. We describe the mandate's *content* as AP2-inspired (design p.11, p.29), and never claim that this way of carrying it is part of AP2.
