# <step id> <step title>

Facts only, no prose. Every number and claim carries its source. "not computed" where none exists.

- **Status:** [x] / [~] / [ ] (docs/PLAN.md line N)
- **Built by:** the lead / Teammate 1 / the blind author / the defence side (cite)
- **Pulled forward:** yes / no
- **Design pages:** p.X, p.Y (the design's own words, a short quote per page, from the extracted text)
- **Brief pages:** p.X

## 1. Sources read
- `path` — what it gave

## 2. Commits (oldest first; from `git log` and `git show --stat`)
| commit | subject | main files |

## 3. Files and functions
| file | its job | key functions / classes (name, line) |

## 4. Libraries and tools
| library | what it is | why chosen / what was rejected (source) | licence (source) | pyproject extra | import line as written (path:line) | the 1–2 functions we use |

## 5. Contract versions this step introduced or changed
- 1.x.y — what changed (contracts/CHANGELOG.md line)

## 6. Decisions
### D<step>-<n>: <the question>
- **Kind:** design says (p.X) | we decided (`docs/decisions/<file>.md` §) | the lead chose (CONTEXT §3 item N)
- **Options:**
- **Choice:**
- **Why:**
- **What would have broken with another option:** (source, or "reasoning, not in the docs")
- **Assumption ids:** B…
- **File:**

## 7. Numbers
| number | what it means | source (path:line, JSON key, or a command run in this session) |

## 8. Code excerpts worth showing (each at most ~25 lines)
### <short title>
- **Where:** `path:start-end` at HEAD
- **Anchor:** the exact text of the first line (so the build can find it again)
- **What it shows, line by line:** short plain-English notes

## 9. Tests
- Files and what they prove
- One test worth explaining line by line: `path:start-end`
- How a freeze is enforced (if any)
- Command run (if any) and its real, trimmed output

## 10. Try it
- Command (checked against argparse: file:line) — safe to run? — real output if run (date, commit)

## 11. What went wrong
| problem | how it was found | fix (commit) | the rule we keep now | source |

## 12. Lessons (LEARNING_LOG / CONTEXT §7, with line numbers)

## 13. Status honesty: what is not built, or in progress

## 14. Book material ideas
- **Diagrams:** type (flowchart / sequence / timeline / state / tree / annotated JSON) — one line each
- **Toy example idea** (must be runnable, not our code):
- **Real example from our repo:**
- **Judge asks** (3–5, short honest answers, with sources):
- **Check yourself** (3 questions with answers):
- **Rebuild checklist outline** (numbered; which tests first; how you know it's done):
- **Screenshots needed:**
- **Chart data files:**
- **Estimated pages for this chapter:**

## 15. Not computed (wanted, but no source exists)

## 16. Looks wrong in the repo (report only, never fix)
