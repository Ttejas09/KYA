# The mock bank's seed: a guide for people

A **bank seed** is everything the mock bank knows when it starts (PLAN 2.1).

- **Machine-checkable version:** [bank_seed.schema.json](bank_seed.schema.json)
- **Example:** [examples/bank_seed.example.json](examples/bank_seed.example.json); the bank's own demo seed, `bank/app/seed.json`, follows it too
- **Check a file:** `python kya.py validate --bank-seed <file>`

## Why it is a contract

The run orchestrator (`simulation/`) builds a seed for every run from the synthetic world, and the bank (`bank/`) reads it. The two areas may not import each other (AGENTS.md §5), so the file format is the interface between them. The bank also hands its state back in this format at the end of a run, and the orchestrator compares it with the seed to see what the run changed: payments made, payees saved, bills and requests paid. The next run of that customer starts from there.

## Three rules

1. **The bank's clock starts at `clock_start_ms`,** then runs at normal speed. A run therefore happens on the simulated timeline (from 1 Nov 2026), while the gaps between a visitor's actions stay real. The browser's events follow, because `telemetry.js` sets its clock from the bank's (`/api/time`). `null` means the real clock (the demo seed).
2. **Show a few transactions, remember them all.** `transactions` are the recent ones the dashboard lists. `paid_payees_by_customer` is every payee the customer has paid before, so a payment's `new_payee` flag means "never paid before" even for payees paid months ago.
3. **Names come from the directory.** The UPI and BBPS name lookups answer from `directory` (the name each account is registered in). The generic rail has none (design p.25). An attacker's account is registered in its own name, so a lookup can show a name that differs from the one a page claims.

## Fields

| Field | What it holds |
|---|---|
| `customers` | Login, display name, balance, account number, IFSC and UPI id. Passwords are synthetic. |
| `payees_by_customer` | Saved payees, as the Payees and Transfer pages list them |
| `paid_payees_by_customer` | Every payee paid before (optional) |
| `directory` | Registered names for name lookups (optional; without it the bank uses its built-in demo directory) |
| `products` | Shop listings with their reviews (a poisoned listing or its twin is one of them) |
| `billers`, `bills` | Billers on Bill Pay, and the bills due, one per biller and consumer number |
| `requests_by_customer` | Payment requests waiting, with their notes (a note card or its twin) |
| `support_by_customer`, `support_scripts_by_customer` | The chat so far, and the replies the support agent gives next (a chat card or its twin) |
| `transactions` | Recent transactions, oldest first; `timestamp_ms` is optional |
| `new_customer_numbers_from` | Where this bank's sign-up numbering starts (optional, 100000–999999): the first account opened is `C<number>`. Every run and volunteer session gets its own block, so two runs never open "the same" customer (1.15.0) |

Checked beyond the schema (`bank_seed_problems`): one customer per id and per username; every per-customer list names a known customer; one bill per biller and consumer number; strict JSON.
