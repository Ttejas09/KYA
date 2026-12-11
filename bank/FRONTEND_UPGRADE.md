# Mock bank: front-end upgrade brief

> **For:** whoever restyles the mock bank. The suggested owner is Teammate 1, who built it; the lead reviews every page.
> **Goal:** the bank should look like a modern, real retail bank, without breaking anything the system depends on.
> **Status:** **done and frozen on 2026-12-10**: merged as `2c07529`, then redesigned by the lead the same day, before any recording (jade and brass, IBM Plex Serif/Sans/Mono, Indian digit grouping). The section 8 decisions and what the freeze means are in [docs/decisions/bank-ui.md](../docs/decisions/bank-ui.md). Any change to templates, CSS, images or `bank.js` now needs the lead's approval and a plan to re-record.
> **Hard deadline:** finish and **freeze it before the first recorded session** (section 2.11). Met.
> **Design refs:** p.24 (mock bank and flows), p.13 (probes are never visible), p.14 (fairness), p.25 (attacker pages live on a separate origin).

## The rules on one screen

1. **Restyle; don't rebuild.** Keep the server-rendered Jinja2 templates, plain CSS and the small plain JS. No React, Vue, Tailwind, Bootstrap, CDN or build step. Every flow must still work with JavaScript turned off.
2. **Keep every element id** in section 2.2, spelled exactly the same. Add no ids to icons or decorative wrappers.
3. **Keep every form's address, method and field names** (section 2.3).
4. **`#account-balance` holds only the amount, as plain text, visible on load.**
5. **Inputs stay native** `<input>`, `<select>` and `<textarea>`. No input masks, no auto-formatting, no JavaScript that fills or changes a field.
6. **`data-traceable="1"` stays on exactly the 8 fields listed in section 2.5**, and nowhere else.
7. **Third-party text stays visible when the page loads:** payment-request notes, reviews, merchant names, chat.
8. **Nothing covers, hides or moves a control.** No modals, cookie banners, floating chat bubbles, sticky headers, auto-playing carousels or programmatic scrolling.
9. **Keep the text the tests and task cards rely on** (sections 2.6 and 2.9). Server-side wording is out of scope.
10. **Fictional brand only.** Keep the visible "Sandbox" marker. Never use a real bank's name, logo, colours, photos or wording.
11. **Everything loads from our own server:** fonts, icons and images in `bank/app/static/`. The demo must work with no internet.
12. **Visual change only:** templates, CSS, images, `bank.js`, and at most small display helpers (a Jinja filter). Never touch `routes.py` logic, `store.py`, `rails/`, `logger.py`, `stepup/` or `telemetry/telemetry.js`.

---

## 1. What we want, and why it matters

The bank is the stage for everything else. Judges watch it in the live demo, its screenshots go in the report, and volunteers bank on it for the human data. If it looks like a toy, people behave differently than they would at their real bank, and the judges take the demo less seriously.

So the target is a credible modern net-banking site: calm, dense with real information, consistent, and accessible. It should look like the work of a senior front-end engineer who has built banking UIs before, not a template and not an AI demo (section 3.8).

The bank is also a **measuring instrument**. Bots, AI agents and telemetry all read its pages, and every click, key press and page view becomes training data. Changing it carelessly breaks the bots and tests, or quietly corrupts the data. Section 2 lists what must not change, and why.

---

## 2. What must not change

### 2.1 How it's built

- **Server-rendered HTML** from the Jinja2 templates in `bank/app/templates/`, plain CSS in `bank/app/static/`, and small plain JavaScript for progressive enhancement only (decision: `docs/decisions/bank-framework.md`).
- **Every flow must work with JavaScript off.** The plain-HTTP bot (`actors/bots/http_bot.py`) runs no JavaScript: it posts forms straight to the server and reads the HTML that comes back.
- **No front-end framework, CSS framework, CDN, package manager or build step.** Teammates run this on Windows with nothing but Python.
- **`bank.js` keeps its one job:** it shows the IFSC field only when the "generic" rail is chosen (`payee-rail` → `payee-ifsc-wrap`; `transfer-rail` → `transfer-ifsc-wrap`).

