# Research brief for the KYA learning books (Phase 1)

You are a researcher for three beginner-friendly PDF books about the KYA repo at `D:\KYA` (Perfios × Techfest IIT Bombay hackathon, Problem 2; finals 15–18 Dec 2026). Book 0 covers Stage 0 (contracts), Book 1 Stage 1 (foundations), Book 2 Stage 2 (minimum version) plus 3.12, 3.17 and 3.20, pulled forward. Readers know basic Python and nothing about web servers, cryptography, ML, testing or leakage. They must be able to defend every part to judges, and rebuild Stages 0–2 from an empty folder.

**This is research only: fact notes, not book prose.** Another session plans and writes the books from your notes, and an independent fact-checker later checks every number against the repo. Precision beats polish. If you can't find a source for something, write "not computed" or "not found", never a guess.

## Output

- One file per assigned id: `D:\KYA\docs\learn\_research\<id>.md` (for example `0.2.md`, `frame.md`), following `D:\KYA\docs\learn\_research\_TEMPLATE.md` (read it first; keep every heading, write "none" where empty). UTF-8.
- Scratch files (scripts, captured output) only under `C:\Users\tejas\AppData\Local\Temp\claude\s\298220066334\scratchpad\research\<your agent id>\`.
- Write nothing anywhere else. Never edit repo files.
- Then reply in at most 300 words: the files you wrote; the 3–5 best diagram ideas; screenshots needed; chart data files; your "not computed" list; anything that looked wrong in the repo; estimated pages per step; any hard rule you had to stop at.

## How to find things

- Start with `docs/CONTEXT.md` (where things stand; decisions in §3; lessons in §7; commits in §8), `AGENTS.md` (rules, the 12 invariants, commands), then `docs/PLAN.md` (find your steps by their `### [x] N.N` headings), `docs/LEARNING_LOG.md` (search for your step ids), the `docs/decisions/` files your steps cite, `docs/decisions/assumptions.md` (A and B ids), and the `AGENTS.md` inside each area folder you cover.
- The design and the brief are PDFs. Their text, with `===== PAGE N =====` markers, is extracted at `C:\Users\tejas\AppData\Local\Temp\claude\s\298220066334\scratchpad\pdftext\design-original.txt` (32 pages) and `...\pdftext\brief.txt` (13 pages). Cite as "design p.14", "brief p.5", and check the cited page really contains the words. Where the repo cites a design page, verify it against the text.
- **Git:** only inside `D:\KYA` (`git -C D:/KYA log --oneline -- <path>`, `git -C D:/KYA show --stat <commit>`). Never from `D:\` (the whole drive is a stray repo).
- **Commands:** `python kya.py <cmd>` from `D:\KYA`; if plain `python` fails, `D:\KYA\.venv\Scripts\python.exe kya.py <cmd>`. Check a command exists in `kya.py`'s argparse (and the area's `__main__.py`) before listing it, and give the file:line where it is defined. For a scratch script that calls our code, run it with `D:\KYA\.venv\Scripts\python.exe` and `cwd` = `D:\KYA`, only for read-only functions, and keep its output.
- **Uncommitted work in the tree:** the lead's contract 1.16.0 (step 2.11) is uncommitted in: `contracts/CHANGELOG.md`, every `contracts/*.schema.json` (version bump only), `contracts/reason_codes.toml` (catalogue 1.2.0: the templates of `AGENT_KEY_MISMATCH` and `AGENT_UNSIGNED` reworded), `contracts/examples/decision.example.json`, `contracts/golden/G06_app_scam_agent_victim/log.json` and `expected.json`, and `simulation/golden/scenarios.py`. Never edit them. Take line numbers and excerpts for these files from HEAD (`git -C D:/KYA show HEAD:<path>`), and note where 1.16.0 changes what you report.
- **Tests:** never run the whole suite (the machine runs out of memory). At most two targeted `python kya.py test -k <name>` runs, only where the output helps explain what a test proves.
- **Servers:** researchers start no server at all (not the bank, the service or the attacker site). The main session takes screenshots later.
- **Guarded paths:** if a read is denied by the permission settings, it is guarded on purpose: stop, don't work around it, and note it in your reply.
- **Counting:** count things (event types, reason codes, features, store items, tests) from the source files yourself, and say how you counted (the command or the file:lines). Don't copy counts from old notes without checking; if a note's count differs from yours, record both.
- **Decisions:** keep "the design says" (page), "we decided" (`docs/decisions/…`) and "the lead chose" (CONTEXT §3 item) apart. Record options, choice, reason, and what would have broken otherwise; mark that last one "reasoning, not in the docs" when no doc says it.
- **Who built it:** Teammate 1 built the bank (1.2–1.6), the bots (2.3) and the bank front end; the blind author wrote the attack cards (2.5); the lead built the rest (CONTEXT §1, §2). Refer to people by role, never by name.
