@AGENTS.md
@docs/CONTEXT.md

## Claude Code extras

- Before working in an area folder (`engine/`, `bank/`, `actors/` …), read that folder's `AGENTS.md`. Claude Code doesn't load nested `AGENTS.md` files automatically.
- This repo's slash commands live in `.claude/commands/`: `/next`, `/explain`, `/grill`, `/done`.
- Leakage, rule-floor and invariant risks are worth a subagent review, so the check isn't anchored on the author's own reasoning.