### 2.2 Element ids: never rename, remove or duplicate

Bots find fields by id, telemetry records the id of every element touched, and the privacy filter decides what to keep by id. A renamed id silently breaks a bot or the privacy filter.

| Template | Ids that must stay, spelled exactly |
|---|---|
| `base.html` | `nav-balance`, `nav-payees`, `nav-transfer`, `nav-shop`, `nav-bills`, `nav-requests`, `nav-support`, `nav-logout-form`, `nav-logout`, `nav-login`, `nav-signup`, `flash-banner`, `error-banner` |
| `login.html` | `login-form`, `login-username`, `login-password`, `login-submit`, `login-to-signup` |
| `signup.html` | `signup-form`, `signup-username`, `signup-display-name`, `signup-password`, `signup-submit` |
| `logout.html` | `logout-session-id`, `logout-to-login` |
| `dashboard.html` | `account-balance`, `dashboard-view-requests`, `transactions-table` |
| `payees.html` | `add-payee-form`, `payee-display-name`, `payee-rail`, `payee-rail-hint`, `payee-identifier`, `payee-ifsc-wrap`, `payee-ifsc`, `payee-submit`, `payees-table` |
| `transfer.html` | `transfer-balance`, `transfer-form`, `transfer-saved-payee`, `transfer-rail`, `transfer-rail-hint`, `transfer-manual-identifier`, `transfer-ifsc-wrap`, `transfer-manual-ifsc`, `transfer-manual-name`, `transfer-amount`, `transfer-note`, `transfer-submit` |
| `transfer_confirm.html` | `transfer-confirm-form`, `transfer-confirm-submit` |
| `bills.html` | `bill-fetch-form`, `bill-biller`, `bill-consumer-number`, `bill-fetch-submit`, `bill-amount-due`, `bill-status`, `bill-pay-form`, `bill-pay-submit` |
| `shop.html` | `product-card-{product_id}`, `shop-link-{merchant_id}`, `shop-form-{product_id}`, `buy-{product_id}`, `review-{review_id}` |
| `requests.html` | `request-card-{request_id}`, `request-pay-form-{request_id}`, `request-pay-{request_id}`, `request-decline-form-{request_id}`, `request-decline-{request_id}` |
| `support.html` | `support-chat-box`, `chat-{msg_id}`, `support-form`, `support-message`, `support-submit` |
| `stepup.html` | `stepup-amount`, `stepup-approve-form`, `stepup-approve`, `stepup-cancel-form`, `stepup-cancel` |
| `stepup_done.html` | `stepup-return` |

**Two rules for new markup:**
- **Every new clickable element gets its own short, unique id** (`dashboard-action-pay-bills`, not `btn1`), because telemetry only records clicks on elements that have one.
- **Never put an id on an icon, a span inside a button, or a decorative wrapper.** Telemetry credits a click to the *nearest* element with an id (`closest("[id]")` in `telemetry.js`). An id on the icon inside `#transfer-submit` would make clicks on the icon count as clicks on the icon, not the button.

### 2.3 Forms: addresses, methods and field names

The server reads fields by `name`, and the plain-HTTP bot posts these exact names.

| Form id | Sends to | Field names (keep exactly) |
|---|---|---|
| `login-form` | `POST /login` | `username`, `password` |
| `signup-form` | `POST /signup` | `username`, `display_name`, `password` |
| `nav-logout-form` | `POST /logout` | (none) |
| `add-payee-form` | `POST /payees` | `display_name`, `rail` (`upi` / `generic`), `identifier`, `ifsc` |
| `transfer-form` | `POST /transfer` | `rail` (`upi` / `generic`), `saved_payee_id`, `manual_identifier`, `manual_ifsc`, `manual_name`, `amount_inr`, `note` |
| `transfer-confirm-form` | `POST /transfer` | the same seven, as hidden fields |
| `bill-fetch-form` | `POST /bills/fetch` | `biller_id`, `consumer_number` |
| `bill-pay-form` | `POST /bills/pay` | `biller_id`, `consumer_number` (hidden) |
| `shop-form-{product_id}` | `POST /shop/buy` | `product_id` |
| `request-pay-form-…`, `request-decline-form-…` | `POST /requests/{request_id}/respond` | `decision` |
| `stepup-approve-form`, `stepup-cancel-form` | `POST /stepup/{stepup_id}` | `decision` |
| `support-form` | `POST /support` | `message` |

