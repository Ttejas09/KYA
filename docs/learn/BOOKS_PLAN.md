# KYA learning books: plan (Phase 2)

> **For the session that builds this:** follow the phases in order and stop where it says STOP. Research notes for every step are in `docs/learn/_research/` (32 files, one per step or topic, all following `_research/_TEMPLATE.md`). Problems found in the repo are in `_research/_ISSUES.md` (report only, never fix).

**Goal:** three printed books (A4 PDFs) that let the lead and teammates defend every part of Stages 0–2 to the judges and rebuild those stages from an empty folder without an AI assistant.

**Architecture:** each chapter is an HTML fragment written from its research note. Code excerpts and command outputs are never typed by hand: chapters carry markers, and the build fills them from the pinned commit and from recorded command captures, failing loudly if either has drifted. Paged.js lays the pages out in Playwright's Chromium, and Chromium prints the PDF with bookmarks.

**Tech stack:** HTML + CSS, Paged.js, Mermaid, matplotlib, Pygments, IBM Plex, Playwright (Python) + Chromium, pypdf; PyMuPDF only in the scratchpad, for page images.

**Spec:** the task as pasted in the chat on 2026-12-12. `docs/learn/BOOKS_PROMPT.md` is a longer variant (it adds transcript mining and a fourth "Debugging Book"); this plan follows the pasted version (see question Q4).

---

## Questions for the lead before "go"

| # | Question | My recommendation |
|---|---|---|
| Q1 | **Which commit do the books describe?** HEAD moved five times during research (`9901e55` → `36532bf`). `36532bf` closes 2.11 (decision record, B27, PLAN [x]) and commits the rerun `latency.json` (p95 5.07 ms). | Pin every book to **`36532bf`** unless you commit more before "go". I research 2.11 from its decision record (one more agent). The build reads every excerpt with `git show <pin>:<path>`, so later edits can't leak in, and re-pinning re-checks everything. |
| Q2 | **Writer agents.** Your cap is 10 agents per book. Research used 4 / 5 / 7 (Book 2 needs one more for 2.11, plus one fact-checker), which leaves 5 / 4 / 1 for writing. That's too few for ~45 chapters. | Allow up to 8 writer agents per book on top of the cap. Each gets the §2 rules word for word, its research notes and the component guide. The other option is to reuse the 16 researchers through messages; their contexts are already long. |
| Q3 | **Two commands on your safe list read never-open paths.** `kya.py service` loads `data/state/run_world.json` (with its `plan` and `cards`) through `jobs/state_seed/__init__.py:66-71`. `kya.py dataset check` reads `data/runs/*/runs/*/actor.out` (two fixed markers, nothing printed) through `simulation/dataset/sources.py:70-90`. One research agent ran `dataset check` once before this was noticed. | Leave the service out: real decisions come from the engine run on goldens with the golden store, which reads neither file. For `dataset check`, use that one recorded run's output (exit 0, "the dataset matches its split", counts only) and never run it again. Or drop it, if you'd rather. |
| Q4 | **The Debugging Book** (only in the saved `BOOKS_PROMPT.md`). | Out of scope for now. Do it after Books 0–2, as that file says. |
| Q5 | **Page budget.** At the midpoints of the research estimates the books come to about 160 / 170 / 280 pages (≈ 610). | Aim for the low end, ≈ 510 pages (150 + 140 + 220, summed from the chapter rows below). Keep each primer to 2 pages, and move the long reference tables (bank routes, the roster, the 31 features, the 95 codes) into compact appendices rather than chapter bodies. |

**Choices I made (say if you disagree):**
- the pilot chapter is **1.9, the gateway**, the richest one: a sequence diagram, a flowchart, code, tests, review bugs, decisions and judge Q&A;
- **1.2–1.6 is one chapter in five parts** (Teammate 1 built and merged them as one unit; five chapters would repeat the decisions and the review history), plus a separate chapter on the front end and its freeze;
- the **running story** is customer **C0101** with agent **A0007**, paying a ₹1,840 CityPower bill (G01 by hand, G02 through the agent); its twin is **C0102** with **A0008**, ₹4,750 inside a broad mandate, hijacked (G03). The bank's demo seed has the same ids, so the screenshots continue the story. They show the seed's invented names ("Aarav Mehta", "Priya Nair");
- terminal output is set as text from recorded captures, not screenshots, so it stays crisp and searchable;
- connectors: none. Everything is built locally.

---

## Global constraints (from the spec, one line each)

