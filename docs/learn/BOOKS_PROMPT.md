# Task: the KYA learning books (Stages 0, 1 and 2) and the Debugging Book

You are working in D:\KYA, the KYA ("Know Your Agent") repo for Problem 2 of the Perfios x Techfest IIT Bombay hackathon. Make four visual, beginner-friendly PDF books:

- Book 0: Stage 0, Contracts (steps 0.1–0.12)
- Book 1: Stage 1, Foundations (1.1–1.12)
- Book 2: Stage 2, Minimum version (2.1–2.15), plus the Stage 3 steps already done because Stage 2 depends on them (3.12, 3.17, 3.20), marked "pulled forward"
- The Debugging Book: every bug, incident and investigation in the project, with the real commands used to find and fix each one. **Build it only after Books 0–2 are finished and checked.**

Readers: the lead and teammates. They know basic Python (functions, lists, dicts, if/for) and nothing about web servers, cryptography, signatures, machine learning, testing, debugging tools or data leakage. The books have two goals:
1. Presentation prep: readers can explain and defend every part to the judges at the finals (15–18 Dec 2026).
2. Rebuild: after reading, someone could rebuild Stages 0–2 from an empty folder without an AI assistant. They should know every decision to make and why, which library to use and how to install and import it, every command that was run (building, checking and debugging), how every number was measured, which tests to write, and what went wrong last time and how it was found.

This is a documentation task only. Plan first, show me the plan, and wait for my "go" (AGENTS.md §3). Don't edit this prompt file.

## 1. Read first (sources of truth)