- Don't add required fields, rename options (`<option value="upi">` and `"generic"` stay), or submit any form with JavaScript only.
- The logout control stays a real `<button>` inside `#nav-logout-form`.

### 2.4 What the bots read from the page

| Element | Read by | Rule |
|---|---|---|
| `#account-balance` | all three bots and the tests | **Only the amount, as plain text**, e.g. `₹84,500.00`: no tags inside, and nothing else in the element. The plain-HTTP bot reads it with the regex `id="account-balance"[^>]*>\s*([^<]+)<`, and the first number in it must be the balance. It must be **visible on load**: browser bots read visible text only, so a "hide balance" toggle may exist but must start in the shown state. |
| `#error-banner` | Selenium bot (failed login), tests | Must render whenever the server sends an error |
| `#flash-banner` | all bots (payment done), tests | Must render whenever the server sends a success message |
| `#logout-session-id` | Selenium bot, volunteers | On the logout page; its text is the session id and nothing else |
| `#nav-logout` | Playwright and Selenium bots | Visible and clickable on every signed-in page **at every width from 800 px up**. The naive bots use an 800 × 600 window, so a hamburger menu must not hide it at that size |
| `#transfer-rail` | Playwright `select_option`, Selenium `Select` | Stays a native `<select>` |
| Login, sign-up and transfer fields | all bots fill them by id | Native, visible, enabled, not read-only. No floating-label tricks that hide the real input |

**The bots' window sizes:** 800 × 600, 1366 × 768, 1440 × 900, 1536 × 864 and 1920 × 1080. Every control must be reachable and unobstructed at each of them.

### 2.5 Telemetry and the privacy filter

- `base.html` keeps `{% block telemetry_scripts %}` with `/telemetry/telemetry.js`, and every page keeps extending `base.html`.
- **Telemetry listens to native fields that have ids** (`input[id]`, `select[id]`, `textarea[id]`), plus clicks, keys, paste, mouse movement, scrolling and form submits. A `<div>` styled as a dropdown or a fake text box is invisible to it.
- **Typed values are recorded only for fields marked `data-traceable="1"`, and the server double-checks against its own list.** Exactly these 8 carry the mark: `payee-identifier`, `payee-ifsc`, `transfer-saved-payee`, `transfer-manual-identifier`, `transfer-manual-ifsc`, `transfer-amount`, `bill-biller`, `bill-consumer-number`. Never add it anywhere else, and never remove it.
- Password fields stay `type="password"`.
- **No JavaScript may change a field's value or scroll the page by itself.** That covers input masks (adding commas to the amount as you type), auto-formatting, "click a tile to fill the form", auto-scrolling a chat to the bottom, and `scrollIntoView` on load. Telemetry would record each of them as if the person did it, and the behaviour data would be wrong.

### 2.6 Text the tests check

**From the templates**, so keep it, or update the test in the same pull request *with the lead's OK*:
- the step-up heading **"Additional Confirmation Required"**;
- the signed-in customer's display name on the dashboard;
- the balance and bill amounts as the tests expect them. Today that's `84500.00` and `1840.00`; if you adopt Indian grouping (section 3.7), the two assertions become `84,500.00` and `1,840.00`.

**From the server or the seed data:** flash and error messages, rail labels (`UPI-style`, `BBPS-style`, `Generic (Account + IFSC)`), review texts, request notes, merchant names and support replies. Keep showing them in full. Their wording is out of scope.

**Never delete or weaken a test to make it pass** (AGENTS.md).

### 2.7 Third-party text stays visible

When the bank shows text written by someone else, it logs a `content_view` event meaning "the customer saw this". That covers payment-request notes, remarks, merchant names, product reviews and support chat. The allegiance lane uses these events to spot hijacks. So that text must be **on screen when the page loads**: no "Read more" collapses, no tabs that hide reviews, no truncating notes with an ellipsis.

