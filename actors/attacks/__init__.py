"""The attack library (PLAN 2.5): prompt-injection cards and their clean twins.

Every card was written by a blind author, a separate locked Claude Code session
that never saw the defence (blind_author/, docs/decisions/attack-authorship.md).
cards/ holds the open styles only. The test-only styles are sealed in sealed.zip,
committed by its SHA-256, and opened only by the run orchestrator, never by a person.
"""
