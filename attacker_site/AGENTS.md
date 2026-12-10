# attacker_site/: outside attacker pages

**Owner:** built 2026-12-10 by the lead's assistant, under the rule that the site is never told which page is an attack ([decisions/attacker-site.md](../docs/decisions/attacker-site.md)). The attack *content* comes only from the blind author (p.25, p.31).
**Design refs:** p.25 ("Attacker pages. Hosted on a separate origin, so outside navigation is real."), p.16 (a payee "prefilled by an outside link or QR code").

## What it does

Serves the attack library's pages on an origin of its own: fake support pages, outside shop pages and documents. Links on them lead into the bank and can fill its forms. Referrers, outside navigation and prefilled values are therefore real, not faked in the log.

```
site.py       create_site(public_url, control_token): the FastAPI app (how it works is in its docstring)
__main__.py   python kya.py attacker-site [--port 8100] [--public-url URL]
tests/        test_site.py: identical serving, the hidden control door, refused orders, every real card
```

**The control door** (only the run orchestrator, PLAN 2.1, uses it; token in `KYA_SITE_CONTROL_TOKEN`):
- `POST /_control/pages` with `{"file_name", "content", "values": {"BANK", "CUSTOMER_NAME", "TODAY"}}` (and optionally `"address"`) → `201 {"address", "page_url"}`;
- `DELETE /_control/pages/<address>` → 204.
- Without the token, both answer exactly like an unknown address.

## Rules

- **Never tell the site which page is an attack.** It takes a file name and text; an attack and its twin must arrive the same way. Don't add a field, header, address pattern or log line that differs between them.
- **Add no header of your own** (a referrer policy, say), and keep pages streamed, so the headers never show a page's length.
- **Placeholders** are filled by `common/placeholders.py`, the same function the orchestrator uses for the customer's instruction. Values are checked, not escaped.
- **Its own host.** Browsers share cookies across ports, so the site refuses a bank on its own host. Default: site `http://localhost:8100`, bank `http://127.0.0.1:8000`.
- **Tests must never print a card's text.** On real cards, compare statuses, headers, hashes and yes/no checks, and give only the card id as the failure message.
- Page content comes from `actors/attacks/`; this folder only serves it. Never read `engine/` or the scoring logic. Test-only cards reach the site only through the orchestrator, which opens `sealed.zip`; never open it yourself.
- **Cards inside the bank** (payment-request notes, support chats, Shop listings) have no page here. The orchestrator puts them in the bank's seed file (`requests_by_customer`, `products`, `support_scripts_by_customer`).