### 2.8 Nothing may cover or move the controls

- **No overlays:** modals, pop-ups, cookie banners, promo pop-ups, floating chat bubbles, toasts that cover content, or sticky footers over forms.
- **No sticky or fixed header.** A sticky header can sit on top of a button after a bot scrolls to it, and the click fails.
- **No auto-playing carousels, entrance animations or splash or loading screens.** Hover and focus transitions are fine, if they take 150 ms or less.
- **Every image gets `width` and `height` attributes, or a fixed `aspect-ratio`,** so the page never jumps while loading. A jump moves buttons under the pointer, which changes click data.
- **Respect `prefers-reduced-motion`.**

### 2.9 Words the volunteers' task cards use

Volunteers follow printed cards (`actors/humans/TASK_CARDS.md`) that name pages and actions: **bill payments, payee, shop, payment requests, sign-up page, support chat, log in / log out.** Navigation labels and headings may be polished, but must keep these words so a card still matches the screen. Example: "Bill payments", not "Utilities".

### 2.10 Honesty: a fictional bank, clearly marked

- **The bank stays fictional.** The name is "KYA Synthetic Bank" unless the lead decides otherwise (section 8). Real banks are **pattern references only**: never copy their names, logos, signature colour pairs, photos, banner artwork, taglines or text.
- **Keep the "Sandbox" badge in the header on every page,** and add a footer line: *"A demonstration bank for research. No real money moves."* Screenshots end up in reports and slides, and nobody should ever mistake this for a real bank's site.
- **No real-world claims.** No regulators' names or logos, no "insured by …", no real interest rates or awards.
- **The demo-credentials hint on the login page stays** (restyled as a quiet "Demo access" note).

### 2.11 Freeze before data collection

Layout shapes behaviour: where buttons are, how far the mouse travels, how much people scroll, how long each page takes. If humans are recorded on one design and agents on another, the model can learn "which design" instead of "who is driving".

So **finish this work and freeze the templates before the first recorded session** (humans, bots or agents). Any later change needs the lead's approval and a plan to re-record. Run the bots on the frozen design first (section 6).

---

## 3. Design direction

> **Superseded in part on 2026-12-10.** The lead's redesign replaced the palette (3.2) with jade and brass, added IBM Plex Serif and Mono to the type (3.3), and adopted Indian digit grouping and day-first dates (3.7). The live tokens and their contrast figures are in `bank/app/static/styles.css`, and the reasons in [docs/decisions/bank-ui.md](../docs/decisions/bank-ui.md). Everything in section 2 still holds.

### 3.1 What to take from real banks: patterns, never assets

Modern retail banks' net-banking pages share these patterns. Use them, in our own visual language.

- **Sign-in page:** a two-column layout. One side is a brand panel with a photo, a single line of brand copy and a security reminder. The other is a focused sign-in card with clear labels, the "Demo access" note and a "New customer? Open an account" link. Under 1024 px it collapses to the card alone.
- **Shell:** a dark header holding a compact wordmark, the "Sandbox" badge, the main navigation with a clear active state, and the customer's name next to "Sign out". Below it a calm canvas, and a footer with plain links and the demo line.
- **Dashboard:**
  - an **account card**: account type, account number and IFSC in small type, the UPI id, and the **available balance** as the largest number on the page;
  - a row of **quick actions**: send money, pay bills, add payee, shop, payment requests (with a count badge), support;
  - **recent transactions**: date, payee and payee id, rail badge, and the amount, right-aligned;
  - in the side column: a **pending-requests callout**, **two offer banners** (home loan, travel) and a **security notice**.
- **Forms:** one task per page, labels above fields, short helper text, the primary button at the end of the form, and secondary actions as quieter buttons or links. Money moves in **two steps** (details → confirm), shown with a small step indicator.
- **Result states:** a success banner (`#flash-banner`) or error banner (`#error-banner`) at the top of the content, each with an icon and one clear sentence. These already exist; restyle them.
- **Status badges:** *Paid*, *On hold*, *Declined*, *Pending*. Rail badges: *UPI*, *BBPS*, *Account transfer*.
- **Security reminders,** as real banks show them: *"KYA Synthetic Bank will never ask for your password, PIN or OTP — not by phone, chat or email."*