- Change nothing outside `docs/learn/`; add no project dependency; don't commit.
- Never open or run code that reads: `actors/attacks/cards/**`, `actors/attacks/SKIPPED.md`, `actors/attacks/sealed/**`, any `sealed.zip`, `C:\kya-redteam*`, `data/runs/**`, `data/plans/**`, `data/state/run_world.json`, a run folder's `job.json` / `bank_seed.json` / `edits.json`.
- Never run `kya.py` plan, run, merge, attacks, human, smoke-test, golden, world write, registry write, paysim fetch, dataset build, dataset generate, train, latency; never run an LLM agent. **Added by this plan:** service (Q3); dataset check, unless Q3 says otherwise.
- Attacks are explained only from BRIEF.md, attack-authorship.md, attacker-site.md, the goldens, the catalogue and counts the docs already state.
- Nothing is computed on the test split; no test metric exists yet, and the books say so.
- No .env, salt, API key or key material; no volunteer details; no real names, emails or phone numbers.
- Every number has a source (path:line, JSON key, or a capture run this session); otherwise "not computed". Count from source files.
- Code excerpts come from the pinned commit, at most ~25 lines, with path:line, trimmed only with a marked "…". Toy examples are labelled "Toy example (not our code)" and actually run.
- Every command shown exists; safe ones are run and their real output shown.
- Status is stated honestly: 2.12 not started (p_fraud = 0.5), 2.13 in progress, 2.11 per Q1.
- Each decision is labelled: "the design says" (page) / "we decided" (decisions file) / "the lead chose" (CONTEXT §3), with options, choice, reason, and what another option would have broken.
- Bank and service only on free ports, `KYA_LOG_DIR` in the scratchpad, never the attacker site; stop only what we started.

## Review focus (what is most likely to go wrong)

1. **Code moved after research** (it already did three times): an excerpt marker's anchor no longer matches its line. The build fails and names the marker. The fix is to re-read the note, re-anchor, and re-pin.
2. **A stale number copied from a doc instead of the source** (CONTEXT's 93 codes, 17 event types, 4.44 ms; MODEL_CARD's 0.572; see `_ISSUES.md` §C). Writers count from source files, and the fact-checkers check every number against its cited file.
3. **Print layout:** a diagram or table split across pages, a heading stranded at a page bottom, code running off the page. Handled by CSS break rules (`break-inside: avoid`, `break-after: avoid` on headings, max code width of 92 columns) and by looking at a PNG of every page.
4. **Leaks:** a forbidden path's content, a salt or key, the consent form's real first names, a per-session or test-split number. An automated scan runs on the built HTML before printing (it reads the names to look for from the consent form at run time and never prints them). The fact-checkers check too.
5. **Fonts:** IBM Plex in the repo has no italics, and Plex Mono has only Regular. Set `font-synthesis: none` and use Medium weight for emphasis; check with pypdf that only Plex fonts are embedded.

---

## Look and feel (one system for all three books)

**The idea:** the books look like the bank's own printed documents. The same jade, brass and IBM Plex that the KYA Synthetic Bank uses (`bank/app/static/styles.css:33-54`) go on a cool white page (the bank's `--canvas`, not cream). The one bold element is the chapter opener: a full-width jade-900 band with a fine brass guilloché line, echoing the bank's engraved account panel. Everything else stays quiet.

**Colour means a lane or an action, and nothing else.**

| Role | Colour | Also shown by |
|---|---|---|
| actor lane | blue `#257de0` | the word "actor" in a pill |
| authenticity lane | plum `#7b3fa0` | the word "authenticity" |
| authority lane | brass `#b8860b` | the word "authority" |
| allegiance lane | raspberry `#c2185b` | the word "allegiance" |
| context lane | teal `#00a888` | the word "context" |
| bank, simulation, everything else | slate `#6A7A73` (bank `--ink-subtle`) | — |
| allow / step_up / hold / block | `#2a8c6a` / `#e8a33d` / `#c25418` / `#8f2412` (an escalation: green, then a warm ramp getting darker) | an icon (✓ ↑ ‖ ✕) and the word, always; the amber pill carries dark text |

The five lane colours were checked with the dataviz skill's validator in all-pairs mode (every lane appears beside every other in diagrams): the worst colour-blind ΔE is 11.0 (target ≥ 8), the worst normal-vision ΔE is 17.6 (floor ≥ 15), and every colour has at least 3:1 contrast on white. Command and output: `scratchpad/palette/search2.mjs`.

The action colours were checked the same way. My first pick, the bank's status inks plus a hold orange, **failed**: hold and block were 2.1 apart for deutan readers and 7.2 apart for everyone. The set above passes all pairs (colour-blind ΔE 10.1, normal vision 15.1). Only step_up's amber is under 3:1 on white (2.16), and that's acceptable only because every action always carries its word and icon.

**Type:** body text in IBM Plex Sans 10.5 pt on a 15.5 pt line, measure ≤ 72 characters. Headings in Plex Serif Medium (chapter 26 pt, section 15 pt, subsection 12 pt). Code in Plex Mono 8.6 pt. Captions and source lines in Plex Sans 8.5 pt, ink-muted. Sentence case everywhere, no all-caps labels, no italics.

**Page:** A4, margins 20 mm top, 22 mm bottom, 20 mm inner, 18 mm outer. The running head carries the book's title (left) and the chapter (right); page numbers sit on the outer edge of the foot. Each chapter starts on a right-hand page with the jade band, the step id, its title, its status pill ([x] / [~] / [ ] / pulled forward), who built it, and a stage map: a strip of the stage's steps with this one filled.

