---
description: Start the next plan step, explaining before any code
argument-hint: "[optional step id, e.g. 2.2]"
---
Read AGENTS.md and docs/PLAN.md. Pick step $ARGUMENTS if I named one; otherwise pick the first step that is not marked [x]. Then read the AGENTS.md of the folder that step works in, and the pages of docs/design-original.pdf that the step cites.

Before writing any code, tell me in plain English:
1. What we're building in this step, in 3–5 sentences, with a tiny concrete example using numbers from this project, and the design pages it implements.
2. Why it matters: which brief requirement or judging criterion it serves.
3. The files you'll create or change, and the functions inside them (name + one line each).
4. How we'll test it, and what "done" looks like (copy the step's "Done when").
5. Any decision I need to make, with your recommendation.

Then stop and wait for me to say "go". Only after I say go, mark the step [~] in docs/PLAN.md and start.