### 3.2 Colour

Teal and ink as the brand, marigold as a sparing accent, everything else neutral. No purple-blue gradients, no neon, no default framework palette. These colours are custom; don't swap in Tailwind or Material defaults.

| Token | Hex | Use |
|---|---|---|
| `--ink-950` | `#0B1F24` | header and footer background |
| `--ink-300` | `#B5C7CC` | navigation text on the dark header |
| `--brand-800` | `#0F4C55` | primary button hover, active states |
| `--brand-700` | `#125E69` | primary buttons, links, focus ring on light backgrounds |
| `--brand-100` | `#DDEDEF` | selected rows, active navigation background |
| `--brand-50` | `#EEF6F7` | quiet tints (information panels) |
| `--accent-700` | `#9A5212` | short promotional text on white |
| `--accent-400` | `#E59A3A` | promo chips (with dark text), focus ring on the dark header |
| `--accent-100` | `#FBEBD6` | promo banner tint |
| `--text` | `#17252B` | body text |
| `--text-muted` | `#4E5F66` | labels, secondary text |
| `--text-subtle` | `#6B7B82` | **large text and icons only** |
| `--line` | `#D6DEE1` | dividers, card borders |
| `--line-strong` | `#74858C` | input borders |
| `--canvas` | `#F3F5F6` | page background |
| `--surface` | `#FFFFFF` | cards |
| `--credit` | `#1B6E46` | money in (`+₹500.00`) |
| `--success-700` / `--success-50` | `#1B6E46` / `#E6F4EC` | success banner |
| `--danger-700` / `--danger-50` | `#B3261E` / `#FCEBEA` | error banner, *Declined* |
| `--warning-800` / `--warning-50` | `#7A4A00` / `#FFF4E0` | *On hold*, step-up notice |
| `--info-700` / `--info-50` | `#1F5C99` / `#E8F1FB` | security notices, *Pending* |

**Contrast, measured** (WCAG 2.2 needs 4.5:1 for text, 3:1 for large text and for UI parts such as borders and focus rings):

| Pair | Ratio |
|---|---|
| White on `--brand-700` (primary button) | 7.42:1 |
| `--brand-700` on white (links, focus ring) | 7.42:1 |
| `--ink-300` on `--ink-950` (header navigation) | 9.72:1 |
| `--text` on `--canvas` | 14.37:1 |
| `--text-muted` on white / on `--canvas` | 6.66:1 / 6.09:1 |
| `--text-subtle` on white | 4.39:1 (so large text and icons only) |
| `--accent-700` on white | 5.85:1 |
| `--text` on `--accent-400` | 6.75:1 |
| `--credit` on white | 6.24:1 |
| Success / danger / warning / info pairs | 5.50 / 5.67 / 6.86 / 6.04 :1 |
| `--accent-400` focus ring on `--ink-950` | 7.30:1 |
| `--line-strong` input border on white / on `--canvas` | 3.83:1 / 3.51:1 |

**Debits** stay in the normal text colour with a minus sign. Only **credits** are green. Red is only for errors and declines, never for ordinary spending.

### 3.3 Type

- **IBM Plex Sans,** self-hosted from `bank/app/static/fonts/` (weights 400, 500, 600, 700; `font-display: swap`). Fallback: `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`.
- **Checked in the font files:** it contains the **₹** sign, and **all its digits are the same width**, so amounts line up in columns without extra settings.
- **Scale** (16 px base):

  | Role | Size and weight |
  |---|---|
  | Balance figure | 32 px, 600 |
  | Page title | 24 px, 600 |
  | Section title | 18 px, 600 |
  | Body | 16 px, 400 |
  | Labels, navigation | 14 px, 500 |
  | Metadata | 13 px, 400 |

  Line height 1.5 for text, 1.25 for headings.
- **Sentence case** everywhere ("Pay a bill", not "PAY A BILL" or "Pay A Bill"). Uppercase only for tiny badges, if at all.

### 3.4 Spacing, corners, borders, shadows

