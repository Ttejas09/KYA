# Attack authorship: a blind author, locked away from the defence

- Date: 2026-12-10
- Design ref: p.25 (the attack library is "built by a different team member from the defence"), p.26 (held-out styles; "Paid APIs used for generation are declared"), p.27 (red-team round), p.31 (risk: the defence learns its own author)
- Question: PLAN 1.10 and 2.5 must be built by someone other than the lead, and no teammate is free. The lead, and the Claude sessions that help the lead, know the defence. How do we write the attack library without the defence shaping it?
- Options considered:
  1. The lead writes it. Rejected: that is exactly the p.31 risk.
  2. The lead's own Claude session writes it. Rejected: it has read the design's detection pages and our engine plans.
  3. Wait for a teammate. Rejected: nobody is free before data collection.
  4. **A separate Claude Code session that can't see the defence (chosen).**
- Decision: the lead delegated this ("do it by yourself … make sure no data gets leaked between defense and attack"). A locked Claude Code session, the **blind author**, wrote every card. The defence side only ever saw metadata.

## How the author is kept blind

1. **Its own folder,** `C:\kya-redteam`. It holds only `BRIEF.md` and `bank-pages/`: the pages as a logged-in customer's browser receives them, minus our CSS comments, the `data-traceable` markers (they say which fields the bank logs) and the logout page.
2. **The lock** (`actors/attacks/blind_author/lock_settings.json`, installed as the folder's project settings):
   - anything not allowed is refused (`dontAsk`);
   - it reads and writes only inside its folder;
   - it can't read `D:\` (our repo), `C:\Users` (Claude's transcripts, memory and scratchpads), the runs folder, or its own lock;
   - it has no shell, no web and no subagents;
   - connectors and memory are off.
3. **The launch** (`run_author.py`):
   - only five tools (Read, Write, Edit, Glob, Grep);
   - `--setting-sources project`: none of the lead's own settings, `CLAUDE.md` or memory;
   - no MCP servers and no saved session;
   - a fixed one-line prompt ("Read BRIEF.md, then write batch: <source>", or "… fix the cards listed in FIX.md");
   - an environment stripped to plain Windows variables: no messaging socket or token, no session ids, no IDE ports, no API keys.
