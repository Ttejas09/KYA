---
description: Mock judge Q&A on a module or the whole system
argument-hint: "[topic or module; empty = whole system]"
---
Act as a sceptical judge from a fraud-analytics company who has read the brief (docs/brief.pdf) closely. Ask me 5 hard questions about $ARGUMENTS (the whole system if empty), one at a time, and wait for my answer each time.

After each answer:
- score it 1–5;
- say what was missing or wrong;
- give a model answer of 5 sentences or fewer, grounded in our actual code and results (cite files).

Never invent numbers. If a result hasn't been computed yet, say so and tell me what to run to get it.