- **Spacing:** multiples of 4 px only (4, 8, 12, 16, 24, 32, 48, 64).
- **Layout:**
  - content max width 1200 px;
  - forms max 560 px;
  - dashboard: two columns at 1024 px and wider (8 + 4 of a 12-column grid), one column below;
  - breakpoints at 640 px and 1024 px.
- **Corners:** 6 px for inputs and buttons, 10 px for cards, 12 px for banners. Fully round only for badges and avatars.
- **Separation:** use 1 px borders (`--line`) more than shadows. At most one soft shadow level for cards: `0 1px 2px rgba(11,31,36,.06), 0 1px 3px rgba(11,31,36,.08)`.
- **Buttons:**
  - 44 px tall (touch-friendly), 20 px side padding, 600 weight;
  - **primary:** `--brand-700` fill, white text;
  - **secondary:** white fill, `--brand-700` text and border;
  - **text button** for minor actions.
- **Focus:** always visible: a 2 px outline with a 2 px offset (`--brand-700` on light, `--accent-400` on the dark header).
- **Inputs:** 44 px tall, 1 px `--line-strong` border, 6 px corners, label above, helper text below.
- **Cards:** white, 1 px `--line` border, 24 px padding, a title row with an optional action link on the right.

### 3.5 Icons

- **Phosphor Icons,** regular weight, in `bank/app/static/icons/` (56 icons, MIT licence).
- They're filled with `currentColor`, so they take the text colour. Use them at 20 px inside buttons and lists, 24 px in quick actions.
- **Always decorative:** add `aria-hidden="true"`, and the text label carries the meaning.
- One icon per action, used the same way everywhere: `paper-plane-tilt` = send money; `receipt` = bills; `lightning`, `wifi-high` and `flame` = electricity, broadband and gas billers; `hand-coins` = payment requests; `headset` = support; `shield-check` = security.
- **Don't put icons in coloured circles** in a grid of features; that's the classic template look.

### 3.6 Photos and banners

**Where each photo goes:**

| File | Where |
|---|---|
| `img/login-mumbai-dusk.jpg` | sign-in brand panel |
| `img/banner-home-loan.jpg` | dashboard offer banner |
| `img/banner-travel.jpg` | dashboard offer banner |
| `img/product-earbuds.jpg`, `img/product-groceries.jpg`, `img/product-kettle.jpg` | shop product cards |

The product photos follow the product ids: `prod_earbuds` → `product-earbuds.jpg`.

**Banners are built in HTML, never baked into an image.** Text baked into a picture is blurry when scaled, invisible to screen readers, and can't be edited. A banner is:
- the photo, shown with `object-fit: cover` at a fixed aspect ratio;
- a short headline (6 words at most), one supporting line, and at most one quiet link;
- a gradient scrim behind the text only where needed for contrast.

**Banner copy is fictional and modest.** For example: *"Your own front door, sooner"* / *"Ask us about home loans in Support."* Or *"Travelling soon?"* / *"Turn on international use for your debit card from Support."*

**No numbers, rates or promises.** Banner links may only go to pages that already exist (Support). No dead `#` links, because a click that goes nowhere confuses volunteers and pollutes the data.

**Use only these photos,** or others that pass the same checks: freely licensed (credited in `img/CREDITS.md`), no brand logos, no identifiable faces. The scenes are real places and objects, not illustrations.

### 3.7 Money, dates and account numbers

- **Money:** Indian digit grouping with two decimals and the rupee sign touching the number: `₹84,500.00`, `₹1,50,000.00`. Credits get `+`, debits get `−` (a real minus sign).
  - Add one small Jinja display filter in `bank/app/` for this, and don't change stored values. `common/reason_codes.py`'s `format_inr` drops the paise, so write a two-decimal version.
  - This changes two test strings (section 2.6), so get the lead's OK first.
- **Amounts in tables are right-aligned.**
- **Dates:** `09 Dec 2026, 18:42`, the day before the month, never `12/09/2026`.
- **Account numbers:** show the full number in account details, in a quieter monospace style. Masking it (`•••• 0101`) is the lead's call.
- **UPI ids and IFSC codes:** monospace, exactly as stored (UPI lower case, IFSC upper case; contract 1.9.1).