**Boxes** (neutral colours, each told apart by a fixed line icon, a title and a border style, so colour stays free for lanes):

| Box | Icon | Border |
|---|---|---|
| In plain words | speech mark | jade-50 fill, no border |
| Picture it | eye | none, around a figure |
| Toy example | puzzle piece | dashed slate border, with a "Toy example (not our code)" stamp |
| Real example from our repo | folder | solid jade-700 left rule |
| Why this and not that? | forked arrow | solid ink left rule |
| Decision record | gavel | ruled table: question / kind / options / choice / who / why / what breaks / B ids / file |
| Try it | terminal prompt | dark ink-900 block, Plex Mono, with "command · commit · date" header |
| What went wrong | crack | danger-50 fill with a danger-700 rule (a state, not a lane) |
| Judge asks | microphone | Q in Serif Medium, A in Sans |
| Check yourself | check-circle | numbered questions; answers at the chapter's end |

**Diagrams:** Mermaid. The "classic" look is for precise flows: sequence diagrams, verdict orders, pipelines. The "handDrawn" look is for concept sketches in primers (flowcharts and state diagrams only, where Mermaid supports it). One shared Mermaid theme sets Plex fonts and the colours above. Each `.mmd` file sits next to its `.svg`.

**Charts:** matplotlib, SVG with live text (`svg.fonttype: none`, so Chromium sets the labels in Plex), recessive grid, direct labels, no dual axes. Each chart has a source line under it. These are print charts, so instead of hover each one gets direct labels and, where values matter, a small table under it.

---

## Tool chain (all local and free; licences go into `docs/learn/README.md`)

| Tool | Licence | Where from | Used for |
|---|---|---|---|
| Playwright (Python) 1.65.3 + Chromium 1255 | Apache-2.0 / BSD-3 | already in `.venv` and `%LOCALAPPDATA%\ms-playwright` | printing PDFs (`page.pdf(outline=True, tagged=True, prefer_css_page_size=True)`, both checked available), rendering Mermaid, screenshots |
| Paged.js (`pagedjs`) | MIT | `npm install` once in `docs/learn/_tools/`; `dist/paged.polyfill.js` copied to `_tools/vendor/` | pages, running heads, page numbers, contents with page numbers, footnotes, chapter breaks |
| Mermaid (`mermaid`) | MIT | same; `dist/mermaid.min.js` copied to `_tools/vendor/` | diagrams, rendered to SVG in Chromium ahead of time |
| matplotlib 3.11.2 | PSF-based (matplotlib licence) | `.venv` | charts |
| Pygments 2.21.0 | BSD-2 | `.venv` | code highlighting |
| pypdf 6.16.2 | BSD-3 | `.venv` | page counts, embedded fonts, bookmark checks |
| IBM Plex Sans / Serif / Mono | OFL-1.1 | `bank/app/static/fonts/` (copied into `_tools/fonts/` with `OFL-LICENSE.txt`) | all text |
| PyMuPDF | AGPL-3.0 | `pip install --target <scratchpad>/pylib pymupdf`, never in `docs/learn` | page images for the visual check |
| Node 22.12 / npm 10.9 | MIT | installed | the one-time `npm install` only; the build itself is offline (it reads `vendor/`) |

The npm install is the only network step. Exact versions go into `_tools/package-lock.json` and the README.

## File structure

```
docs/learn/
├── README.md                     how to rebuild the books; every tool and its licence
├── BOOKS_PLAN.md                 this plan
├── KYA-Book-0-Contracts.pdf
├── KYA-Book-1-Foundations.pdf
├── KYA-Book-2-Minimum-version.pdf
├── _research/                    the fact notes (kept as the books' source trail)
├── _captures/<name>.txt          recorded command runs: command, commit, clean?, date, output
├── _tools/
│   ├── build.py                  one command: diagrams → charts → assemble → paginate → PDF → checks
│   ├── capture.py                runs only allow-listed safe commands and the screenshot session
│   ├── capture_scripts/          small read-only scripts that call our own functions (worked maths, demos)
│   ├── checks.py                 leak scan, fonts, bookmarks, page counts, unresolved markers
│   ├── components.md             the writers' guide: every box, marker and diagram convention
│   ├── shared/book.css, shared/icons/*.svg, shared/mermaid-theme.json, shared/chart_style.py
│   ├── fonts/                    IBM Plex + OFL licence
│   ├── vendor/paged.polyfill.js, vendor/mermaid.min.js
│   ├── package.json, package-lock.json, .gitignore (node_modules/, build/)
│   └── pin.txt                   the commit the books describe
└── book-0/ book-1/ book-2/
    ├── book.toml                 order of parts and chapters, title, colour of its stage
    ├── chapters/<id>.html        one per chapter, front and back matter included
    ├── diagrams/<id>-<n>.mmd + .svg
    ├── charts/<id>-<n>.py + .svg
    └── screenshots/*.png         Book 1 bank pages; Book 2 a few
```

