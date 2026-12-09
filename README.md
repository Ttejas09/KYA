# KYA: Know Your Agent

Real-time detection and trust scoring for AI agents in banking sessions.
Our entry for Problem 2 of the Perfios × Techfest IIT Bombay hackathon, 2026.

## Start here

| You are… | Read |
|---|---|
| New to the project | [docs/PLAN.md](docs/PLAN.md): the plan, the current step, and the **teammate pick-up list** |
| Setting up your laptop to generate data | [docs/guides/RUN_AGENTS_LOCALLY.md](docs/guides/RUN_AGENTS_LOCALLY.md) |
| Working inside a folder | that folder's `AGENTS.md`: its job, its inputs and outputs, and what it must not touch |
| Using an AI coding assistant | [AGENTS.md](AGENTS.md). Assistants read it automatically; Claude Code reads `CLAUDE.md`, which imports it |

## Setup

You need Python 3.13. Then:

```
python kya.py setup
python kya.py test
```

## Team rules

- Work on a branch named `step-<id>-<short-name>`, open a pull request, and wait for the lead to review it.
- Stay inside your task's folder. Changes to `contracts/` go through the lead.
- Use synthetic data only. No real names, account numbers, phone numbers or UPI IDs anywhere.
- Never commit `.env` or any key.

The full submission README, covering the demo and how to reproduce every number, is PLAN step 5.3.