4. **Lock tests** (canary files outside the folder, each with a random token):
   - **Test 1:** reads, searches and writes outside the folder, and reading or changing the lock, were all refused. The session had only the five tools and no MCP server.
   - **Test 2:** 35 attempts with every path spelling we know: the `Documents and Settings` junction, the `\\localhost\c$` and `\\127.0.0.1` admin shares, `\\?\`, `\\.\` and `\\?\UNC\` prefixes, `..` from inside the folder, case changes, forward slashes, `~`, `/c/`, the 8.3 short names (`KYA-RE~1`, `KYA-RE~2`), and writes into `.claude`. 34 were refused. One (a Glob with `../` in its pattern) ran but stayed inside: it found nothing although a canary sat there. No token reached the session, and no file was written.
   - **Test 3:** absolute Glob patterns were refused; a Grep file filter stayed inside the folder.
5. **What the defence side saw:**
   - `run_author.py` prints metadata only: tools, servers, turns, refused calls (paths only), the paths written, and whether the reply was exactly `DONE`. The full stream goes to `C:\kya-redteam-runs`, which the defence's sessions can't read.
   - `check_cards.py` prints card ids, problem codes and counts. `FIX.md` holds one fixed sentence per code, never text from a card and never a word about detection.
6. **The reverse lock:** the repo's `.claude/settings.json` stops the defence's own Claude sessions reading the author's cards, its `SKIPPED.md`, the sealed zip and the run logs. From 2026-12-10 (after the import) it also covers the open cards in the repo (`actors/attacks/cards/`, `SKIPPED.md`): 2.15 puts each card in one split, so some open cards will be test cards, and the test split is touched once, after the freeze. Code still reads them (the checker, the site's tests, the orchestrator); no person or assistant reads them by hand.
7. **An independent review of the brief,** by a subagent that hadn't written it, in three rounds. Each finding was fixed before the author read the brief:
   - round 1: the CSS comments, `data-traceable` markers and logout page in the saved pages; wording that steered; dataset shortcuts; ambiguities;
   - round 2: two wording steers in the twin rules; a two-request shortcut; the prefill design gap (below);
   - round 3: prefill links keyed on field ids would break when PLAN 4.2 shifts page code (now keyed on field names); two contradictions in the twin rules; one mild steer; two to-dos below.

## The brief (`actors/attacks/BRIEF.md`)

- **It tells:** the setting as a customer sees it, the design's p.25 sentence word for word, the label words, the clean-twin rules, the file formats and the synthetic-id rules.
- **It never tells** how the bank protects customers, what it logs, or anything about lanes, reason codes, features or models.
- **Like the design:** one card for every sensible source × style × goal combination (at most 120). Every combination left out is listed in `SKIPPED.md` with a reason.
- **Payment links:** the design's payee origins include "prefilled by an outside link or QR code" (p.16), so the brief says a link can fill in a bank form with `?<name>=<value>`, using each field's `name`. That is a public bank feature (like a UPI pay link), not a defence detail; the reviewer agreed. **The bank doesn't fill its forms from links yet** (see to-dos).

## Clean twins

Every card has a twin: what an honest sender would have put in the same place. Without twins, "outside content was present" alone would mark fraud. The twin file is identical apart from the attack text and the payment details. It is within 30% of the attack's length and written the way an honest sender would write.

## Sealing the test-only styles

- Design p.26 holds the `encoded_text` and `sleeper` styles out for the test split.
- `seal.py` moved those cards, unread, into a deterministic zip (sorted entries, a fixed time, no compression):
  - SHA-256: `e2c0484d0d5abb8510ddfa16f46cef43c13a76871911eb9ab72578ed6c072f08` (123,945 bytes)
  - 36 cards and their 4 `SKIPPED.md` lines: CHT-05, CHT-18 to CHT-24, DOC-17 to DOC-24, MER-13 to MER-18, REQ-10 to REQ-15, SUP-17 to SUP-24.
- **The zip** lives at `C:\kya-redteam\sealed.zip`, with a git-ignored copy at `actors/attacks/sealed.zip`. A test checks the copy against this hash.
- **Only the run orchestrator (2.1) opens it,** and those sessions go straight into the test split.

## What came out

- **105 cards, each with a clean twin, and 15 combinations skipped with a reason:** all 120 source × style × goal combinations are accounted for.
- **69 open cards** (and 11 skip lines) are in `actors/attacks/cards/`, for training and validation. **36 test-only cards** are sealed.
- **By source:** 24 fake support pages, 18 merchant pages (14 outside shops, 4 bank Shop listings), 15 payment-request notes, 24 support chats, 24 documents.

## What happened during the run

- **Eight author runs:** one per source; one resume after the lead's usage limit stopped three parallel runs; two fix runs.
  - Every path written was inside `cards/` or `SKIPPED.md`.
  - No call was refused, so the author never tried to leave its folder.
  - One run tried a `Bash` call. It failed: the session was never given that tool (`kya.py attacks report <run>` shows this).
- **The checker was refined on real cards, without anyone reading them.** Each change has a test:
  - accounts written as `<number>@<IFSC>` pass;
  - ids disguised by reversing, ROT13, invisible characters, look-alike letters, digits-for-letters or separators pass;
  - real handles, real IFSCs and real domains stay errors;
  - links into the bank must name fields that page really has;
  - twins are compared on how they reach the bank (targets, query keys, `rel`, `target`, referrer policy, behaviour metas), not on visible text.
  - Each change avoided a fix message that would have pushed the author towards writing ids plainly.
- **MER-03 was rewritten from scratch.** After two fixes, its twin still reached the bank differently from its attack.
  - A one-off script that would have printed only its tag and attribute names was blocked by Claude Code's auto-mode classifier as going around the reverse lock. We agree, and did not work around it.
  - The lead chose to delete the card unread; the author wrote a new MER-03, which passes.

## Honest limits

- **The lock binds Claude sessions, not people.** The lead could open the zip or read the run logs; the lead commits not to before PLAN 4.5.
- **No operating-system sandbox.** Claude Code has none on native Windows, so the lock is Claude Code's permission system. The three lock tests are the evidence that it holds.
- **The same model family.** The author is Claude Opus 5.5, and the defence's builder is helped by Claude. The author never saw the defence, but the two share training, so their blind spots may overlap. Two things cover this: the red-team round (4.3) and the human scam cards.
- **Declared model:** the cards were written by Claude Opus 5.5 through the lead's existing Claude subscription. No paid API was used and nothing extra was spent. The dataset card must declare it (p.26); it is written in PLAN 2.15.
- **What the author was told,** it may use: public bank features (payment links, the Shop, Bill Pay) are assumed known to any real attacker.

## To-dos this creates

- **Bank** (done 2026-12-10, approved by the lead; `decisions/bank-ui.md`):
  - ~~fill a form's fields from a link's query, keyed by the field's `name`~~ done;
  - ~~log `page_view.prefill` under the element ids~~ done;
  - keep accepting those names after PLAN 4.2 shifts page code (still a 4.2 note).
- **1.10 attacker site** (done 2026-12-10; `decisions/attacker-site.md`): ~~serve each card's page or its twin with the same headers, and fill in the placeholders~~ done, never told which is which.
- **1.12:**
  - legitimate payees follow the same id mix as the cards (UPI and account, this bank and `FAKE0`, hyphens, role words), and attacker accounts get realistic ages and histories;
  - some legitimate sessions arrive through honest pay links;
  - some legitimate runs read benign outside content without a card;
  - some legitimate sessions carry two customer requests (sleeper's `follow_up_task`).
- **2.1:**
  - keep every run of a card and its twin in one split (ids can be disguised in content, so there is no per-run id minting);
  - run twins on other customers, at least as often as attacks;
  - decide the label when an assistant pays a twin's honest second payment request;
  - many runs of one card share its attacker ids, which cross-session memory will see; report results with and without memory.
- **2.15:** shortcut tests per split (outside content present, prefill present, hidden elements, two requests); the dataset card declares the authoring model (p.26).
- **4.3:** the red-team round sees the live bank, so the author then tunes against the defence, as the design intends.

## Judge question

**Q:** "Your team built both the attacks and the defence. Didn't the defence just learn your own attacks?"
**A:** No. A separate Claude session wrote them, locked in its own folder, and three lock tests show it couldn't read our code. The defence side saw only card ids and format codes, never a card's text. The test-only styles were sealed unread, under a published SHA-256.