**Markers that keep the books true by construction:**
- `<pre data-excerpt="bank/gateway/gateway.py:136-160" data-anchor="def check_agent_request(">` (at `b1a2f6e` the function starts on line 136): the build reads the lines with `git show <pin>:<path>`. It fails if the first line doesn't start with the anchor or if the range exceeds 25 lines, then highlights the code and writes the caption "bank/gateway/gateway.py:136–160 at <pin>". An excerpt trimmed with "…" lists its ranges: `data-excerpt="path:10-14,22-30"`.
- `<pre data-capture="mandate-check-example">`: the build inserts `_captures/mandate-check-example.txt` with its header line (command, commit, date). It fails if the capture's commit isn't the pin and the files the command reads differ between the two commits.
- `<figure data-diagram="1.9-2">` and `<figure data-chart="2.8-1">`: inserted from the SVG. The build fails if the SVG is missing or older than its source.
- `<span data-source="results/actor_a/metrics.json#leave_one_framework_out.browser-use.recall">0.02</span>`: in strict mode the build checks the value against the file at the pin; failures are listed.

---

## Book 0: Contracts (Stage 0, steps 0.1–0.12) — about 150 pages at the low end (30 front + 100 chapters + 20 back)

**Front matter** (≈ 30 pp): cover · how to read this book (the boxes, colours, the three kinds of decision, the running story) · contents · what you'll be able to do · **KYA on one page** (problem brief p.4–6, five output fields, five lanes, judging weights brief p.11, where Stage 0 fits) · **the running story** · primers:

| Primer | Picture | Toy example (runs) |
|---|---|---|
| Contracts and JSON Schema | a form both sides fill in (hand-drawn) | `jsonschema` checks a 3-field event, good and bad |
| TOML | a catalogue card | `tomllib` reads two codes |
| Canonical JSON (RFC 8785): why signed bytes must be exact | same data, two spellings, two hashes | two `json.dumps` spellings → different SHA-256; canonical → one |
| Log-odds: every 5 points doubles the odds | chart: trust score against p (real, from `common/decision_math.py`) | real output of our function at p = 0.5, 0.93, 0.07, 0.2, 0.01 (captured by R0-C) |
| Expected cost and the action matrix | chart: cost of each action against amount at p = 0.5, crossovers ₹28.57 / ₹650 / ₹3,500 | real output of `decision_math` |
| Point-in-time data and leakage | timeline: a feature that peeks at the future | a 10-line "profile" computed with and without later rows |
| Golden tests | script → files → test compares | a two-file golden with a freshness check |
| Git and branches | Mermaid gitGraph: main + `step-…` branch + merge | — |
| Virtual environments and pip extras | a box inside a box | `py -V:3.13 -m venv` and `pip install -e .[dev]` as text |
| pytest and ruff | test → pass/fail | a 6-line test file and its output |
| Python 3.13 pin; `kya.py` instead of make | — | `python kya.py --help` (capture) |