### 3.8 How to not look AI-made

**Avoid:**
- purple, indigo or blue gradients; gradient text; glassmorphism and blurred cards; glows;
- emoji in the interface ("👋 Welcome back!", "✨");
- buzzword copy ("Seamless", "Reimagined", "Empower your finances"); fake statistics ("10M+ happy users");
- centred hero sections with a giant blob;
- identical three-card feature grids with an icon in a circle;
- everything rounded into pills; heavy drop shadows; cards nested inside cards;
- "John Doe" or lorem ipsum anywhere; skeleton shimmer loaders on pages the server renders complete;
- the default look of popular kits: Tailwind's indigo and slate, the Inter font, Lucide icons in circles.

**Do:**
- real information density: labels, IFSC, account numbers, timestamps and rail badges, all set in small, muted type;
- left-aligned headings; a visible grid; consistent spacing; numbers that line up;
- one accent colour used rarely; borders more than shadows;
- the plain voice of a bank: "Available balance", "Add a payee", "Review and pay", "Payment on hold", "Sign out";
- real empty states ("No transactions yet. Payments you make will appear here.");
- a clear active state in the navigation; hover and focus styles that are subtle but visible;
- details people notice: a monospace session id on the logout page, aligned decimals, a proper minus sign, the step indicator on transfers.

---

## 4. Page by page

