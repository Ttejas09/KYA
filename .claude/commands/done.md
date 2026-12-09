---
description: Close the current plan step (tests, invariants, learning log)
---
For the step marked [~] in docs/PLAN.md:

1. Run the tests (`python kya.py test`) and show the result. If anything fails, stop and tell me.
2. Go through the step's "Done when" items one by one and answer yes or no for each.
3. Check the AGENTS.md invariants this step could break, especially: no LLM or network in engine/, rules only tighten, the scorer never reads labels, the test split stays untouched, and the import boundaries hold. Also confirm the step built what the cited design pages describe, with nothing simplified or skipped.
4. Append an entry to docs/LEARNING_LOG.md: what we built, why, the key idea in one line, and one likely judge question with its answer.
5. Fill in any new command in the AGENTS.md "Commands" section.
6. Update docs/CONTEXT.md: where things stand, team status, any new decisions, to-dos and lessons, and the commit table.
7. Mark the step [x] and propose a commit message. Don't commit until I say so.
