# service/: the KYA service process

**Owner:** lead.
**Design refs:** p.5 (read-only, point-in-time state store), p.9 (scoring path vs write-time jobs), p.21–22 (latency, fail-safe, measurement).
**Why it exists:** the state store lives in memory, so one process must own it (`docs/decisions/state-store.md`). This process reads it to score and writes it after sessions end. The engine can't do that job, because the engine may not import `jobs/`. So this small area wires the two together, and the engine stays a pure library.

## What it does

| Endpoint / step | What happens |
|---|---|
| Start-up | Loads the seed files from `data/state/` and replays the journal (`data/state/journal.jsonl`), then loads the models and the reason-code catalogue once |
| `POST /score` | Takes one session log, gets a read-only state view as of the decision time, calls the engine, returns the decision. `scoring_latency_ms` runs from "request body received" to "response ready" (design p.22). Fail-safe: any error gives at least step-up, never allow. |
| `POST /observe` | Takes a finished session log from the bank, runs the after-session updaters in `jobs/`, applies their writes to the store and appends them to the journal. **Not** in the scoring path. |

The contract for all of this is `contracts/STATE_STORE.md`.

## Rules

- **Imports:** `common/`, `engine/` and `jobs/`. Nothing imports `service/`.
- **The scoring path makes no network calls and no disk reads per request.** The journal is written by `/observe` only, outside the scoring path.
- **The engine receives a view.** A view can't write.
- **Labels never reach the service.**