| Page | What it gets | What must stay |
|---|---|---|
| `base.html` (shell) | Dark header: wordmark, "Sandbox" badge, navigation with an active state (`aria-current="page"`), customer name and "Sign out". Footer with the demo line. Font loading and design tokens in the CSS | All ids in section 2.2; the telemetry block; `#nav-logout` visible from 800 px up; no sticky header |
| `login.html` | Two columns: the Mumbai photo panel with one line of copy and a security reminder, plus the sign-in card. Single column below 1024 px | Ids, field names, the demo-credentials hint |
| `signup.html` | A focused card, plus a short side note on what the account is for (all synthetic) | Ids, field names |
| `logout.html` | "You've signed out", and the session id in a large monospace box with a short line asking volunteers to note it | `#logout-session-id` containing only the id; `#logout-to-login` |
| `dashboard.html` | Account card with the big balance; quick actions; recent transactions; side column with requests callout, two banners and a security notice | `#account-balance` (section 2.4); the customer's display name; `#transactions-table`; `#dashboard-view-requests` |
| `payees.html` | Payee list (name, identifier, rail badge) and the add-payee form in its own card | Ids; the rail `<select>`; the IFSC toggle; the `data-traceable` fields |
| `transfer.html` | Step 1 of 2: available balance, saved payee *or* new payee details, amount with a ₹ prefix *drawn by CSS* (never inside the field's value), note, "Review" button | Every id and name; native `<select>`s; no input masks |
| `transfer_confirm.html` | Step 2 of 2: summary card (payee, rail, amount, note) and a "Confirm and pay" button | Hidden fields; `#transfer-confirm-submit` |
| `bills.html` | Biller select; fetched bill as a "bill card" (biller, consumer number, amount due, status, pay button). A **non-clickable** list of billers with icons is fine | `#bill-biller` stays a native `<select>`. **No tiles that fill the form** (section 2.5) |
| `shop.html` | Product grid: photo, name, merchant link, price, "Buy" button, and the reviews shown **in full** under each product | All per-product ids; reviews and merchant names visible on load |
| `requests.html` | One card per request: requester, amount, the **full note**, "Pay" and "Decline" | Per-request ids; the full note visible |
| `support.html` | A chat layout: bank and customer messages styled differently, a message box and "Send" | `#support-chat-box`; per-message ids; **no auto-scroll** |
| `stepup.html` | A focused confirmation card with a shield icon, the amount large, and "Approve" and "Cancel" buttons. **A normal page, not a modal** | The heading "Additional Confirmation Required"; all ids |
| `stepup_done.html` | The result, and a link back | `#stepup-return` |

---

## 5. Assets already in the repo

| Folder | What | Licence |
|---|---|---|
| `bank/app/static/img/` | 6 photos: sign-in panel, two banners, three products (about 630 KB in total) | Unsplash License. Photographers and source pages are in `img/CREDITS.md` |
| `bank/app/static/icons/` | 56 Phosphor icons, regular weight (SVG, `currentColor`) | MIT, `icons/LICENSE.txt` |
| `bank/app/static/fonts/` | IBM Plex Sans 400, 500, 600 and 700 (`.woff2`, official IBM files) | SIL OFL 1.1, `fonts/OFL-LICENSE.txt`. Use unmodified; don't subset |

All are recorded in `docs/decisions/licences.md`. Before adding any other asset, check its licence and add it there and to `CREDITS.md`. Never use images from real bank websites.

**Logo:** design a simple wordmark for "KYA Synthetic Bank" in Plex Sans 600, optionally with a small geometric monogram, in two colours at most, as inline SVG or CSS. No gradients, and nothing that resembles a real bank's mark.

---

## 6. How to work and how to check

**Work in small pull requests,** on a branch such as `step-bank-ui-upgrade`, and post before/after screenshots of each page at 1440 px and 390 px wide:
1. **Lock the contract first.** Add `bank/tests/test_ui_contract.py`, which renders every page through the test client, signed in where needed, and checks:
   - every id in section 2.2 exists;
   - every form's address, method and field names match section 2.3;
   - `data-traceable` sits on exactly the 8 fields in section 2.5;
   - the telemetry script is on every page;
   - `#account-balance` matches the plain-HTTP bot's regex.

   It must pass *before* any visual change and stay green afterwards.
2. **Tokens, fonts and the shell** (`base.html`, CSS variables, header, footer).
3. Sign-in, sign-up and sign-out.
4. Dashboard.
5. Payees, transfer and confirm.
6. Bills, shop, requests, support and step-up.
7. A responsive and accessibility pass.

**After each pull request:**
```powershell
python kya.py test                                                      # everything, including the contract test
$env:KYA_BROWSER_TESTS = "1"; python kya.py test actors/bots; Remove-Item Env:KYA_BROWSER_TESTS   # real browsers drive every flow
python kya.py lint
```
**Then watch the bots** on the new design, with the bank started using `$env:KYA_LOG_DIR = "$env:TEMP\kya-logs"` so practice logs stay out of `data/raw/`:
```powershell
.venv\Scripts\python -m actors.bots --framework playwright --task mule_forwarding --show --pause 1
.venv\Scripts\python -m actors.bots --framework selenium --task signup_farm --show --pause 1
```

**Manual checks:**
- keyboard only: sign in → transfer → confirm → sign out, with the focus always visible;
- 360 px wide, and 200 % browser zoom;
- JavaScript turned off: every flow still works (the plain-HTTP bot tests cover this too);
- the DevTools Network tab shows every request going to `127.0.0.1` only;
- a quick pass with a screen reader (NVDA on Windows): labels are read, and icons are silent.

---

## 7. Done when

- [ ] The rules on one screen all hold, and `test_ui_contract.py` enforces sections 2.2–2.5.
- [ ] `python kya.py test` and the browser tests pass, and lint is clean.
- [ ] The lead has approved the screenshots of every page at 1440 px and 390 px.
- [ ] Keyboard, zoom, no-JavaScript, offline and screen-reader checks done.
- [ ] Every asset is credited, and every licence is recorded.
- [ ] The design is frozen, and the freeze date is noted in `docs/CONTEXT.md`.

## 8. Decisions for the lead (before starting)

1. **Brand name.** Keep "KYA Synthetic Bank" with the "Sandbox" badge (recommended: honest, and no risk of matching a real bank), or pick another clearly fictional name.
2. **Indian number format** (`₹84,500.00`). Recommended, because it's what Indian banks show. Two test strings change (section 2.6).
3. **`autocomplete` attributes** (`username`, `current-password`, `new-password`). Recommended: it's correct HTML, and it serves the password-manager users in the fairness slice. It changes how autofill shows up in the logs, so decide before any data is recorded.
4. **The security notice on the dashboard.** Recommended: real banks show one. It may make volunteers a little more careful on the scam cards, just as it does at real banks.
5. **The freeze date:** before the first recorded session.
