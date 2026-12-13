# bank-ui The bank front end: Teammate 1's upgrade, the lead's redesign, and the freeze (not a PLAN step)

Facts only. Every claim carries its source; "not computed" where none exists.
All `path:line` references are at HEAD `b1a2f6e` (2026-12-12). `git log 881cbea..HEAD -- bank/app/templates bank/app/static` lists one commit (`4358a7b`, the approved link-prefill change, 6 templates, 17 lines changed); `styles.css` and every image, font and icon are unchanged since the redesign (this session).

- **Status:** done and frozen (CONTEXT.md:199, §3 item 11: "The bank front end is frozen as of 2026-12-10, at the lead's redesign"). Not a PLAN step; recorded in `docs/decisions/bank-ui.md` and CONTEXT §1.
- **Built by:** Teammate 1 built the upgrade on branch `step-bank-ui-upgrade` (`4c181c6`, a git user other than the lead's; CONTEXT §2: "Teammate 1 … built the bank, the bots and the bank front end"). The lead wrote the brief and gathered the assets (`b014312`), reviewed and fixed the branch (`82a2591`), merged it (`2c07529`), froze it (`a9bea04`), then had the whole look redesigned the same day (`881cbea`), all under the lead's git user (checked with `git show -s --format=%an`; names not printed).
- **Pulled forward:** no.
- **Design pages:** the design says nothing about the bank's look. Related lines: p.24 "We build our own mock bank and run real actors through it, so labels come from how each session was produced"; p.8 anti-goal "Penalising people who use screen readers, switch access, voice control or password managers"; p.31 risk table "Probes harm accessibility … Invisible and inaudible probes, checked with a screen reader"; p.14 "Probes change nothing a person can see or hear."
- **Brief pages:** p.5 "A mock banking environment (login, balance view, add payee, fund transfer, merchant payment) built as a simple web app and/or API".

## 1. Sources read
- `bank/FRONTEND_UPGRADE.md` — the lead's brief for the upgrade: rules on one screen (§1), ids (§2.2), forms (§2.3), what bots read (§2.4), 8 traceable fields (§2.5), text tests check (§2.6, line 114), task-card words (§2.9, line 137), freeze (§2.11, lines 148–152), design direction (§3, line 156; marked superseded in part at line 158), old palette (§3.2, line 176), type (§3.3, line 223), manual checks (§6, lines 390–395), done-when (§7, line 399), decisions for the lead (§8, line 408).
- `docs/decisions/bank-ui.md` (78 lines) — the lead's five brief decisions, the redesign, what was checked, the freeze, two changes approved after it.
- `docs/decisions/licences.md:84–86` — photos, icons, fonts.
- `docs/LEARNING_LOG.md:315–346` — upgrade review and redesign entries (line 316 names a teammate; not reproduced).
- `docs/CONTEXT.md` lines 199 (§3 item 11), 434 (§6), 493–495 (§7 lessons).
- `bank/AGENTS.md:28` — the freeze rule for the area.
- Code: `bank/app/static/styles.css` (659 lines), `bank/app/display.py` (96 lines), `bank/app/templates/{base,login,dashboard,stepup,requests,macros}.html`, `bank/app/static/bank.js`, `bank/app/static/img/CREDITS.md`, `bank/app/static/fonts/OFL-LICENSE.txt`.
- Tests: `bank/tests/test_ui_contract.py`, `bank/tests/test_display.py`.
- Design text p.8, p.14, p.24, p.31 (page mapping from the `===== PAGE n =====` markers in the scratchpad's `pdftext/design-original.txt`); brief text p.5.

## 2. Commits
| commit | subject | main files |
|---|---|---|
| `b014312` (2026-12-09 21:37) | Bank: front-end upgrade brief and offline design assets | `bank/FRONTEND_UPGRADE.md`, 4 Plex Sans fonts + `OFL-LICENSE.txt`, 56 icons + `LICENSE.txt`, 6 photos, `img/CREDITS.md`; 73 files, 615 insertions |
| `c9cfcdb` | New Frontend Md | adds `docs/handoffs/bank-and-bots-fixes.md` (the 1.2–1.6 fix guide) |
| `4c181c6` (2026-12-09 22:14, branch) | feat(bank): upgrade mock bank UI with IBM Plex Sans, Phosphor icons, and retail-bank layout (no React) | templates, `styles.css`, `bank/tests/test_ui_contract.py` (new, 328 lines); 16 files, 1,317 insertions, 284 deletions |
| `82a2591` (2026-12-10 15:41, branch) | Bank UI review fixes: ids on new links, phone layout, no false step label | 5 files, 36 insertions, 17 deletions |
| `2c07529` (2026-12-10 15:42) | Merge step-bank-ui-upgrade: bank front-end upgrade, after review | merge commit (parents `c9cfcdb`, `82a2591`) |
| `a9bea04` (2026-12-10 15:57) | Bank front end frozen with the lead's brief decisions; CONTEXT after 1.7 | `docs/decisions/bank-ui.md`, CONTEXT; 7 files |
| `881cbea` (2026-12-10 16:37) | Redesign the bank UI | `styles.css`, every template, `macros.html` (new), `display.py` (new, 96 lines), `test_display.py` (new), Plex Serif and Mono fonts, `img/guilloche.svg`; 31 files, 1,498 insertions, 969 deletions |
| `4358a7b` (2026-12-10 22:24) | Bank: links fill forms by field name; forms from other sites are refused | 6 templates gain `value`/`selected` only when a link fills a field (approved after the freeze, bank-ui.md:63–66) |

## 3. Files and functions
| file | its job | key parts (name, line) |
|---|---|---|
| `bank/app/static/styles.css` | the whole look; comments explain each choice | rules it must keep 9–12; `@font-face` 19–25; contrast note 27–31; tokens `:root` 32–62; `body` tabular digits 74; focus ring 91–93; `.ico` icon mask 96–104; layout grids with `minmax(0, …)` 223–228; account panel `.account` 406–422; `.balance` 425–431; reduced motion 657–659 |
| `bank/app/display.py` | display-only Jinja filters; the server's data and logs keep raw numbers | `indian_amount` 19, `bank_date` 41, `grouped_digits` 63, `rail_label` 70, `initials` 75, `humanise` 84, `register` 89–96 (filters `inr`, `bank_date`, `grouped`, `rail_label`, `initials`, `humanise`) |
| `bank/app/templates/base.html` | the shell every page extends | strip "Sandbox: every account and every rupee here is synthetic" 17; Sandbox badge 28; **Log out** button 37–42; footer "A demonstration bank for research. No real money moves." 88; telemetry block 115–117 |
| `bank/app/templates/macros.html` | shared `icon()` and `seal()` macros | `icon` 10–12 (CSS mask, `aria-hidden`); `seal` SVG in jade `#0F5C47` and brass `#D4A85A` 14–21 |
| `bank/app/templates/dashboard.html` | Balance page | account panel 13–32; `#account-balance` 18; security notice 118 |
| `bank/app/static/bank.js` | 26 lines: shows the IFSC box only for the generic rail | `syncRailFields` 3 |
| `bank/app/static/fonts/` | 7 woff2 files + `OFL-LICENSE.txt` (`ls`) | Sans 400/500/600/700, Serif 400/500, Mono 400 |
| `bank/app/static/icons/` | 56 SVGs + `LICENSE.txt` (`ls *.svg \| wc -l` = 56) | Phosphor, regular weight |
| `bank/app/static/img/` | 6 photos + `guilloche.svg` + `CREDITS.md` (`ls`) | `CREDITS.md` lists each photo's source (not reproduced here) |
| `bank/tests/test_ui_contract.py` | pins what bots, telemetry and tests depend on | `_inspect` 79–88; `test_ui_contract_all_pages` 104–342 |
| `bank/tests/test_display.py` | the filters | `test_indian_amount_groups_like_indian_banks` 37 (cases 20–36), `…never_crashes_on_a_broken_balance` 41, `test_bank_date_puts_the_day_first` 47, `test_small_helpers` 57 |

## 4. Libraries and tools
| library | what it is | why chosen / what was rejected (source) | licence (source) | pyproject extra | import line as written (path:line) | the 1–2 functions we use |
|---|---|---|---|---|---|---|
| IBM Plex Sans / Serif / Mono (woff2, self-hosted) | typefaces | Sans for controls, Serif for titles and money, Mono for UPI ids, IFSC, session ids; all contain ₹ and have same-width digits (bank-ui.md:28; styles.css:15–18) | SIL Open Font License 1.1, Reserved Font Name "Plex" (`fonts/OFL-LICENSE.txt`; `licences.md:86`: npm `@ibm/plex-sans` 2.0.0, `@ibm/plex-serif` 2.0.0, `@ibm/plex-mono` 2.5.0) | none (static files) | `@font-face { font-family: "IBM Plex Sans"; src: url("/static/fonts/IBMPlexSans-Regular.woff2") …` (styles.css:19) | `var(--sans)`, `var(--serif)`, `var(--mono)` (styles.css:56–58) |
| Phosphor Icons, regular | SVG icon set | offline, no CDN (FRONTEND_UPGRADE.md:42 rule: no CDN, package manager or build step) | MIT (`licences.md:85`; `icons/LICENSE.txt`) | none | `<span class="ico" style="--icon:url('/static/icons/{{ name }}.svg');…` (macros.html:11) | CSS `mask` so icons take the text colour (styles.css:96–104; LEARNING_LOG:342) |
| Unsplash photos (6) | login, offer banners, products | offline assets | Unsplash License (`licences.md:84`) | none | `img/*.jpg` | — |
| Jinja2 filters | template formatting | display-only, so logs and the scorer keep raw numbers (display.py docstring; reasoning from where filters run) | BSD-3-Clause (`licences.md:73`) | core | `from jinja2 import Environment` (display.py:12) | `register(env)` (display.py:89) |
| Rejected: any front-end framework, CSS framework, CDN, package manager or build step | — | "Teammates run this on Windows with nothing but Python." (FRONTEND_UPGRADE.md:42); commit subject of `4c181c6` says "(no React)" | — | — | — | — |

## 5. Contract versions this step introduced or changed
none (no contract changed with the UI; the page `id`s, form names and 8 traceable fields are pinned by `test_ui_contract.py`, not by `contracts/`).

## 6. Decisions
### Dui-1: Brand name
- **Kind:** the lead chose, from the brief's §8 list (bank-ui.md:11; FRONTEND_UPGRADE.md:410).
- **Options:** keep "KYA Synthetic Bank" with the "Sandbox" badge, or another clearly fictional name.
- **Choice:** "KYA Synthetic Bank", Sandbox badge on every page (base.html:17, 28).
- **Why:** "Honest, and no risk of matching a real bank. Already built." (bank-ui.md:11)
- **What would have broken:** a name close to a real bank's would break the rule "never a real bank's" (CONTEXT §3 item 11) and AGENTS.md invariant 10 (synthetic data only); reasoning.
- **File:** `docs/decisions/bank-ui.md`.

### Dui-2: Indian digit grouping (`₹84,500.00`, `₹1,50,000.00`)
- **Kind:** the lead chose; first "Not adopted" at the merge (to add no work), then **adopted in the redesign** (bank-ui.md:12, 37).
- **Options:** Western `₹84500.00` / `₹84,500.00`, or Indian grouping.
- **Choice:** Indian grouping through the `inr` filter (display.py:19–38).
- **Why:** "Every Indian bank shows it, and `₹84500.00` looked amateur. The bots already strip commas (`parse_balance_inr`)." (bank-ui.md:37)
- **What would have broken:** nothing in the bots (they strip commas); four test assertions changed format only (bank-ui.md:37).
- **Leftover:** flash messages built in Python still use Western grouping (see §16).

### Dui-3: `autocomplete` attributes kept
- **Kind:** the lead chose (bank-ui.md:13).
- **Why:** "Correct HTML, and it serves the password-manager users in the fairness slice (label `human_setup`). Decided before any session is recorded, so every session sees the same form." Links to design p.8 anti-goal (password managers).

### Dui-4: Dashboard security notice kept
- **Kind:** the lead chose (bank-ui.md:14).
- **Why:** "Real banks show one. Every session sees it, humans and agents alike, so it can't separate them." Text: "KYA Synthetic Bank will never ask for your password, PIN or OTP — not by phone, chat or email." (dashboard.html:118; same on login.html:14).

### Dui-5: Freeze before any recording
- **Kind:** the lead chose (bank-ui.md:15; CONTEXT §3 item 11); the reason comes from the brief (FRONTEND_UPGRADE.md §2.11, lines 148–152).
- **Options:** keep improving the UI during data collection, or freeze before the first recorded session.
- **Choice:** frozen 2026-12-10, first at merge `2c07529`, then moved to the redesign `881cbea` the same day, "Before the first recorded session (none recorded yet), both times" (bank-ui.md:15).
- **Why:** "Layout shapes behaviour, so sessions recorded on two designs would let the actor model learn 'which design' instead of 'who is driving'" (bank-ui.md:57).
- **What would have broken:** a design change mid-collection would give the actor model a shortcut (the same sentence); the learning-log judge answer says the freeze is why that can't happen (LEARNING_LOG:326).
- **What the freeze allows:** server-logic fixes in `routes.py` and `rails/` (bank-ui.md:58). Two changes approved after the freeze: forms filled from links, and forms from other sites refused (bank-ui.md:61–67). A page opened without a link "renders byte for byte as before" (bank-ui.md:64).

### Dui-6: The redesign (jade and brass)
- **Kind:** the lead chose ("judges will see the website", bank-ui.md:24); built in the lead's session (`881cbea`).
- **Options:** keep the merged teal/ink/marigold look (FRONTEND_UPGRADE.md §3.2), or a new look.
- **Choice:** jade `#0F5C47` and brass `#D4A85A` / `#A57A2A` on a cool white; Plex Serif/Sans/Mono; one bold element (the engraved account panel); the shell of an Indian net-banking site (bank-ui.md:26–31).
- **Why:** "Green is open ground among large Indian banks (orange/maroon, purple/orange, blues), so it can't be mistaken for one." (bank-ui.md:27); "a page that looks like a toy makes people behave unlike they would at their real bank, and makes judges take the demo less seriously" (LEARNING_LOG:335). Real banks were pattern references only; "their colours … and assets stay off-limits" (LEARNING_LOG:338).
- **What would have broken:** nothing that had been recorded: "No session had been recorded, so there was nothing to re-record." (bank-ui.md:24). Every id, form, field name, traceable field and study sentence was kept (bank-ui.md:43–45).

### Dui-7: "Log out", not "Sign out"
- **Kind:** the lead chose in the redesign (bank-ui.md:39).
- **Why:** "The volunteers' task cards say 'Log out' ten times, and brief §2.9 requires the screen to match the cards." (bank-ui.md:39; FRONTEND_UPGRADE.md:137).

### Dui-8: Day-first dates; account number in blocks of four
- **Kind:** the lead chose in the redesign (bank-ui.md:38, 40).
- **Choice:** `08 Dec 2026, 18:15` (`bank_date`, display.py:41); `5000 1000 0101` (`grouped`, display.py:63); shown in full, not masked (bank-ui.md:18, 40).

### Dui-9: Study-page wording is never changed
- **Kind:** the lead chose (bank-ui.md:44; CONTEXT §7 line 494: "Copy on study pages is part of the experiment").
- **Kept word for word:** the step-up heading "Additional Confirmation Required" and its sentence "Please confirm this payment before it executes." (stepup.html:11–12; template comment at 5–7: "the wording is part of the step-up the study measures (design p.17-18)"); the payment-requests line "Review carefully before paying." (requests.html:7); the support chat; the transfer labels (bank-ui.md:44).
- **Why:** "tips such as 'ignore urgent requests' on the login page would prime volunteers before the scam cards (H09, H10) and change the data" (bank-ui.md:44).
- **Also:** transaction notes on phones are re-stacked, not scrolled away, because they are logged as seen (`content_view`, remark) (bank-ui.md:46; CONTEXT §7 line 493).

### Dui-10: Left as built
- One-step transfers; `POST /transfer/confirm` stays unreachable from the UI, and "if it is ever wired up, it must first show the real payee id, not the typed name" (bank-ui.md:20). Account numbers not masked (bank-ui.md:18).

## 7. Numbers
| number | what it means | source |
|---|---|---|
| 13 | pages the contract test renders | `test_ui_contract.py:337–340` |
| 8 | `data-traceable` fields, counted over every page | `test_ui_contract.py:13–22, 341–342` |
| 30 | colour custom properties in `:root` (18 named + 12 status: success, danger, warning, info × 3) | `styles.css:33–54`, counted with grep this session |
| 7 | font files (Sans 4, Serif 2, Mono 1) | `ls bank/app/static/fonts` (this session) |
| 56 | icon SVGs | `ls bank/app/static/icons/*.svg \| wc -l` (this session); `licences.md:85` |
| 6 | photos | `ls bank/app/static/img` (this session); `licences.md:84` |
| 7.95 / 15.3 / 7.30 / 4.52 / 7.44 / 5.69 / 3.88 / 3.88 | WCAG contrast ratios claimed in the CSS (white on jade-700; ink on canvas; muted on white; subtle on white; mist on jade-900; brass-400 on jade-900; brass-600 on white; line-strong on white) | `styles.css:28–31`; recomputed with the WCAG 2 formula in this session (`contrast_check.py` in the scratchpad), all 8 match |
| 3:1 | WCAG minimum for a UI part (brass underline, input border) | `styles.css:30` |
| 52 px | balance font size (Plex Serif 500) | `styles.css:425–431` |
| 150 ms | longest transition allowed (rules); 120 ms used | `styles.css:10, 171, 248, 468` |
| 800 × 600 | smallest bot window every control must fit | `styles.css:11`; FRONTEND_UPGRADE.md §2.4 |
| 1024 / 768 / 640 px | layout breakpoints | `styles.css:226, 601, 528` |
| 802 | tests passing after the redesign (787 at the merge) | `bank-ui.md:49, 74` |
| 28 / 28 | real-browser bot tests passing at merge and after the redesign | `bank-ui.md:50, 74` |
| 105 | page views in the live check (five bot windows + 390 and 360 px) | `bank-ui.md:51` |
| 3 of 13 | pages on which the branch's contract test first checked traceable fields | LEARNING_LOG:321 |
| 1,498 / 969 | insertions / deletions in the redesign commit | `git show --stat 881cbea` |
| 4 | test assertions whose format changed with Indian grouping | `bank-ui.md:37` |
| 10 | times the task cards say "Log out" | `bank-ui.md:39` (not recounted: the cards' TOML was not opened by this researcher) |

### Colour tokens (copy for a swatch board)
| token | hex | use (CSS comment) | line |
|---|---|---|---|
| `--jade-950` | `#082B22` | top strip, footer | styles.css:33 |
| `--jade-900` | `#0B3B2E` | the account panel | :34 |
| `--jade-800` | `#0C4A3A` | button hover | :35 |
| `--jade-700` | `#0F5C47` | buttons, links, focus ring | :36 |
| `--jade-100` | `#D7EAE2` | selected things | :37 |
| `--jade-50` | `#EDF5F1` | quiet tints | :38 |
| `--brass-400` | `#D4A85A` | the accent, on dark backgrounds | :39 |
| `--brass-600` | `#A57A2A` | the active-tab underline on white | :40 |
| `--brass-700` | `#7F5A14` | accent text on white | :41 |
| `--brass-50` | `#FBF3E2` | (no comment) | :42 |
| `--mist` | `#B9CCC4` | quiet text on jade | :43 |
| `--ink` | `#14211C` | body text | :44 |
| `--ink-muted` | `#4A5A53` | labels, secondary text | :45 |
| `--ink-subtle` | `#6A7A73` | large text and icons only | :46 |
| `--line` | `#DCE3DF` | hairlines, panel borders | :47 |
| `--line-strong` | `#75857E` | input borders | :48 |
| `--canvas` | `#F4F6F4` | page background: a cool white, not cream | :49 |
| `--surface` | `#FFFFFF` | — | :50 |
| `--success-700/50/200` | `#1B6E46` / `#E6F4EC` / `#BFE0CC` | success | :51 |
| `--danger-700/50/200` | `#B3261E` / `#FCEBEA` / `#F1C4C0` | danger | :52 |
| `--warning-800/50/200` | `#7A4A00` / `#FFF4E0` / `#F0D9AE` | warning | :53 |
| `--info-700/50/200` | `#1F5C99` / `#E8F1FB` / `#C5D9F0` | info | :54 |

Old (merged, superseded) palette for a before/after: `--brand-700 #125E69`, `--ink-950 #0B1F24`, `--accent-400 #E59A3A`, `--text #17252B`, `--canvas #F3F5F6` and the rest at `bank/FRONTEND_UPGRADE.md:176–202`.

Raw colours outside the tokens (all in `styles.css`): `#EBD3A3` (139, 337, 577), `#FAFBFA` (351, 358, 542), `#0F4A3A` and `#092F25` (420, the panel's radial light), `#E7EFEB` (392, 422, 481), `#F0CB86` (483), `#CFE3DA` (571); `rgba(…)` gradients at 387, 392, 418, 441, 478, 609. The seal uses `#0F5C47` and `#D4A85A` inline (macros.html:16–19).

## 8. Code excerpts worth showing (each at most ~25 lines)
### The tokens
- **Where:** `bank/app/static/styles.css:32-41` at HEAD
- **Anchor:** `:root {`
```css
:root {
  --jade-950: #082B22;   /* top strip, footer */
  --jade-900: #0B3B2E;   /* the account panel */
  --jade-800: #0C4A3A;   /* button hover */
  --jade-700: #0F5C47;   /* buttons, links, focus ring */
  --jade-100: #D7EAE2;   /* selected things */
  --jade-50:  #EDF5F1;   /* quiet tints */
  --brass-400: #D4A85A;  /* the accent, on dark backgrounds */
  --brass-600: #A57A2A;  /* the active-tab underline on white */
  --brass-700: #7F5A14;  /* accent text on white */
```
- **What it shows:** one jade family for structure and actions, one brass accent; each token's job in its comment.

### The engraved account panel
- **Where:** `bank/app/static/styles.css:406-422` at HEAD
- **Anchor:** `/* The account panel: the page's one bold element. The rosette is decoration, drawn by our own`
```css
/* The account panel: the page's one bold element. The rosette is decoration, drawn by our own
   script (img/guilloche.svg) and set as a background so it can never catch a click. */
.account {
  position: relative;
  overflow: hidden;
  padding: 32px 36px 28px;
  margin-bottom: 24px;
  border-radius: 16px;
  color: #FFFFFF;
  /* Three layers, top first: a fade that keeps the left side plain jade so the balance and
     ids read cleanly, the rosette, and the jade base with a faint light from the top right. */
  background:
    linear-gradient(90deg, var(--jade-900) 40%, rgba(11, 59, 46, 0.55) 68%, rgba(11, 59, 46, 0) 92%),
    url("/static/img/guilloche.svg") no-repeat right -130px center / 500px 500px,
    radial-gradient(120% 140% at 100% 0%, #0F4A3A 0%, var(--jade-900) 55%, #092F25 100%);
}
```
- **What it shows:** decoration as a background image, so a click can never land on it (telemetry credits clicks to the nearest element with an id); the balance sits on plain jade.

### The balance the bots read
- **Where:** `bank/app/templates/dashboard.html:16-18` at HEAD
- **Anchor:** `      {# Only the amount, as plain text, visible on load: the plain-HTTP bot reads it with`
```html
      {# Only the amount, as plain text, visible on load: the plain-HTTP bot reads it with
         the regex id="account-balance"[^>]*>\s*([^<]+)< (FRONTEND_UPGRADE.md 2.4). #}
      <div class="balance" id="account-balance">₹{{ customer.balance_inr|inr }}</div>
```
- **What it shows:** the restyle kept the one element bots depend on; the `inr` filter only changes how the number reads.

### Indian digit grouping
- **Where:** `bank/app/display.py:19-38` at HEAD (trimmed)
- **Anchor:** `def indian_amount(amount: float) -> str:`
```python
def indian_amount(amount: float) -> str:
    """84500 -> '84,500.00'; 150000 -> '1,50,000.00' (Indian digit grouping, two decimals).
    …
    """
    if not math.isfinite(amount):
        # A NaN or infinite balance is a bug elsewhere (CONTEXT §6); show it, don't crash.
        return str(amount)
    whole, paise = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join([head, *pairs, tail])
    sign = "-" if amount < 0 else ""
    return f"{sign}{whole}.{paise}"
```
- **What it shows:** last three digits, then pairs (lakh, crore); a broken balance is shown, not crashed on (the NaN bug from 1.7).

### Icons as CSS masks
- **Where:** `bank/app/templates/macros.html:10-12` and `bank/app/static/styles.css:96-104` at HEAD
- **Anchor:** `{% macro icon(name, size=20) -%}`
```html
{% macro icon(name, size=20) -%}
<span class="ico" style="--icon:url('/static/icons/{{ name }}.svg');--size:{{ size }}px" aria-hidden="true"></span>
{%- endmacro %}
```
- **What it shows:** the SVG is a mask filled with `currentColor` (styles.css:101–103), so icons take the text colour; `aria-hidden` keeps them silent for screen readers.

### What the contract test refuses on every page
- **Where:** `bank/tests/test_ui_contract.py:79-88` at HEAD
- **Anchor:** `def _inspect(html: str) -> _DOMInspector:`
- **What it shows:** no external asset (`http://`, `https://`, `//`), no duplicate ids ("Selenium silently takes the first one and Playwright refuses to act", lines 85–86); plus, across the test, clickables without ids are refused (lines 42–43) and exactly the 8 traceable fields exist over all 13 pages (334–342).

## 9. Tests
- **Files and what they prove:**
  - `bank/tests/test_ui_contract.py` — every page: ids bots use, form actions/methods/field names, the telemetry script (`/telemetry/telemetry.js`, line 82), no external assets, no duplicate ids, clickables have ids, `#account-balance` holds `84,500.00` (163), exactly 8 traceable fields over 13 pages.
  - `bank/tests/test_display.py` — Indian grouping 0 → `0.00` through `10000000` → `1,00,00,000.00` and `-1234.5` → `-1,234.50` (20–36); NaN shown not crashed (41); day-first dates (47); helpers (57).
  - Browser bot tests (opt-in, `KYA_BROWSER_TESTS=1`): 28 passed at merge and after the redesign (bank-ui.md:50, 74). Not run in this session.
- **One test worth explaining line by line:** `test_ui_contract.py:334-342`: collects `traceable_ids` from all 13 parsed pages and asserts the union equals the 8 expected ids; the comment (335–336) says a stray mark on, say, the login password would make the browser send what's typed there, leaving the server's list as the only guard.
- **How the freeze is enforced:**
  - **A rule, not a hash:** `bank/AGENTS.md:28`, `bank-ui.md:55–59`, CONTEXT §3 item 11. No test pins the bytes of `styles.css` or the templates (grep for `styles.css`, `sha256`, `freeze` in `bank/tests` and `tests/`: no match, this session); `.claude/settings.json` has no bank entry.
  - **What tests do pin:** the interface bots and telemetry use (`test_ui_contract.py`), and the bot tests when opted in. A purely visual change (a colour) would pass every test.
  - **Evidence it held:** since `881cbea`, the only template change is the approved `4358a7b`; no CSS, image, font or icon change (git log, this session).
- **Command run:** `python kya.py test bank/tests -k "… test_display … test_ui_contract …" -v` (2026-12-12, shared with the 1.2–1.6 note): `bank\tests\test_display.py ..............` (14 passed), `bank\tests\test_ui_contract.py .` (1 passed); whole run "27 passed, 124 deselected in 3.36s".

## 10. Try it
- `python kya.py bank --port <free port>` with `KYA_LOG_DIR` set to the scratchpad (main session only; researchers start no server). Log in as `aarav` / `demo123` (`bank/app/seed.json:5–14`; shown on the login page, `login.html:37`). `python kya.py bank` uses `bank/app/seed.json` unless `KYA_BANK_SEED` is set (`store.py:309–312`).
- `python kya.py test bank/tests -k "test_display or test_ui_contract"` — run as part of the command in §9.
- Phone layout: open any page at 390 px and 360 px wide (bank-ui.md:51).

## 11. What went wrong
| problem | how it was found | fix (commit) | the rule we keep now | source |
|---|---|---|---|---|
| A "Step 1 of 2" label on a form that pays at once | the lead's review of the branch | `82a2591` ("no false step label") | screens say what the flow does | LEARNING_LOG:321 |
| Logo and footer links had no ids, so their clicks were logged with no target | review | `82a2591` ("ids on new links"); new links `footer-payees`, `footer-transfer`, `footer-requests` (bank-ui.md:45) | every clickable has an id (`test_ui_contract.py:42–43`) | LEARNING_LOG:321 |
| Pages wider than the screen on phones (`1fr` columns can't shrink below a table) | only a live check at every window size | `82a2591` (`minmax(0, 1fr)`, styles.css:223–228) | "A UI branch needs the browser bot tests and a live check at every window size." | LEARNING_LOG:321–322; CONTEXT.md:495 |
| The new contract test missed duplicate ids and checked traceable fields on 3 of 13 pages | review | strengthened at merge (bank-ui.md:73) | duplicates refused; traceable counted over all 13 pages | LEARNING_LOG:321; `test_ui_contract.py:85–88, 334–342` |
| `git merge -F -` doesn't read standard input | merging | message written to a file | — | LEARNING_LOG:323 |
| The plain-HTTP bot read the first number on the page as the balance | found during the redesign | `0ca64b0` (2.1) | bots read `#account-balance` | LEARNING_LOG:343; CONTEXT.md:440 |

## 12. Lessons
- "Freeze the design before recording anything, so the model learns who is driving, not which design they saw." (LEARNING_LOG:319)
- "Restyle the measuring instrument without moving any of its dials." (LEARNING_LOG:336)
- "Check what a page logs before hiding anything on it." (CONTEXT.md:493)
- "Copy on study pages is part of the experiment." (CONTEXT.md:494)
- "A UI branch needs the browser bot tests and a live check at every window size." (CONTEXT.md:495)
- "Icons are CSS masks, so they take the text colour; an `<img>` of the same SVG is always black." (LEARNING_LOG:342)

## 13. Status honesty: what is not built, or in progress
- **Not done:** the 200 % zoom check and a screen-reader pass (bank-ui.md:53, 76; CONTEXT.md:434). The brief asked for both (FRONTEND_UPGRADE.md:392, 395). The design's anti-goal on screen-reader users (p.8) and its probe check "with a screen reader" (p.31) make the screen-reader pass relevant later (probes, PLAN 4.2, not built).
- **Screenshots approved:** "Reviewed during the merge review (all pages at 7 sizes in Chromium)"; no screenshot files are in the repo (bank-ui.md:75; `find docs bank -iname "*.png" -o -iname "*.jpg" -o -iname "*.webp"` outside `static/img` found none, this session).
- **The confirm page** is styled but unreachable from the UI (bank-ui.md:20).
- **Step-up page** is the simple same-browser version; the design's device-bound step-up (p.17–18) is PLAN 3.11, not built; when it is built, its look will need the lead's approval and a re-record plan (bank-ui.md:57).
- **Flash messages** are not formatted by the display filters (see §16).

## 14. Book material ideas
- **Diagrams:**
  - swatch board of the 30 colour tokens with their jobs and contrast pairs (from §7);
  - before/after strip: teal/ink/marigold (FRONTEND_UPGRADE.md §3.2) vs jade/brass, same page skeleton with ids marked as "dials that didn't move";
  - "what a restyle may touch": look (CSS, images, fonts) vs dials (ids, form names, traceable fields, `#account-balance`, study sentences) vs server logic; with the test that guards each;
  - timeline of 2026-12-09/10: brief 21:37 → branch 22:14 → review fixes 15:41 → merge 15:42 → freeze 15:57 → redesign 16:37 → approved prefill change 22:24 → first recorded sessions 2026-12-11 (CONTEXT §1, 2.2 part 1).
- **Toy example idea:** Indian vs Western grouping (`toy_indian_grouping.py` in `C:\Users\tejas\AppData\Local\Temp\claude\s\298220066334\scratchpad\research\R1-B\`, run this session: `150000 -> 1,50,000 | western: 150,000`); a guilloche ring r(t) = R + a·sin(n·t) (formula from `img/CREDITS.md:20`), plotted with matplotlib in the scratchpad (not written yet).
- **Real example from our repo:** the account panel (dashboard.html:13–32 + styles.css:406–431) and the step-up template comment (stepup.html:5–7).
- **Judge asks:**
  - "Your bank's design changed mid-project. Couldn't the model learn the design instead of the driver?" — Frozen before the first recorded session; all sessions use one design (bank-ui.md:15, 57; LEARNING_LOG:325–326).
  - "Could the redesign have broken the bots?" — Not without a test failing: `test_ui_contract.py` pins ids, forms, field names and traceable fields; 28/28 browser bot tests passed (bank-ui.md:43, 50).
  - "Why no security tips like 'beware of urgent requests'?" — They would prime volunteers before the scam cards (bank-ui.md:44).
  - "Is it accessible?" — WCAG AA contrast on every text pair (styles.css:28–31, recomputed), visible focus, icons silent, reduced-motion respected (657–659); zoom and screen-reader checks not done.
  - "Does it copy a real bank?" — Patterns only, never branding or colours; the name is "KYA Synthetic Bank" with a Sandbox badge (bank-ui.md:11, 24, 27).
- **Check yourself:**
  - Q: Which elements could not change in the redesign? A: ids, form addresses/methods/field names, the 8 traceable fields, the telemetry script, `#account-balance` holding only the amount, and study-page wording (bank-ui.md:43–44).
  - Q: Would a colour change fail a test? A: No; the freeze of the look is a rule (bank/AGENTS.md:28), tests pin the interface only.
  - Q: Why are transaction notes re-stacked on phones instead of hidden? A: They are logged as `content_view` when the page loads, so they must be on screen (bank-ui.md:46).
- **Rebuild checklist outline:**
  1. Fonts, icons, photos copied into `bank/app/static/` with their licences (`licences.md:84–86`).
  2. Tokens in `:root`; check every text pair's contrast (test: recompute the 8 ratios).
  3. `display.py` filters + `test_display.py` (write the cases first).
  4. Templates restyled with ids, names and traceable marks unchanged; `test_ui_contract.py` passes.
  5. Opt-in browser bot tests pass; live check at the five bot windows + 390/360 px.
  6. Freeze recorded (decision file, CONTEXT, area AGENTS.md) before the first recorded session.
- **Screenshots needed:** every page at 1440 and 390 px (FRONTEND_UPGRADE.md:362): `/login`, `/signup`, `/` (account panel close-up too), `/payees`, `/transfer`, `/bills` after fetching `citypower` / `900112233`, `/shop`, `/requests`, `/support`, step-up, step-up done, logout; a before/after pair needs the pre-redesign look, which only exists in git (`2c07529`): not to be rebuilt without the lead (not computed).
- **Chart data files:** none (the swatch board can be drawn from the token table in §7).
- **Estimated pages for this chapter:** 6–8.

## 15. Not computed (wanted, but no source exists)
- Contrast ratios of the old (superseded) palette — not computed.
- Screenshots of the pre-redesign UI — none in the repo.
- The 200 % zoom and screen-reader results — not done (bank-ui.md:53).
- The script that drew `guilloche.svg` — not in the repo (only its formula and ring parameters in `img/CREDITS.md:20`).
- Byte size of the page weight / load time — not computed.

## 16. Looks wrong in the repo (report only, never fix)
- **Flash amounts don't follow the redesign's grouping:** `bank-ui.md:37` says flash texts "still say `₹1500.00`", but the code formats them with Python's `:,.2f` (`bank/rails/rails.py:166, 184`; `bank/app/routes.py:467, 476`), which prints `₹1,500.00` and `₹150,000.00`, while the page filter prints `₹1,50,000.00` (checked with a read-only call to `indian_amount`, this session). So the doc's example is wrong and lakh-sized flashes use Western grouping.
- **`bank/FRONTEND_UPGRADE.md` §3** still describes "Sign out" in the shell and two-step money moves (§3.1), with only a note at line 158 saying it is superseded in part; a reader may take the old text as current.
- **The freeze has no byte-level guard:** nothing fails if `styles.css` or a template's look changes (§9). Whether that is enough is the lead's call; reported, not judged.
- **`bank/app/static/bank.js:1`** comment says "(no event logging yet)"; harmless but stale.
