# The KYA learning books

Three PDF books about this repository, for readers who know basic Python and nothing else:

| Book | Covers | PDF |
|---|---|---|
| 0: Contracts | Stage 0, steps 0.1–0.12 | `KYA-Book-0-Contracts.pdf` |
| 1: Foundations | Stage 1, steps 1.1–1.12 | `KYA-Book-1-Foundations.pdf` |
| 2: Minimum version | Stage 2, steps 2.1–2.15, with 3.12, 3.17 and 3.20 pulled forward | `KYA-Book-2-Minimum-version.pdf` |

They describe the repository **at one commit, the pin** (`_tools/pin.txt`). Every code excerpt is
read from that commit when a book is built, every number is checked against the file it cites, and
every command's output in a "Try it" box was recorded by running the command against a private
copy of that commit.

## Rebuild a book

From `docs/learn/_tools/`, with the project's virtual environment:

```
../../../.venv/Scripts/python.exe build.py --book 0          # or 1, 2
../../../.venv/Scripts/python.exe build.py --book 1 --only 1.9 --png build/png   # one chapter, with page images
```

The build is offline. It draws any changed diagram (Mermaid) or chart (matplotlib), assembles the
chapters, fills every marker from the pinned commit, runs the leak scan, lays out the pages
(Paged.js in Chromium), prints the PDF, repairs the bookmarks and checks the fonts and bookmarks.
It stops with "BUILD STOPPED: …" and the reason when anything is wrong: a moved code line, a
missing capture, a number that no longer matches its source, a diagram whose text would print
under 7 pt, or a leak.

- **Page images** (`--png`) need PyMuPDF, which is AGPL and never a project dependency. Install it
  outside the repo (`pip install --target <folder> pymupdf`) and set `KYA_BOOKS_PYLIB=<folder>`.
- **Captures** are recorded with `capture.py <name>` (`capture.py --list` lists them). Each runs in
  a private copy of the pin made with `git archive` from an allowlist of paths that never names the
  blind attack folders or the run folders (`capture.py`, `PINNED_PATHS`). Set `KYA_BOOKS_TREE` to
  choose where that copy lives. A capture may start a private bank on a free port between 8600 and
  8699, in record mode, logging to a temporary folder; it stops the bank itself.
- **Charts that call our code** run inside the same private copy.
- `_tools/node_modules/` is needed only to refresh `_tools/vendor/` (`npm install`, then copy
  `pagedjs/dist/paged.polyfill.js` and `mermaid/dist/mermaid.min.js`). The build reads `vendor/`.

## Folders

| Folder | What |
|---|---|
| `book-0/`, `book-1/`, `book-2/` | `book.toml` (chapter order), `chapters/*.html`, `diagrams/*.mmd` (+ drawn `.svg`), `charts/*.py` (+ drawn `.svg`), `screenshots/` |
| `_captures/` | recorded command output: command, commit, date, exit code, then the output |
| `_research/` | the fact notes the books were written from (leads, re-checked at the pin) and `_ISSUES.md`, what looked wrong in the repo |
| `_tools/` | `build.py`, `capture.py`, `checks.py` (leak scan, PDF checks, page images), `backmatter.py` (glossary and indexes collected from the chapters), `components.md` (the writers' guide), `captures/*.toml`, `capture_scripts/`, `shared/` (CSS, icons, Mermaid theme, chart style), `fonts/`, `vendor/` |
| `BOOKS_PLAN.md` | the plan the books were written to |

## Tools and their licences

| Tool | Version | Licence | Used for |
|---|---|---|---|
| Paged.js | 0.4.3 (`_tools/vendor/paged.polyfill.js`, licence in `vendor/LICENSE-pagedjs.md`) | MIT | pages, running heads, page numbers |
| Mermaid | 12.4.1 (`_tools/vendor/mermaid.min.js`, licence in `vendor/LICENSE-mermaid`) | MIT | diagrams, drawn to SVG ahead of time |
| Playwright for Python, with its Chromium | 1.65.3 (in the project's `.venv`) | Apache-2.0 | printing the PDF, drawing diagrams, screenshots |
| matplotlib | 3.11.2 (`.venv`) | matplotlib licence (PSF-based) | charts |
| Pygments | 2.21.0 (`.venv`) | BSD-2-Clause | code highlighting |
| pypdf | 6.16.2 (`.venv`) | BSD-3-Clause | bookmark repair, font and bookmark checks |
| IBM Plex Sans, Serif and Mono | copied from `bank/app/static/fonts/` | SIL OFL 1.1 (`_tools/fonts/OFL-LICENSE.txt`) | all text |
| PyMuPDF | 2.2 (outside the repo, through `KYA_BOOKS_PYLIB`) | AGPL-3.0 | page images for the visual check only |
| Node and npm | 22.12.0 and 10.9.0 | MIT and Artistic-2.0 | the one-time `npm install` |

None of these is a project dependency: `pyproject.toml` is unchanged. Playwright, matplotlib,
Pygments and pypdf were already in the project's environment through its extras.