Read in this order: CLAUDE.md, AGENTS.md, docs/CONTEXT.md, docs/PLAN.md, docs/LEARNING_LOG.md, docs/decisions/README.md and every file in docs/decisions/ (including assumptions.md), then contracts/ (the .md files, CHANGELOG.md, the schemas, reason_codes.toml, golden/README.md, and each golden's log, label and expected files). Then read every area's AGENTS.md, pyproject.toml, kya.py and data/DATASET_CARD.md. Read data/splits/SPLITS.json and SHORTCUTS.json for counts only. Then models/README.md and the actor_a model card, results/*/*.json, the existing explainers docs/guides/how-the-attacker-was-made.html and docs/datasets/paysim.html (reuse and link them, don't redo them), and docs/guides/RUN_AGENTS_LOCALLY.md.

The brief and the design are PDFs and pdftoppm is missing. Extract their text with pypdf (already in .venv) and cite pages ("design p.14", "brief p.5").

Use git history for each step: git log --oneline, git log --format="%h %ad %s" --date=iso, and git show --stat <commit>. CONTEXT §8 maps commits to steps. Run git only inside D:\KYA, never from D:\ (the whole drive is a stray repo).

## 1b. The session transcripts: the record of every command

Every command Claude Code ran while building this project is in its session transcripts. They are the source for every "Commands we actually ran" section and for the whole Debugging Book.

- **Where they are:** C:\Users\<you>\.claude\projects\d--KYA\*.jsonl, one file per session. There are 15 sessions, about 193 MB, from 9 Dec 2026 12:07 IST to 12 Dec. Each session may also have `<session>\subagents\*.jsonl` (subagent work, including every independent review) and `<session>\tool-results\` (long outputs saved to files).
- **Times:** transcript timestamps are UTC. Commit times are IST (UTC+5:30). Convert before matching them.
- **Coverage gaps:**
  - The transcripts cover only this laptop. Teammate 1 built the bank (1.2–1.6), the bots (2.3) and the front end on their own laptop, so for those use git history (commits and diffs) plus the lead's review sessions, which are in the transcripts.
  - The blind attack author's sessions are not here. Never look for them.
  - State all of this in the books.
- **Never Read a transcript whole** or load it into your context. Write `docs/learn/_tools/mine_transcripts.py`. It streams each JSONL line and extracts every tool call with:
  - timestamp, session, and whether it was a subagent;
  - tool name (Bash, PowerShell, Grep, Glob, Read, Edit, Write, Agent and so on);
  - its input (the command, pattern or path) and its description field;
  - whether it failed;
  - the first 40 lines of its result, redacted (rules below).
  Write the raw extraction to the scratchpad only. Write only the curated, redacted catalogue to `docs/learn/_research/commands.jsonl`, plus a summary of counts per tool, per step and per outcome.
- **Attribute each call to a step** from the commit time windows and the files it touches. Mark the ones you can't place as "unplaced".
- **Drop entirely,** input and output: any call whose input or output mentions a path from the never-open list in §2, `.env`, people.json, sessions.jsonl or run_sheet. Also drop any output that prints per-session predictions or scores for test-split sessions. Counts are fine.
- **Redact** what's left:
  - anything shaped like a key or secret (`sk-ant-…`, private-key blocks, `KYA_HASH_SALT=…`, `ANTHROPIC_API_KEY=…`, other long random strings that aren't commit ids or file hashes already written in the docs);
  - email addresses;
  - the Windows user folder, rewritten to `C:\Users\<you>`.
  The redaction script may load the two secret values from .env inside the script, only to blank exact matches. It must never print, log or write them. After redaction, search the catalogue again for every one of these patterns and confirm none is left.
- **The lead's own messages:** quote them only as one short line when they record a decision. Never quote anything personal.
- **Show the human command for Claude Code's own tools,** next to what Claude Code actually used:
  - Grep → `rg -n "pattern" path` (also `grep -rn` in Git Bash and `Select-String -Pattern` in PowerShell);
  - Glob → `Get-ChildItem -Recurse -Filter` or `find`;
  - Read → `Get-Content`, `sed -n` or `head`;
  - Edit and Write → "edited X" with the diff.
  Readers must be able to repeat every step without Claude Code.

## 2. Hard rules (never break these)

Blind attack content (CONTEXT decisions 14, 15 and 19):
- Never open, list or run code that reads: actors/attacks/cards/**, actors/attacks/SKIPPED.md, actors/attacks/sealed/**, any sealed.zip, C:\kya-redteam*, data/runs/**, data/plans/**, data/state/run_world.json, or any job.json, bank_seed.json or edits.json from a run folder.
- Never run: kya.py plan, run, merge, attacks (any subcommand), human, smoke-test, golden, world write, registry write, paysim fetch, dataset build, dataset generate or train. Never run any LLM agent. These commands read attack-card content, spend API credits, or rewrite pinned data or models.
- Explain attacks only from defence-side material: actors/attacks/BRIEF.md, docs/decisions/attack-authorship.md, docs/decisions/attacker-site.md, the goldens G03–G11 (we wrote them), contracts/reason_codes.toml, and counts the docs already state. Explain how the blind-author process worked, never what any card says.
- Transcript lines that touch these paths were dropped in §1b. Never put them back.

Test split (invariant 6): compute nothing on test-split sessions. Use only counts already written in SPLITS.json, DATASET_CARD.md or CONTEXT. No test metric exists yet; say so.

Secrets and privacy:
- Never open or print .env, KYA_HASH_SALT, ANTHROPIC_API_KEY or any key material. Use .env.example for variable names. (The only exception is §1b's redaction script, which loads them in-process and never prints them.)
- Never use volunteer details (data/labels/humans/people.json, sessions.jsonl, run_sheet.csv, work/); use aggregate counts from the docs only.
- No real names, emails or phone numbers anywhere. Take ids for examples from the goldens and contracts/examples.

Truth (AGENTS.md §10):
- Every number in the books has a source: a file path with its line or JSON key, or a command you ran in this session whose real output is shown. Otherwise write "not computed". Never estimate, round up or invent. Count things (event types, reason codes, features, store items) from the source files rather than copying counts from old notes.
- **Every measured number gets "how it was measured":** the formula in plain words, the function that computes it (path:line), the clock or library behind it (for example `time.perf_counter`, `statistics.quantiles`, `sklearn.metrics.roc_auc_score`), what's included and what's left out, the inputs it was computed on, the machine, and a toy example worked by hand. This covers every millisecond, AUC, log loss, recall, count and rupee amount.
- Copy every code excerpt from the real file at the current commit, with path:line under it, at most about 25 lines, trimmed only with a marked "…". Never present a simplified rewrite as our code. Toy examples are welcome, but label them "Toy example (not our code)" and make sure they actually run.
- Every command shown must exist (check argparse in kya.py and each __main__.py). If it's on the safe list below, run it in this session and paste the real, trimmed output. Commands from the transcripts are shown as "what we ran then", with the date and the real (redacted) output.
- State the status honestly. 2.11 and 2.13 are in progress [~]. 2.12 (fusion) is not started, so p_fraud is 0.5 until fusion exists. Say what isn't built.
- Keep three kinds of decision apart: "the design says" (cite the page), "we decided" (cite docs/decisions/…) and "the lead chose" (CONTEXT §3). For each one give the options, the choice, the reason, and what would have broken with another option.

Scope:
- Change nothing outside docs/learn/: no code, tests, contracts, data, models, results, PLAN ticks or CONTEXT edits.
- Add no project dependencies; pyproject.toml stays as it is. Doc tooling lives in docs/learn/_tools/ (with its own package.json for Node tools) or the scratchpad.
- Don't commit. I review and commit myself, with no Co-Authored-By line.

Safe to run (read-only, or writing only to the scratchpad):
- python kya.py validate <golden or example files> [--mandate | --card | --label | --decision]
- python kya.py mandate check <file>
- python kya.py mandate issue ... --out <scratchpad file>
- python kya.py registry list
- python kya.py registry check data/state/agent_registry.json
- python kya.py baseline <golden log files>
- python kya.py world check
- python kya.py dataset check (prints counts and ids only)
- python kya.py test -k <name>, to show what a test proves
- python kya.py latency <golden log files> --repeat 50 --out <scratchpad folder>. Goldens only, never data/raw. Never write to results/.
- python kya.py bank and python kya.py service, only on ports you've checked are free, with KYA_LOG_DIR set to the scratchpad so data/raw/ is never touched. Use these for real screenshots and a real log excerpt (Playwright). You may point the httpx bot at that private bank. Stop only the processes you started. Don't start the attacker site.
- Read-only inspection commands of the kind the transcripts show: rg, git log/show/diff, python -c one-liners that only read allowed files, Get-FileHash and the like. Use them to recreate debugging trails.

## 3. Skills, tools and connectors

Load these skills before the matching work:
- superpowers:writing-plans: the plan;
- frontend-design:frontend-design: one look for all four books;
- dataviz: before every chart;
- anthropic-skills:pdf: assembling and checking the PDFs (page count, embedded fonts, bookmarks);
- this repo's explain and grill commands: the "explain it to a judge" voice and the judge Q&A pages;
- superpowers:systematic-debugging: the method chapter of the Debugging Book;
- superpowers:dispatching-parallel-agents: research;
- superpowers:verification-before-completion: before telling me it's done.

Subagents: I opt in to subagents for this task, with at most 10 per book: researchers for one step or a few steps each, a transcript researcher, plus one independent fact-checker per book. Paste sections 1b and 2 of this prompt word for word into every subagent's brief, because they don't inherit it. Give each researcher only its slice of the command catalogue, never raw transcripts.

Open-source tool chain (local and free; record each tool's licence in docs/learn/README.md). The repo already makes PDFs this way (paysim.pdf, how-the-attacker-was-made.pdf), and Playwright's Chromium is already installed.
- Source: HTML and CSS per book, printed to PDF with Playwright Chromium's page.pdf().
- Layout: Paged.js (MIT) for print layout: running headers, page numbers, a table of contents with page numbers, footnotes, chapter breaks. Copy paged.polyfill.js into docs/learn/_tools so the build works offline, and wait for Paged.js to finish before printing.
- Diagrams: Mermaid (MIT), installed in docs/learn/_tools and rendered to SVG ahead of time inside Playwright's Chromium (or mermaid-cli pointed at that Chromium). Use the handDrawn look for concept sketches where Mermaid supports it, and the classic look for precise flows. Keep each .mmd source beside its SVG.
- Charts: matplotlib (already in .venv), SVG output, real data files only.
- Code and terminal highlighting: Pygments if it's in .venv, otherwise highlight.js copied into _tools. Show terminal sessions as a terminal: prompt, command, output, and a shell label (PowerShell or Git Bash).
- Fonts: IBM Plex Sans, Serif and Mono from bank/app/static/fonts (OFL, already in the repo), so the books match the bank's look.
- Visual checks: PyMuPDF installed into the scratchpad only (pip install --target <scratchpad>/pylib pymupdf), to render PDF pages to PNG. Never a project dependency.

Connectors are optional. Ask me before each use, because they send content to outside services. Possible uses: Figma/FigJam generate_diagram for a few hero diagrams, Canva later for slides, claude-artifacts for a private HTML copy to browse. Never send anything from data/, keys, transcripts, volunteer information or the attack library. The default is local only.

## 4. Look and feel

- A4 portrait, generous margins, 11–12 pt body text, paragraphs of at most 4 sentences, plain words. Explain each term the first time it appears, and collect the terms in a glossary.
- One colour per lane (actor, authenticity, authority, allegiance, context) plus a neutral colour for the bank and simulation, used the same way in every diagram and table of all four books. Use a colour-blind-safe palette (dataviz skill) and always add text labels; never rely on colour alone.
- Recurring boxes, each with a fixed icon and colour: "In plain words", "Picture it", "Toy example", "Real example from our repo", "Why this and not that?", "Decision record", "Try it" (command plus real output), "What we ran" (transcript command plus its date and output), "How it was measured", "What went wrong", "Judge asks", "Check yourself" (quiz, with answers at the end of the chapter).
- A running story: pick one synthetic customer and one agent from the goldens, and show at each step what that step does to their payment.
- Every chapter has at least one diagram. Use these where they fit:
  - the full pipeline: session log → five lanes → evidence ledger → fusion → expected cost → four floors → action
  - sequence diagrams: agent → signing proxy → bank gateway → bank → scorer
  - flowcharts: the gateway's verdict order; "the strictest of four"
  - timelines: the point-in-time store; the history (1 May–31 Oct 2026) and the run windows (1 Nov 2026–1 Jan 2027, split 60/20/20); the timer marks inside one scoring call
  - data flow: world → bank seed → run → logs + labels → outbox → merge → splits
  - the repo tree with import-boundary arrows
  - state machines: a visit's life; a mandate counter
  - annotated screenshots of every bank page
  - annotated JSON: one event, one mandate and one decision, with a callout on each field
- Charts only from real files: latency percentiles (results/latency), realism AUC per class (results/realism), actor model A's left-out-framework recall (results/actor_a/metrics.json), split counts (SPLITS.json), and the command catalogue's counts (Debugging Book).
- Each book gets a cover, a "How to read this book" page, and a small stage map at the start of each chapter showing where the reader is.

## 5. What Books 0–2 contain

### Front matter (every book)
1. What you'll be able to do after this book.
2. KYA on one page: the problem (brief p.4–6), the five output fields, the five lanes, the judging weights (brief p.11), and where this stage fits.
3. Primers: 1–3 pages per concept, each with a picture and a toy example.
   - Book 0: contracts and JSON Schema; TOML; canonical JSON (RFC 8785) and why signed bytes must be exact; log-odds and "every 5 points doubles the odds", worked by running common/decision_math.py; the expected-cost matrix, worked the same way; point-in-time data and leakage; golden tests; git and branches; virtual environments; pytest and ruff; the Python 3.13 pin; why kya.py instead of make; the terminal on Windows (PowerShell vs Git Bash, and why commands differ between them).
   - Book 1: public-key cryptography and Ed25519 (sign and verify; why small-order keys are dangerous); JWK and RFC 7638 thumbprints; HTTP message signatures (RFC 9421) and Web Bot Auth, building one real signature base by hand; HMAC, and why device ids are hashed with a salt; FastAPI, uvicorn and Jinja2 (request → route → template); cookies and visits; browser telemetry (what telemetry.js records and what it never records); UPI, IMPS, NEFT and BBPS in plain words; synthetic data and PaySim; what a baseline is and why it's frozen.
   - Book 2: processes and orchestration; simulated clocks; how bots drive a browser (Selenium vs Playwright vs plain HTTP; naive vs stealth); how LLM agents read a page (page code, accessibility tree, screenshots); MCP; prompt injection; mandates as AP2-style delegation; the state store and journal; features from events; gradient boosting and LightGBM; grouped and leave-one-framework-out cross-validation; calibration and temperature; property tests with Hypothesis; clocks, milliseconds and percentiles (see the latency chapter below); train/validation/test splits and why a split is frozen; realism AUC for a generator; shortcut checks.

### One chapter per step, with these sections in this order
a. The step in one sentence; why the system needs it (design page); its status ([x], [~] or [ ]); who built it (the lead, a teammate or the blind author).
b. Picture it: at least one diagram.
c. A toy example, then the real example from our repo.
d. Libraries and tools. For each one: what it is; why we chose it and what we rejected (docs/decisions/*.md, decisions/licences.md, design p.28–29); its licence; how to install it (which pyproject extra, e.g. pip install -e .[dev,actors]); the exact import lines from our code; and the one or two functions we actually use.
e. How we built it: a file map (file → its job → key functions); 2–5 short real excerpts explained line by line in plain English; the order the files were written in (from git history); and any contract version the step introduced or changed.
f. Decisions: one "Decision record" box per decision, giving the question, options, choice, who decided, why, assumption ids (B…) and the decision file.
g. Commands we actually ran (from the catalogue), in three groups:
   - building: scaffolding, installs, generators;
   - checking: tests, lint, validate, live checks against a private bank or service;
   - investigating: searches, git, one-off python -c scripts, probes.
   For each: the date, the shell, the command, why it was run, a trimmed real output, and the human equivalent when Claude Code used its own tool. Pick the 10–25 that teach the most, and link the full list in the appendix.
h. Try it: commands for the reader to run now, with real output wherever they're safe to run.
i. How it was measured: for every number the step produced, the "how it was measured" box from §2.
j. Tests: what they prove, which files hold them, and one test explained line by line. For frozen things, show how the freeze is enforced.
k. What went wrong: each bug or review finding as problem → how it was found (the real command trail, short; the full trail goes in the Debugging Book, with a cross-reference) → fix → the rule we keep now.
l. Rebuild it yourself: a numbered checklist from nothing to a working step, including which tests to write first and how you know it's done.
m. Judge asks: 3–5 likely questions with short, honest answers (use grill).
n. Check yourself: 3 quiz questions, with answers at the end of the chapter.

### Must cover (tick these off in the plan)

Book 0:
- base vs extended event types, with one annotated real event
- the mandate format and its signed bytes; AP2 as the brief's reference
- the agent card; labels (typologies, "is_fraud = against the customer's intent", origin, the mixed-session rule)
- the decision output and evidence points; the trust-score formula and the cost matrix, worked with real numbers; what `scoring_latency_ms` means in the contract (forward to Book 2's latency chapter)
- the state-store rules and items; how the reason-code catalogue works (codes, floors, directions)
- all 11 goldens in one table, with their stories and expected actions
- the open-question decisions with their sources: exposure (how ₹93,629 was derived), prevalence (how 0.00068% was derived), the held-out framework, the budget, the team
- licences; the consent form and task cards, and why each shortcut guard exists
- the repo skeleton, the import-boundary table and its test, and the 12 invariants with the test that enforces each

Book 1:
- everything in 1.1: keys, payee ids, structured fields, RFC 9421
- the mock bank (built by Teammate 1, reviewed by the lead): flows, rails, telemetry, logging and the privacy gate, with annotated screenshots of every page from your private bank
- the front-end freeze, and why the words on study pages are part of the experiment
- device keys, mandate issuance and the KYA-Mandate header
- the registry read "as of a moment"
- the gateway's verdict order, and why it logs but never rejects
- the attacker site: random addresses, attack and twin served identically, the same 404 for everything
- the frozen rule baseline and its answers on the goldens
- the synthetic world: PaySim, the rupee averages per payment kind and their official sources and arithmetic, the 300 customers, the six-month history, the agent fleet, and every review bug that changed it

Book 2:
- the orchestrator: the plan, the simulated clock, the bank-seed contract, labels by construction, the outbox and merge, the sign-up numbering fix
- volunteer sessions: consent, task cards, cleaning (aggregates only)
- the scripted bots: how each of the three was written, tasks → typologies, naive vs stealth, and how they performed (counts kept per class, from the dataset card)
- the LLM agents: the three page-reading modes, the signing egress proxy, mimicry levels 0–3, why local Ollama models were replaced by Claude Haiku for two modes, and what failed (screenshot runs; the nested-reply adapter bug and how cleaning handled it)
- the attack library by a blind author: why blind, the lock and the canary tests, sources × styles × goals, attack + twin, the sealed test-only styles. No card content.
- the state store, /score and /observe, arrival order, the journal
- the actor features (every one, plus the test proving identity isn't used)
- actor model A: data, settings, selection rule, temperature, validation and left-out-framework results, each metric's "how it was measured", why browser-use scores 0.02 when left out, and what will catch it
- the authority lane, mandate counters and the Hypothesis proof
- dataset v1: cleaning rules, splits by time window and by customer group, the checks, the generator copies and realism (how the AUC is computed), the shortcut findings, the freeze
- steps 3.12, 3.17 and 3.20

**A chapter: "How we measure milliseconds"** (in Book 2 at step 2.14; a short preview in Book 0). Read and explain every timer in the project. Start from:
- engine/score.py: `time.perf_counter()` at the start of scoring, the per-lane `lane_ms`, and `scoring_latency_ms` rounded to 2 decimals;
- service/app.py, around line 149: starts the clock at "request body received" (design p.22) and rounds to 3 decimals. Point out the difference from the engine and explain which number the API returns;
- evaluation/latency/__init__.py: the stage marks t0…t8, the seed time, `--repeat`, and `percentiles()` using `statistics.quantiles(values, n=100, method="inclusive")`;
- bank/app/main.py, around line 264: what the bank itself times;
- the 10 ms lane budget and what happens on an overrun (the lane degrades, the action becomes at least step_up);
- the input bound in common/scoring_input.py (mouse samples thinned, event window) and why it keeps the time bounded.

Then explain:
- `perf_counter` vs `time.time` (a monotonic, high-resolution clock);
- why the brief leaves network time out (brief p.5);
- why we report p50 and p95 and not the mean, with a toy example of 20 timings worked by hand with the "inclusive" method;
- warm-up, and "nothing loads per request";
- the reference machine (CONTEXT §1);
- the per-stage table against design p.21 from results/latency/latency.json;
- the padded 10,000–30,000-event visits;
- the test that failed under memory pressure, and why a wall-clock test is fragile.

Run the latency command on the goldens into the scratchpad and show the output next to the committed results.

A chapter "How attacks work and how the defence catches them" (Book 2, with a preview in Book 0). Cover each typology in the goldens and the brief: a prompt-injected agent paying the wrong payee (G03 is the showpiece, then G04); an APP scam on a human (G05) and on an agent (G06); a stolen mandate (G07); credential stuffing (G08); mule forwarding (G09); a sign-up farm (G10); scraping (G11); overreach. For each, show: a sequence diagram of the attack, the traces it leaves in the log, which lane and reason codes catch it, the resulting action, and what isn't built yet. Use only the goldens and the catalogue.

"How did it perform" pages (Book 2): only from written results (dataset card, SPLITS.json, results/, LEARNING_LOG, CONTEXT), each with "how it was measured". List what isn't measured yet (everything on the test split, fusion, novelty, cost per 1,000 sessions) as "not computed yet: PLAN 4.5/4.6".

### Back matter (every book)
- "Rebuild Stage N from zero": environment setup on Windows (py -V:3.13, .venv, pip extras, Playwright Chromium, the Node 22 packages, Ollama on D:, the variable names from .env.example), then the build order.
- A command cheat sheet: every kya.py command used in the stage, plus the most useful inspection commands.
- Appendix: every command from the catalogue for this stage, as a table (date, shell, command, purpose, outcome), grouped by step.
- A decision index: every decision in the stage, one line each, with its file.
- A glossary.
- Known limits and honest gaps.
- An index of files.

## 6. What the Debugging Book contains (build it after Books 0–2)

1. **How to debug, the way this project did it** (superpowers:systematic-debugging): reproduce → shrink the case → form one guess → check it on the real thing, not on goldens or assumptions → write the failing test first → fix → run the whole suite → get an independent review. One diagram, plus one real case walked through end to end.
2. **The toolbox.** Every kind of tool the transcripts show, each with real examples from the catalogue, how often it was used (a chart computed from the catalogue), and the command a person would type:
   - searching code: rg, grep, Select-String, Glob;
   - reading files: head, sed -n, Get-Content;
   - git: log, show, diff, stash, blame, and anything else used;
   - pytest options actually used (-k, -x, -vv, --lf, -s and others);
   - ruff;
   - `python -c` one-liners and scratch scripts;
   - probing a private bank or service (httpx, curl, Playwright --show --pause);
   - ports and processes (which ones, and how to stop only your own);
   - environment variables;
   - hashes (sha256sum, Get-FileHash);
   - looking at JSON and JSONL;
   - pypdf for the design PDF;
   - memory and timing checks.
3. **Windows gotchas:** PowerShell 5.1 vs Git Bash (no `&&`, path conversion, quoting), the cp1252 console and ₹, `python -I` ignoring PYTHONIOENCODING, CRLF and core.autocrlf, writing files with newline="\n", no make, the stray git repo on D:\, Ollama on D:.
4. **Case files, one per real bug or incident.** Cover every lesson in CONTEXT §7, every review finding in LEARNING_LOG, every incident in CONTEXT §1 and §6, and every other debugging episode the transcripts show. Examples, not the whole list: small-order Ed25519 keys; a RecursionError escaping a "never raises" check; NaN and `1e400` amounts; payments that failed open; lone surrogates; a signed request reaching a redirect; the sign-up ids C0101–C0104 opened by every run; the adapter's nested-reply bug; a profile counting the session being decided; one-off payee ids giving away their payer; the Selenium login race; PaySim's drawn mean 41% too high; `$` matching before a final newline; `dependentSchemas` and `$comment`; `splitlines` and U+2028; the stray bank on port 8765; the in-process sealed.zip incident; tests flaking under memory pressure (exit 137).

   Each case file has these parts:
   - symptom;
   - where it showed up;
   - the first clue;
   - the real command trail in order (date, shell, command, trimmed output, the human command for Claude Code's tools);
   - the wrong turns, kept in on purpose;
   - the root cause;
   - the fix (commit, short diff excerpt);
   - the regression test;
   - the rule we keep now.
5. **Independent reviews as a debugging tool:** how each review was briefed (the structure of the subagent prompt from the transcripts: what it was given and what it was deliberately not given), what it found, how each finding was reproduced with the reviewer's own scripts, and what was fixed or recorded as a known limit.
6. **Debugging data:** how the first batch was checked (the merge checks, contract validation, cleaning rules and their signatures, the shortcut checks, the realism gate) and how bad recordings were found. Aggregates only; nothing from forbidden paths or the test split.
7. **Safety incidents:** the auto-mode classifier's blocks and why they were right, the reverse lock, the canary lock tests. Process only, no card content.
8. **Drills:** 8–10 exercises ("the bank returns 503 on every payment: what do you run first?"), answers at the end.
9. **A symptom → first three commands cheat sheet.**
10. **The project in numbers:** commands per tool, per step and per day, failures vs successes, the most searched patterns. All computed from the catalogue, with the script's path shown.

## 7. How to work

Phase 1, research (subagents allowed):
- Build the command catalogue (§1b) first, and show me its counts and a 20-line redacted sample before anything else uses it.
- For each step write docs/learn/_research/<step>.md listing the sources read, commits, files, functions, libraries, decisions, numbers (each with its source and how it was measured), commands from the catalogue, bugs, lessons and status. No prose yet.

Phase 2, plan: for each of Books 0–2, show me the table of contents, the diagram list (one line each), the charts with their data files, the screenshots, an estimated page count, and the tool chain. Then stop and wait for my "go".

Phase 3, pilot: build one complete chapter end to end (0.2 events or 1.9 gateway), including its "Commands we actually ran" and "How it was measured" sections. Render it to PDF and show me PNGs of its pages. Then stop and wait for my OK on the style.

Phase 4, write and render Books 0–2. The build script is docs/learn/_tools/build.py: one command, works offline, rebuilds the diagrams, charts and PDFs.

Phase 5, verify Books 0–2:
- An independent fact-checker subagent per book gets the book's text and the repo, not your research notes. It checks every number, path, command, code excerpt, measurement and decision against its source. Fix everything it finds.
- Leak check: search the built HTML for anything from the forbidden paths, secret patterns, emails, the Windows user name and volunteer details, and confirm no test-split metric appears.
- Visual check: render every page to PNG and look at each one. No clipped diagrams, no code or terminal output running off the page, no headings stranded at the bottom of a page, readable at 100% zoom. Fonts embedded; PDF bookmarks for every chapter.

Phase 6, the Debugging Book: show me its outline and list of case files, wait for my "go", then write, render and verify it with the same three checks as Phase 5.

Then report:
- the four PDF paths and their page counts
- the transcript coverage (sessions, dates, calls kept, calls dropped and why, in counts only)
- everything you couldn't find a source for (the "not computed" list)
- anything in the repo that looked wrong while you read it (report it; don't fix it)

Outputs:
- docs/learn/KYA-Book-0-Contracts.pdf
- docs/learn/KYA-Book-1-Foundations.pdf
- docs/learn/KYA-Book-2-Minimum-version.pdf
- docs/learn/KYA-Debugging-Book.pdf
- docs/learn/book-0/, book-1/, book-2/, debugging/ (HTML, CSS, diagrams as .mmd + .svg, charts, screenshots)
- docs/learn/_research/ (step notes and the redacted command catalogue; the raw extraction stays in the scratchpad)
- docs/learn/_tools/ (build.py, mine_transcripts.py, copied-in JS, package.json)
- docs/learn/README.md (how to rebuild the books, plus each tool's licence)