**Chapters** (each with sections a–m in the spec's order; D = diagram, C = chart, T = "Try it" capture):

| Ch | Title | Diagrams, charts, captures | Pages |
|---|---|---|---|
| 0.1 | Repo skeleton and tooling | D repo tree coloured by area · D import-boundary graph (11 areas, edges from the test's `ALLOWED`) · D `kya.py` dispatch · T `kya.py --help`, `kya.py test -k import_boundaries` | 7 |
| 0.2 | Events: base and extended | D annotated G02 `transaction` event (field → tier → lane that reads it) · D schema `$defs` tree · D a value's journey, browser → log → scorer · D `to_base()` before/after (15 → 9 events) · D arrival-order sequence · T `validate` G02, and `--base` (20 problems) | 9 |
| 0.3 | The mandate and its signed bytes | D annotated example mandate (p.11 groups) · D signing flow → 86-char signature · D genuine vs tampered (both well formed, one verifies) · D validity timeline in India time · T `validate --mandate`, `mandate check` (good and tampered copy), the 668 signed bytes | 8 |
| 0.4 | The agent card | D thumbprint flow → 43-char `kid` · D "one key everywhere" (card, mandate, `agent_identity`) · D card life state · T `validate --card`, the RFC 8037 thumbprint computed | 5 |
| 0.5 | Labels | D "what class is this session?" (mixed-session rule, p.6) · D "is it fraud?" (the customer's intent) · D S-000004 timeline · D the 5 × 6 × 4 attack grid (120 cells, held-out styles shaded; from BRIEF.md and LABELS.md only) · D a label's life · T `validate --label` | 7 |
| 0.6 | Evidence items and the decision | D pipeline with "fusion not built: p = 0.5" · D annotated decision example · D trust-score number line (odds marked) · C decision map (amount × p, coloured by action; design p.28) · T worked `decision_math`, `validate --decision` | 9 |
| 0.7 | The state-store spec | D point-in-time timeline with a refused view · D `/score` → `/observe` sequence · D the 12 items in three bands · D one replay queue | 7 |
| 0.8 | The reason-code catalogue | D annotated TOML entry → the check that reads each key · D catalogue tree (95 codes by lane and direction, counted from source) · D finding → evidence item → audit · D design p.14–16 rows ↔ codes ↔ 20 floors (3 ours) | 6 |
| 0.9 | Golden sessions | the 11-golden table · D how a golden is built and kept fresh · D G03 timeline (+5.9 s flagged note → +26.5 s payment) · D 11 goldens × 5 lanes matrix · D G03 vs G07 · T `validate` on all 11 logs and labels | 9 |
| 0.10 | Decisions and assumptions | D claim → status → evidence ladder · D the B table growing step by step | 4 |
| 0.11 | Licences, exposure and prevalence | D where ₹93,629 comes from · D sign-up decision bar (p bands) · T the arithmetic, run | 6 |
| 0.12 | Consent form and task cards | D 10 cards → 9 flows · D where each payee comes from × legitimate/scam · D run sheet → label (with `payment_outcome` crossed out) · D the consent form's structure (no names) | 5 |
| — | The 12 invariants and their guards | D rule → guard test matrix (gaps shown) · D "ML can only tighten": strictest of four | 5 |
| — | Preview: how attacks work | D which lane catches which typology (from the goldens) → Book 2 | 3 |

**Back matter** (≈ 20 pp): rebuild Stage 0 from zero (Windows: `py -V:3.13`, `.venv`, `pip install -e .[dev]`, `python kya.py setup`, then the build order with the first tests to write) · command cheat sheet · decision index · glossary · known limits and honest gaps · file index.

## Book 1: Foundations (Stage 1, steps 1.1–1.12) — about 140 pages at the low end (28 front + 94 chapters + 20 back)

**Front matter** (≈ 28 pp): cover · how to read · contents · outcomes · KYA on one page (Stage 1) · the running story so far · primers:

| Primer | Picture | Toy example |
|---|---|---|
| Public-key cryptography and Ed25519 | padlock and seal (hand-drawn) | `cryptography`: sign, verify, tamper one byte |
| Why small-order keys are dangerous | C: how often a weak key's trivial signature was accepted, the library alone vs our code (64/37/11/8/3 of 64 vs 0; R1-A's run, recaptured) | — |
| JWK and RFC 7638 thumbprints | key → JSON → hash | compute A0007's thumbprint (real) |
| HTTP message signatures (RFC 9421) and Web Bot Auth | the 6-line signature base, annotated | one real base built by our code with the RFC 8037 test key |
| HMAC, and why device ids are hashed with a salt | same input, two salts | `hmac.new` on a made-up id |
| FastAPI, uvicorn and Jinja2 | request → route → template | a 12-line app (runs) |
| Cookies and visits | browser jar, two cookies | — |
| Browser telemetry | what `telemetry.js` records and never records | — |
| UPI, IMPS, NEFT and BBPS in plain words | four rails | — (definitions only from the sources `rupees.py` cites; web quotes re-checked word for word or dropped) |
| Synthetic data and PaySim | real shapes → invented people | — |
| What a baseline is, and why it is frozen | a ruler fixed before the race | — |

**Chapters:**

| Ch | Title | Diagrams, charts, captures, screenshots | Pages |
|---|---|---|---|
| 1.1 | Shared crypto and payee ids | D signing → gateway → `agent_identity` sequence · D annotated signature base · D `verify_request` outcome order · D the 8 small-order points and their 5 y values · D payee-id funnel · D 14 commits in 46 minutes · T normalisation demo, signature-base demo, `test -k ed25519` | 14 |
| 1.2–1.6 | The mock bank (five parts: flows, added flows, rails, telemetry, logging) | **Screenshots** at 1440 and 390 px of `/login` (and a failed login), `/signup`, `/` (with the account panel close-up), `/payees` (and after adding), `/transfer`, `/transfer/confirm`, `/bills` (CityPower 900112233), `/shop`, `/requests`, `/support`, the step-up page and its done page, `/logout` · D one payment's sequence (0.5 s scorer timeout → step-up) · D a visit's life (state) · D the payment decision · D the layered privacy gate · D one `input_change` as sent vs as written (from a **real log of our private bank**) | 22 |
| — | The front end and its freeze | D the 30 colour tokens · D "what a restyle may touch" (look / dials / logic) · D the 9–10 Dec timeline | 6 |
| 1.7 | Keys and mandate issuance | D issuance → agent → egress → bank sequence · D `KYA-Mandate` header decoding tree (six refusals) · D annotated issued mandate · D device labels · T `mandate issue` (with the "At risk" line) and `mandate check` | 8 |
| 1.8 | The agent registry, read as of a moment | D one card's life read at three moments (A0011) · D who loads the seed file · D the two indexes · T `registry list`, `registry check` | 6 |
| 1.9 | **Gateway signature verification (pilot)** | D agent → signing proxy → gateway → bank → scorer sequence (code anchors) · D the verdict order flowchart (absent → malformed → unknown_key → bad_signature → revoked_key → expired → replayed_nonce → verified) · D annotated `Signature-Input` · D the nonce memory's clock · T the gateway tests (73 pass) and a **real private-bank log** showing `agent_identity` before the payment's events (one request signed with the public RFC 8037 test key by our own `sign_agent_request`; no agent, no model) | 14 |
| 1.10 | The attacker site | D arm → address → instruction → link → prefill sequence · D a POST from another site (403, logged in the visit or nowhere) · D "what could tell attack from twin" and what blocks each · D cookies and hosts · screenshot: `/transfer` opened from a link with its fields filled (private bank only; the site is never started) | 8 |
| 1.11 | The rule-based baseline | D one decision · C 11 goldens: baseline vs expected (right / too strict / too lenient) · D written → pinned → re-pinned → closed, before any data · D the baseline ladder (design p.27) · T `kya.py baseline` on all 11 goldens | 6 |
| 1.12 | The synthetic world | D PaySim → profile → world → pin · C PaySim's TRANSFER percentiles (where the 41% mean error came from) · C the five rupee averages and their sources · C hour-of-day counts · D fleet registrations and revocations on the timeline · D one session's open/end times · D world files → store items · T `world check` | 10 |

**Back matter** (≈ 20 pp): rebuild Stage 1 from zero (adds the `actors` extra, `playwright install chromium`) · cheat sheet · decision index · glossary · known limits · file index.

## Book 2: Minimum version (Stage 2 + 3.12, 3.17, 3.20 pulled forward) — about 220 pages at the low end (40 front + 158 chapters + 22 back)

**Front matter** (≈ 40 pp): cover · how to read · contents · outcomes · KYA on one page (Stage 2) · the running story so far · primers (2 pages each): processes and orchestration · simulated clocks · how bots drive a browser (Selenium / Playwright / plain HTTP; naive vs stealth) · how LLM agents read a page (page code, accessibility tree, screenshots) · MCP · prompt injection · mandates as AP2-style delegation · the state store and its journal · features from events · gradient boosting and LightGBM · grouped and leave-one-framework-out cross-validation · calibration and temperature · property tests with Hypothesis · p50 and p95 latency · train / validation / test, and why a split is frozen · realism AUC for a generator · shortcut checks.

**Chapters:**

| Ch | Title | Diagrams, charts, captures | Pages |
|---|---|---|---|
| 2.1 | The orchestrator and label writer | D world → seed → run → logs + labels → outbox → merge → splits · D the windows (train 36 d / validation 12 d / test 13 d; held-out runs pinned to test) · D one run's sequence · D how a label decides fraud (`payment_outcome` removed at the root) · D a customer's state carried across runs · D annotated bank-seed example · T `validate --bank-seed` on the example seed | 13 |
| 2.2 | Volunteer sessions | D `kya.py human` flow (described from code; never run) · D grouping by shared customer (aggregates only) · D annotated human label (made-up id) | 5 |
| 2.3 | Scripted bots | D the bot CLI · D three bots × what the bank sees · D naive vs stealth `client` objects · D the Selenium login race · C bot sessions by split (SPLITS.json) · T the httpx bot against our private bank (real log excerpt) | 8 |
| 2.4 | LLM agents | D the agent run's parts (job → egress proxy ↔ Chromium ↔ mimicry relay ↔ framework) · D one request through the signing proxy · D what each reading mode's model sees (real accessibility snapshot of our bank's login page) · D the 11 Dec timeline (Ollama → Haiku → reply-format fix → operator v2 → screenshot runs stopped) · D mimicry levels 0–3 · C agent sessions by mode and split | 14 |
| 2.5 | The attack library by a blind author | D two locked rooms (only ids, codes and counts cross) · D the eight-run loop · D the 35 doors of lock test 2 · C cards by source (attack-authorship.md:65) · D card skeleton from BRIEF.md's own example · no card content anywhere | 8 |
| 2.6 | Engine runtime, state store and service | D the point-in-time store · D `/score` sequence with its five answers · D input bounding (30,000 → 3,000 + server events) · D strictest of four · D engine file map · T store tests (the service itself is not run, Q3) | 14 |
| 2.7 | Actor features | D log → six base types → five groups → 31 values · D a person's gaps vs a script's · D the 31 features as a tree · D identity fields struck out · T `test -k identity` | 8 |
| 2.8 | Actor model A | D training flow · D scoring path and the degraded branch · C the 24 settings (CV loss × left-out recall, 0.02 band) · C left-out-framework recall (browser-use 0.02) · C validation confusion matrix · T `test -k actor_model` on the goldens | 12 |
| 2.9 | Authority lane and mandate counters | D the authority checks in order, each with its code and floor · D one counter's states (counted at decision, corrected at observe, never twice) · D genuine vs forged mandate → two `mandate_key`s · D p.15–16 rows ↔ 14 floored codes | 9 |
| 2.10 | The authority proof | D one Hypothesis case · D 14 codes ↔ the test proving each · T `test -k authority_proof --hypothesis-show-statistics` | 5 |
| 2.11 | Authenticity lane checks | from its own research note after Q1: D p.14 rows → codes · D "the visit's worst check speaks for its payments" | 7 |
| 2.12 | Evidence ledger and fusion — **not started** | what it will do; why p = 0.5 holds G01 and G02 today; C cost vs amount at p = 0.5 | 3 |
| 2.13 | Decision layer — **in progress** | D status map: each design p.12–21 box marked built / partly built / not built | 3 |
| 2.14 | The latency harness | C p.21 rows: p95 vs target · C total time vs log length · C padded G04 (three runs) · D the input bound · numbers from `latency.json` at the pin (at `36532bf` the run after 2.11; its commit message gives p95 5.07 ms), with the older runs (4.44 ms, 1.99 ms) shown as history, each with its commit | 6 |
| 2.15 | Dataset v1 and the frozen split | D build stages · C funnel 545 → 515 → 300/78/137 (+633 copies → 1,148) · D windows with the volunteers' 11 Dec visits · D grouping people by customer (union-find) · D annotated manifest row · T `dataset check` (Q3) | 10 |
| 3.12 | Principal profile (pulled forward) | C G07's 24-hour ring (5 sessions an hour 09–20; payment 02:15) · D `unusual_hour` flow · D `NEW_AGENT_FOR_CUSTOMER` vs `AGENT_NEW` | 3 |
| 3.17 | Blast radius (pulled forward) | C G03's two ceilings (₹30,000 vs ₹7,80,000) · D its window · D bound vs broad mandate | 4 |
| 3.20 | The fitted generator (pulled forward) | D a copy's "room" before its parent · D one gap stretched (30 ms fixed + actor share) · D pace leaning ¼ (bots 1/10) toward a sibling · D the realism check · C realism AUC per class vs 0.60 · C the 13 variants tried (dataset-v1.md:146–160) | 7 |
| — | **How attacks work and how the defence catches them** | one section per typology: G03 hijack inside a broad mandate (showpiece), G04 outside the mandate, G05 APP scam on a person, G06 APP scam on an agent in the customer's browser, G07 stolen mandate, G08 credential stuffing, G09 mule forwarding, G10 sign-up farm, G11 scraping, overreach (recorded, not fraud); G01/G02 as the legitimate contrast. Each: D sequence · the traces in the log (event ids) · lane and codes · action range · what isn't built yet. Plus D "which lane catches what" and a table: golden → expected → engine today → baseline | 14 |
| — | **How did it perform** | everything measured (dataset, realism, shortcuts, model A on validation and left-out frameworks, latency), each with its source · "not computed yet": everything on the test split, fusion, novelty, cost per 1,000 sessions, the p.27 metrics (PLAN 4.5 / 4.6) | 5 |

**Back matter** (≈ 22 pp): rebuild Stage 2 from zero (adds the `agents` extra, the Node packages in `actors/agents/node/`, Ollama on `D:`, the variable names from `.env.example` plus `ANTHROPIC_API_KEY`, which `.env.example` lacks) · cheat sheet · decision index · glossary · known limits · file index.

## Charts and their data (every one read at the pin; none drawn from memory)

| Chart | Book · chapter | Data |
|---|---|---|
| Trust score against p | 0 · primer | `common/decision_math.py`, a recorded run of our own function (a capture) |
| Cost of each action against amount at p = 0.5 (₹28.57 / ₹650 / ₹3,500) | 0 · primer, 2.12 | same, a capture |
| Decision map, amount × p | 0 · 0.6 | same, a capture |
| Small-order keys: trivial signature accepted, library alone vs our code | 1 · primer | a capture of R1-A's demo script (copied to `_tools/capture_scripts/`), run against the installed `cryptography` and `common/ed25519.py` |
| Baseline vs expected on the 11 goldens | 1 · 1.11 | a capture of `kya.py baseline` on the golden logs + each `expected.json` |
| PaySim TRANSFER percentiles; hour-of-day counts | 1 · 1.12 | `simulation/principals/paysim_profile.json` |
| The five rupee averages per payment kind | 1 · 1.12 | `simulation/principals/rupees.py` (value ÷ count, as written there) |
| Bot sessions by split; agent sessions by mode and split | 2 · 2.3, 2.4 | `data/splits/SPLITS.json` (counts only, which the file already states) |
| The 24 settings; left-out-framework recall; validation confusion matrix | 2 · 2.8 | `results/actor_a/metrics.json` (`grid`, `leave_one_framework_out.*.recall`, `confusion_matrix`) |
| p.21 rows p95 vs target; time vs log length; padded G04 | 2 · 2.14 | `results/latency/latency.json` at the pin (`steps`, `by_length`, `padded`) |
| Funnel 545 → 1,148 | 2 · 2.15 | `data/splits/SPLITS.json` (`counts`, `generated`) and `data/DATASET_CARD.md` |
| G07's 24-hour ring | 2 · 3.12 | the golden store facts for G07 (`contracts/golden/G07_*/expected.json` `store_facts`) |
| G03's two blast-radius ceilings | 2 · 3.17 | `common/blast_radius.py` on G03's mandate, a capture |
| Realism AUC per class vs 0.60; the 13 variants tried | 2 · 3.20 | `results/realism/*.json` (`auc_by_class`); `docs/decisions/dataset-v1.md:146-160` (a written table, cited as such) |

Charts of our own functions' outputs are marked "computed by our code at <pin>", so no reader mistakes them for measured data.

---

## Tasks

### Task 0: Close the research (after Q1)
- [ ] One research agent writes `_research/2.11.md` from `docs/decisions/authenticity-lane.md`, B27, LEARNING_LOG and the 2.11 commits, at the pin.
- [ ] Write the pin into `_tools/pin.txt`. List every note whose line numbers came from an older HEAD; writers re-anchor from the pin, never from the note.

### Task 1: Tool chain and the empty book
**Files:** `_tools/package.json`, `vendor/*`, `fonts/*`, `shared/book.css`, `shared/icons/*.svg`, `shared/mermaid-theme.json`, `shared/chart_style.py`, `build.py`, `capture.py`, `checks.py`, `components.md`, `README.md`.
- [ ] `npm install pagedjs mermaid` in `_tools/`, then copy the two dist files to `vendor/`. Record the versions.
- [ ] `build.py --book test` turns one chapter containing every component (all 10 boxes, one excerpt marker, one capture, one Mermaid diagram in each look, one chart) into a PDF.
- [ ] Check with pypdf: the bookmarks exist, only Plex fonts are embedded, and the page count is as expected. Render the PNGs with PyMuPDF and look at each page.
- [ ] Check that the build fails as designed: a wrong anchor, a stale capture and a missing SVG each stop it with a clear message.

### Task 2: Pilot chapter 1.9 — then STOP
- [ ] Captures: the gateway tests at the pin; a private bank on a checked-free port with `KYA_LOG_DIR` in the scratchpad; one request signed with our own `sign_agent_request` and the public RFC 8037 test key; save the log excerpt; stop the bank by its PID.
- [ ] Write `book-1/chapters/1.9.html`: sections a–m, the two main diagrams, 3 excerpts, the decision records, the review bugs, judge asks and the quiz.
- [ ] Build it, render PNGs of every page, and show them to you, with the token cost of the pilot so the full run can be estimated from a real number. **STOP for your OK on the style.**

### Task 3: Write the books (after the OK)
- [ ] Freeze `components.md` from the pilot.
- [ ] Writer agents (per Q2), each with §2 word for word, the research notes of its chapters, `components.md` and the pin. Every writer counts from sources, writes markers instead of code or output, and lists anything it couldn't source.
- [ ] I write the front and back matter, the primers' toy examples (each one run), the running story and the glossary.
- [ ] Captures and screenshots in one controlled session (Book 1 bank pages, the httpx bot log, the accessibility snapshot).

### Task 4: Build and verify
- [ ] `build.py` builds all three books, offline, with no unresolved markers.
- [ ] One independent fact-checker per book gets the built text and the repo, not the research notes. It checks every number, path, command, excerpt and decision label. Everything it finds gets fixed.
- [ ] `checks.py` leak scan: forbidden-path names and content patterns, salt or key shapes, emails, the consent form's names (read at run time, never printed), test-split metric words, per-session ids beyond the goldens and examples.
- [ ] Visual check: a PNG of every page, each one looked at (no clipping, no runaway code, no stranded headings, readable at 100%); fonts embedded; a bookmark for every chapter.
- [ ] Report: the three paths and page counts; the "not computed" list; `_ISSUES.md`.

## Self-review against the spec

- **Coverage:** every "must cover" bullet in spec §5 maps to a row above: Book 0's nine bullets map to 0.1–0.12, the invariants and the preview; Book 1's nine to 1.1–1.12; Book 2's thirteen bullets, the attacks chapter and "how did it perform" are all there. Spec §4's diagram kinds are all used: the pipeline in 0.6 and KYA-on-one-page; sequences in 1.9, 2.4 and the attacks chapter; "strictest of four" in the invariants chapter and 2.6; the timelines in 0.7 and 2.1; the data flow in 2.1; the repo tree with arrows in 0.1; state machines in 1.2–1.6 and 2.9; screenshots in 1.2–1.6; annotated JSON in 0.2, 0.3 and 0.6. The four required charts are in 2.14, 3.20, 2.8 and 2.15.
- **Gaps I know of:** the design's p.30 gate diagram didn't extract as text, so the gates are taken from PLAN only. Plain-word definitions of UPI, IMPS, NEFT and BBPS will be used only if they can be quoted word for word from the official source. A real G02 bank log doesn't exist (the goldens are scripted), so the running story says which parts are scripted and which are real bank logs.
- **Cost:** research used 4,279,997 subagent tokens (the sum of the 16 agents' reported usage). The pilot will give a measured cost per page before Task 3 starts.
