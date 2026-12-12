# Writers' guide for the KYA learning books

Frozen from the pilot chapter (`docs/learn/book-1/chapters/1.9.html`, approved by the lead on
2026-12-12). **Read that chapter's source before writing anything: it is the model for every
chapter.** Its PDF is `docs/learn/_tools/build/KYA-Book-1-Foundations-only-1.9.pdf` and its pages
are `docs/learn/_tools/build/pilot-png/page-001.png` … `page-022.png`.

## 1. Where the truth comes from

- **The pin:** commit `36532bf` (full id in `_tools/pin.txt`). Every excerpt, number, count,
  status and command describes the repo at that commit.
- **Read sources from the private copy of the pin**, never from the working tree:
  `C:\Users\tejas\AppData\Local\Temp\claude\s\298220066334\scratchpad\pin-36532bf\` (made by
  `git archive`; it holds no blind folder). Or `git -C D:/KYA show 36532bf:<path>`. **`D:\KYA`'s
  working tree is newer than the pin** (commit `4a56c38` and the lead's uncommitted fusion work in
  `engine/`): never quote it, never run anything in it, never edit it.
- Files the private copy doesn't hold but the books may cite: `actors/attacks/BRIEF.md` (read it
  with `git -C D:/KYA show 36532bf:actors/attacks/BRIEF.md`). Nothing else under `actors/attacks/`.
- The design and brief, as text with `===== PAGE N =====` markers:
  `…\scratchpad\pdftext\design-original.txt` and `…\scratchpad\pdftext\brief.txt`. Cite
  "design p.14", "brief p.5", and check the page really holds the words.
- The research notes (`docs/learn/_research/<id>.md`) are leads, not sources: their line numbers
  may come from older commits. Re-read every fact at the pin before it goes in a book.
- **Count things yourself** from the source files (event types, reason codes, features, tests).
  If a doc's count differs from yours, give yours, say how you counted, and add the difference to
  your report.

## 2. What you own

Only the files your brief names: your chapters (`book-N/chapters/<id>.html`), their diagrams
(`book-N/diagrams/<id>-<what>.mmd`), charts (`book-N/charts/<id>-<what>.py`), screenshots
(`book-N/screenshots/<id>-<what>.png`, made by a capture), capture definitions
(`_tools/captures/<id>.toml`) and capture scripts (`_tools/capture_scripts/<id-with-underscores>_<what>.py`).
Never edit `build.py`, `capture.py`, `checks.py`, `shared/*`, any `book.toml`, or another
writer's file. If you need a component that doesn't exist, use the nearest one and say so in
your report; don't add CSS.

## 3. A chapter, start to finish

```html
<section class="chapter" data-step="1.9" data-title="Gateway signature verification"
  data-built-by="The lead, inside the mock bank that Teammate 1 built (1.2–1.6)"
  data-design="p.14 and p.6 (also p.11, p.28, p.29)">

<p class="lede">One or two sentences: what this step is, in words a beginner follows.</p>

<h2>What it is and why we need it</h2>   … (a)
<h2>Picture it</h2>                      … (b)  one concept figure, captioned as a metaphor
<h2>From a toy to the real thing</h2>    … (c)  a toy that runs, then the real code and real output
<h2>Libraries</h2>                       … (d)  table: library, what it does for us, why this one, licence and install
<h2>How we built it</h2>                 … (e)  the flow figure first, the files table, commit order, excerpts with line notes
<h2>Decisions</h2>                       … (f)  one decision box each
<h2>Try it</h2>                          … (g)  captures a reader can repeat
<h2>Tests</h2>                           … (h)  what the tests prove; one test read line by line
<h2>What went wrong</h2>                 … (i)  review findings and bugs, each with its fix and the rule kept
<h2>Numbers</h2>                         … (j)  table: number, what it is, source; then "Not computed: …"
<h2>Rebuild it</h2>                      … (k)  numbered steps to rebuild this step from the one before
<h2>Judge asks</h2>                      … (l)  3–5 judge boxes
<h2>Check yourself</h2>                  … (m)  3–5 questions in one check box
<section class="answers"><h2>Answers</h2><ol>…</ol></section>
</section>
```

- **The order a–m is fixed.** A section with nothing true to say keeps its heading and gets one
  sentence saying so ("This step added no library: …"). Never pad.
- **Opener attributes:** `data-step` (a PLAN step id; the build takes the status from PLAN.md
  at the pin and draws the stage map), `data-title`, `data-built-by` (a role, never a name:
  "The lead", "Teammate 1", "The blind author", "The defence side"), `data-design` (pages).
  Pulled-forward steps (3.12, 3.17, 3.20) add `data-pulled-forward="yes"`.
  A chapter that isn't a PLAN step (`invariants`, `attacks`, `front-end`, `performance`,
  `attacks-preview`) uses `data-id="ch-<file name>" data-kicker="<short label>"
  data-status="done|in-progress|not-started"` instead of `data-step`.
- **Front and back matter** use `<section class="front"><h1 id="<file name>">Title</h1>…</section>`:
  no opener, no a–m. `primers-b` starts with `<h2>`s (no `<h1>`), as the second half of the
  primers. Each primer is one `<h2>` with a plain box, a picture and a toy example that runs.
- **Length:** your brief gives a page budget per chapter. The pilot is 22 pages; most chapters
  should be shorter. Cut repetition, not facts.

## 4. Words

- Short, plain, active sentences. Explain every term the first time a chapter uses it, with
  `<dfn data-gloss="one-sentence definition">term</dfn>`: the build collects these into the
  glossary (`<dfn>` with no `data-gloss` is just bold text and is not collected).
- Sentence case for every heading and label. No all-caps, no italics (Plex has none in this set),
  no exclamation marks, no "simply"/"just"/"obviously".
- People by role only: the lead, Teammate 1, the blind author, volunteers. No names.
- `<code>` for file paths, functions, fields, codes and values. Paths are repo-relative.
- Status, honestly, everywhere it matters: 2.12 (fusion) is **not started** at the pin, so
  `p_fraud` is 0.5 for every decision; 2.13 is **in progress**. Say what isn't built.
- **Three kinds of decision, never mixed:** "the design says" (with its page), "we decided"
  (with the `docs/decisions/<file>.md` section), "the lead chose" (with `docs/CONTEXT.md` §3 item).
- A known limit gets `<p class="limit">…</p>` (or `<li class="limit">`), so the build collects
  it into the book's "Known limits" list. A number you can't source gets a paragraph that starts
  `<p>Not computed: …</p>` with the reason; the build collects these too.

## 5. Components (copy the markup exactly)

### Lede, pills

```html
<p class="lede">…</p>
<span class="lane actor">actor</span>  (also authenticity, authority, allegiance, context, neutral)
<span class="act allow">allow</span>   (also step_up, hold, block; the word is always the action name)
```
Colour means a lane or an action and nothing else. Never colour other text.

### The ten boxes

`<aside class="box KIND">…</aside>`; the build adds the label. `data-title` adds a title line.

| KIND | Use | Title |
|---|---|---|
| `plain` | the idea in everyday words, with `<dfn>`s | no |
| `picture` | a figure that needs a frame (rare: a figure alone is usually better) | optional |
| `toy` | a toy example; it says what it simplifies and holds the excerpt of the toy | no |
| `real` | the same idea in our repo: a golden, a real log line, ids from goldens/examples | no |
| `why` | "why this and not that?" | yes |
| `decision` | one decision record (format below) | yes, as a question |
| `try` | one sentence on what to look at, then one capture | no |
| `wrong` | one bug or review finding told in full (format below) | yes |
| `judge` | `<p class="q">question</p><p class="a">answer</p>` | no |
| `check` | `<ol><li>question</li>…</ol>`; answers go in `<section class="answers">` | no |

**Decision record** (all five rows, always):
```html
<aside class="box decision" data-title="Does the gateway reject a bad signature?">
<dl>
<dt>Kind</dt><dd><span class="kind we">We decided</span> (<code>docs/decisions/gateway-signatures.md</code> §2)</dd>
<dt>Options</dt><dd>…</dd>
<dt>Choice</dt><dd>…</dd>
<dt>Why</dt><dd>…</dd>
<dt>What would break</dt><dd>… (if no doc says it, end with "(our reasoning; no document says this)")</dd>
</dl>
</aside>
```
Kinds: `<span class="kind design">The design says</span>` (page), `<span class="kind we">We decided</span>`
(decisions file §), `<span class="kind lead">The lead chose</span>` (CONTEXT §3 item N). Add B or A
ids from `docs/decisions/assumptions.md` where they exist.

**What went wrong:** one paragraph with `<strong>Problem:</strong>`, `<strong>Found by:</strong>`,
`<strong>Fix</strong> (commit)`, `<strong>Rule kept:</strong>`. Further findings go in a table
(Problem / Fix / Rule kept).

### Code excerpts (filled by the build from the pin)

```html
<pre data-excerpt="bank/gateway/gateway.py:182-204" data-anchor="check = verify_request("></pre>
<pre data-excerpt="common/web_bot_auth.py:60-62,65-70" data-anchor="def required_components(|if has_body:"
     data-caption="One sentence after the source line."></pre>
```
- At most **26 lines in all**. Several ranges are joined with a "…" line.
- `data-anchor`: for each range, the start of its first line with leading spaces removed, split by
  `|`. The build stops if a line moved. **Take line numbers from the pin**, e.g.
  `git -C D:/KYA show 36532bf:<path> | grep -n "def check_agent_request"`.
- Follow an important excerpt with line notes:
  `<ol class="lines"><li><span class="at">62</span><span>What line 62 does, and why.</span></li>…</ol>`
- Never retype code. A simplified version is a toy (below), never "our code".

### Toy examples

A toy is a small script in `_tools/capture_scripts/<id>_toy_<what>.py` that **runs**. Show its
code with `data-excerpt="docs/learn/_tools/capture_scripts/<file>:A-B"` inside a `toy` box, then its
real output with a capture inside a `try` box. The file's first comment line says
"Toy example (not our code)". See `toy_signing.py` and its use in 1.9.

### Captures: real command output

1. Define it in `_tools/captures/<your chapter id>.toml` (one file per chapter; names start with
   the chapter id with dashes, because a dot in a TOML key makes a table):
   ```toml
   [0-2-validate-g02]
   shown = "python kya.py validate contracts/golden/G02_legit_agent_in_mandate/log.json"
   kya = ["validate", "contracts/golden/G02_legit_agent_in_mandate/log.json"]

   [1-12-world-check]
   shown = "python kya.py world check"
   kya = ["world", "check"]

   [0-6-decision-math]
   shown = "python docs/learn/_tools/capture_scripts/0_6_decision_math.py"
   script = "0_6_decision_math.py"
   args = []
   ```
   `kya` commands must be on capture.py's safe list (`test`, `validate`, `baseline`,
   `registry list`, `registry check`, `mandate check`, `mandate issue`, `world check`); `{tmp}` in an
   argument becomes a temporary folder (for `mandate issue --out {tmp}/m.json`). A script that
   needs a private bank adds `bank = true` and receives `--bank <url> --log-dir <folder>`; one that
   saves screenshots adds `shots = "book-1/screenshots"` and receives `--shots <folder>`.
2. Record it (from any folder):
   ```
   KYA_BOOKS_TREE="C:/Users/tejas/AppData/Local/Temp/claude/s/298220066334/scratchpad/pin-36532bf" D:/KYA/.venv/Scripts/python.exe D:/KYA/docs/learn/_tools/capture.py <name> [<name> …]
   ```
   It runs in the private copy of the pin and writes `docs/learn/_captures/<name>.txt` with the
   command, commit, date and exit code. Never edit a capture file by hand.
3. Show it: `<aside class="box try"><p>What to look at.</p><pre data-capture="<name>"></pre></aside>`.
   Long output: `data-lines="1-12,40-44"` (the build marks the gaps with "…").
- Never fake output, never paste output from elsewhere. If a command can't be run safely, don't
  show output: say what it would do, and why it isn't run in this book.
- `kya.py test` captures: always narrow (`-k <name>` or named test files), never the whole suite.

### Capture scripts (`_tools/capture_scripts/`)

- Read-only: they import our code (the private copy is on `PYTHONPATH`) and print. They write
  only to a temporary folder they make, and delete it.
- Deterministic where possible (fixed seeds, fixed times), so a rerun prints the same.
- Ids only from the goldens and `contracts/examples/`; no real names, emails or phones.
- **Must pass the lead's lint** (`ruff`, line length 100): run
  `D:/KYA/.venv/Scripts/python.exe -m ruff format <file>` and `… -m ruff check <file>` from `D:\KYA`.
- The file's top comment says what it shows and that it is the books' own script.

### Diagrams (Mermaid, drawn by the build)

`<figure class="diagram" data-diagram="1.9-journey"><figcaption>…</figcaption></figure>`, with
`book-N/diagrams/1.9-journey.mmd` beside the chapter. Optional `data-width="72%"`.
- **The text must print at 7 pt or more** or the build stops and says so. In practice: at most
  about 620 px wide. Prefer `flowchart TB` (top to bottom), short labels with `<br/>` line breaks,
  at most 4–5 participants in a sequence diagram (see `1.9-journey.mmd` for the spacing config).
- Concept sketches (primers, "Picture it") start with `---\nconfig:\n  look: handDrawn\n---`;
  precise flows use the classic look.
- A straight chain of yes/no checks is **not** a Mermaid flowchart (it lays out as a staircase):
  use the HTML ladder (`<figure class="ladder">` in 1.9, "The verdict, in a fixed order").
- Every label states a fact from the pin. A figure caption says what to see in it.

### Charts (matplotlib, drawn by the build)

`<figure class="chart" data-chart="2.8-recall"><figcaption>…</figcaption></figure>` with
`book-N/charts/2.8-recall.py`. The script reads data from the pin only:
```python
from chart_style import INK, JADE, LANES, ACTIONS, chart_args, figure, git_json, save
args = chart_args()
data = git_json(args.pin, "results/actor_a/metrics.json")
fig, ax = figure(150, 62)          # width and height in mm
…
save(fig, args.out)
```
A chart that calls our functions first calls `require_pinned_tree(args.pin)` (see
`_tools/test/charts/trust-score.py`). Thin marks, direct labels on a few points, one axis, text in
ink, colour only for lanes or actions. The caption names the source file and keys, and says
"computed by our code at the pinned commit, not measured" when that's what it is.

### Tables, numbers, screenshots

- `<table class="compact">` with `<thead>`; numbers right-aligned with `<td class="num">`.
- A number taken from a file gets checked by the build:
  `<span data-source="common/web_bot_auth.py:40">300</span>` (the text must appear on that line) or
  `<span data-source="results/actor_a/metrics.json#leave_one_framework_out.browser-use.recall" data-round="2">0.02</span>`.
  Use them in every "Numbers" table and wherever a number matters.
- Screenshots: `<figure class="shot"><img src="screenshots/<file>.png" alt="…"><figcaption>…</figcaption></figure>`.
  They come only from a capture script against the private bank (never the attacker site).

## 6. Build and look at your pages

```
cd D:/KYA/docs/learn/_tools
KYA_BOOKS_TREE="C:/Users/tejas/AppData/Local/Temp/claude/s/298220066334/scratchpad/pin-36532bf" KYA_BOOKS_PYLIB="C:/Users/tejas/AppData/Local/Temp/claude/s/298220066334/scratchpad/pylib" D:/KYA/.venv/Scripts/python.exe build.py --book 0 --only 0.2 --png build/png-0.2
```
- `--only` builds only your chapters (several ids allowed) into `_tools/build/`; it draws only
  their diagrams and charts. The full book is built by the coordinator.
- "BUILD STOPPED: …" names the problem (a moved line, a missing capture, a diagram too wide, a
  number that doesn't match its source, a leak). Fix the cause; never loosen a check.
- The leak scan must end with no `error` and no `warn` you can't explain in your report.
- **Look at every page** (`build/png-<id>/page-NNN.png`, with the Read tool): no stranded
  heading, no clipped code or table, no diagram text too small, no half-empty page you could
  avoid. Fix, rebuild, look again.
- A build runs Chromium; run one at a time, and don't run the whole test suite.

## 7. Your report (at most 300 words)

Files written; pages per chapter; captures recorded (names, exit codes); the "Not computed" items;
counts that differ from the docs; anything in the repo that looked wrong (path:line); any hard
rule you stopped at; any component you missed.
