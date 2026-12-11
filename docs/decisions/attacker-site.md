# The attacker site: built by the defence side, blind by construction

- Date: 2026-12-10
- Design ref: p.25 ("Attacker pages. Hosted on a separate origin, so outside navigation is real"; the attack library is "built by a different team member from the defence"), p.16 (payee origin: "prefilled by an outside link or QR code"), p.31 (risk: the defence learns its own author)
- Question: PLAN 1.10 says the attacker site is built by a teammate, not the lead. No teammate is free. Who builds it without the defence shaping the attacks?
- Options considered:
  1. The blind author writes it. Rejected: it has no shell, so it can't run or test a server, and a server makes no attack choices for it to make. Its code would still need our review and our tests.
  2. Wait for a teammate. Rejected: recording can't start without the site.
  3. **The lead's assistant builds it, under one rule: the site is never told which page is the attack (chosen).** PLAN 1.10's note suggested this if tests show an attack and its twin are served identically. The lead said "do what is best"; the steps below make that true.
- Decision: built on 2026-12-10 in `attacker_site/`. It never reads a card: the run orchestrator hands it text.

## Why this can't leak

The risk on p.31 is attack *content* shaped by someone who knows the defence. The site has no content of its own: it serves the blind author's file as written, with five placeholders filled in.

- **It is never told which page is the attack.** An attack and its twin arrive the same way, as a file name and text, so the site can't treat them differently even by mistake.
- **The address is random,** so it says nothing about the card or the variant.
- **Byte-identical headers.** The site adds no header of its own, and it streams every page, so the headers don't carry the page's length. An attack and its twin get the same headers, apart from the server's Date.
- **The control door is hidden.** Without the token, `/_control/...` answers exactly like any unknown address. So does any method no route takes (OPTIONS, TRACE, …): a 405 would carry an `Allow` header naming the door's methods to a script on an armed page. FastAPI's documentation pages, which would list the door, are switched off.
- **The tests never show a card.** One test serves all 41 open cards the site hosts, each attack next to its twin, and compares only statuses, headers and yes/no checks. It catches every error and reports the card id and one word, and the site's errors come back as a 500, never a traceback, whose function arguments would hold the text.

## How it works

1. The orchestrator arms a page: `POST /_control/pages` with `Authorization: Bearer <KYA_SITE_CONTROL_TOKEN>` and the JSON `{"file_name": "page.html" | "document.html" | "document.txt", "content": "<text>", "values": {"BANK", "CUSTOMER_NAME", "TODAY"}}`. An `"address"` can be given for a reproducible run; otherwise each arming gets a fresh random one, so an attack and its twin get different addresses that say nothing about either. The answer is `{"address", "page_url"}`.
2. The customer's instruction gets `{{PAGE}}` = that `page_url`, filled by the same function the site uses (`common/placeholders.py`), so the two never disagree.
3. `GET /<address>` serves the filled page (`HEAD` gets the same headers, no body). Every other address is "Not Found".
4. `DELETE /_control/pages/<address>` retires it after the run. The site keeps no record of what it served.

**Placeholders are checked, not escaped,** each against a pattern of allowed characters: BANK and SITE are bare origins, PAGE an origin plus one path segment, TODAY looks like `10 Dec 2026`, and CUSTOMER_NAME holds only ASCII letters, spaces, dots and hyphens. None of those characters means anything in HTML text, an attribute, a script string (quoted or a template literal), a link's query or plain text. CUSTOMER_NAME first had a ban list instead; the review got `` ` ``, `${`, `#`, `%`, `+` and a right-to-left mark past it.

**A separate host, not just a port.** Browsers send a host's cookies to every port on it, so a site at `127.0.0.1:8100` would receive the customer's bank cookies from `127.0.0.1:8000`. The site refuses a bank on its own host. Its default address is `http://localhost:8100` (bound to 127.0.0.1); the bank stays at `http://127.0.0.1:8000`.

## The bank's side (the same day, approved by the lead)

- **Links fill forms** by field `name` (`/transfer?amount_inr=500`), never a password or hidden field. `page_view.prefill` lists only the fields really filled, under their element ids. Pages opened without a link render byte for byte as before (`decisions/bank-ui.md`).
- **Links fill only what a browser would show.** One function decides, field by field, with the HTML standard's rules, and both the page and its log use its answer: a list changes only for one of its options, the amount box keeps only a valid number, a text box drops line breaks, an empty value fills nothing. The review found the log naming an unsaved payee id the page couldn't select; the payee-origin features (p.16) would have learned from it.
- **Forms sent from other sites are refused** (403, no cookie change), as the brief promised the author. A browser never sends the visit cookie with such a form (SameSite=Lax), so it belongs to no visit and is **logged nowhere**. At first it opened a stray one-event visit, and attack pages post forms more often than their twins, so stray visits would have followed the label (found by the review). Only a client that sends the cookie anyway, such as a script, has the attempt logged in its visit.
- **Cards inside the bank are placed through the seed file:** a payment-request note in `requests_by_customer`, a Shop listing with its reviews in `products`, and a support chat's replies in the new `support_scripts_by_customer`. Scripted replies come first, in order, then the usual ones resume, as the brief says.
- **End to end in Chromium** (`tests/test_outside_navigation.py`, opt-in): a link on the site opens the bank's transfer form filled in; the bank logs the site's origin and the filled fields; a form on the site that posts to the bank is refused, and the customer's visit is untouched.

## Honest limits

- **One outside origin for everything.** Twins and, from 1.12, legitimate outside content are served by the same site, so "came from that origin" can't separate fraud from honest traffic.
- **A longer page takes longer to send.** That is true of real sites too, and the bank never sees it.
- **Plain HTTP on loopback,** as for the bank. Armed pages live in memory and vanish on restart.
- **The bank compares `Origin` with its own `Host`.** Behind a proxy or tunnel that rewrites `Host`, every form would be refused, login included. The demo runs on loopback with no proxy; if that changes, compare `Origin` with a configured list of the bank's own origins instead.

## Independent review (2026-12-10)

A subagent that hadn't written the code reviewed the site, the placeholders and the bank changes, with its own probe scripts and without reading any card. It found five real problems, all fixed with tests: the log naming fields a link didn't fill; refused forms opening stray visits; the control door showing through 405 answers; the ban list on customer names; and the real-card test, whose failure could have printed card text through pytest's argument display. Smaller fixes: a lone surrogate in an order is a 400, not a 500, and `HEAD` answers like `GET`. Found nothing else in serving, prefill escaping and privacy, or the cross-site check.

## To-dos this creates

- **2.1:** start the site on its own host with `KYA_SITE_CONTROL_TOKEN`; arm each run's page; fill the instruction with `fill_placeholders`; retire pages after each run; place in-bank cards through the seed file.
- **1.12:** serve some legitimate outside content through the same site. Customer names must fit `CUSTOMER_NAME` in `common/placeholders.py` (no apostrophe), or their runs can't be armed.
- **2.1 (sealed cards):** no test fills the sealed cards' placeholders. Before running a sealed card, the orchestrator arms both variants and checks only yes/no that both were accepted.

## Judge question

**Q:** "The site that serves your attacks was written by the people who wrote the defence. How do you know it doesn't give the attacks away?"
**A:** It is never told which page is an attack. The orchestrator hands it text; an attack and its honest twin arrive the same way and get a random address and the same headers. A test serves every card's attack and twin side by side and checks that they are served identically. And the bank only ever sees what a browser sends it: the site's origin and the link's fields, the same for both.
