# Payee identifiers: one spelling per payee, IFSC in upper case

- **Date:** 2026-12-09 (decided by the lead in PLAN step 1.1)
- **Design ref:** p.11 (payee binding: biller plus consumer number, UPI ID, or account plus IFSC), p.16 ("Identifiers are normalised (UPI ID lower-cased, account plus IFSC joined)")
- **Question:** what exactly is the normalised spelling of each payee id? In particular, is the IFSC upper or lower case? Before 1.1 the bank wrote it in upper case (`acct:12345@KYAB0000101`), while the contract examples and goldens used lower case (`acct:…@fake0000123`).

## Options considered

1. **Everything lower case,** IFSC included. One rule for the whole id, and the contract files stay unchanged.
2. **IFSC upper case,** everything else as the design says. It matches how banks and RBI print IFSC codes and what the bank already writes. `EVENTS.md` and golden G05 change.

## Decision

**Option 2.** The rules, in `common/identifiers.py`:

| Scheme | Example | Rule |
|---|---|---|
| `upi` | `upi:ramesh@okfake` | the UPI ID, lower-cased (p.16) |
| `acct` | `acct:50100012345678@FAKE0000123` | account digits, `@`, the IFSC upper-cased (p.16 "joined") |
| `bbps` | `bbps:citypower/123456789` | biller id lower-cased, `/`, consumer number upper-cased |
| `merchant` | `merchant:m-0042` | the merchant id, lower-cased |

- **In one line:** names people type online (UPI IDs, our biller and merchant ids) are lower case; codes printed on paper (IFSC, consumer numbers) are upper case.
- **Spaces** around a value are always trimmed. Spaces *inside* a value are removed only from account and consumer numbers, which people type in groups ("5010 0012 3456"); hyphens are also removed from account numbers. Anywhere else a space inside is **refused**: joining `ramesh k@bank` into `rameshk@bank` could silently turn one payee into a different, valid one. (Corrected on 2026-12-09: the first version removed every space; the bank's own test caught it.)
- **The IFSC shape** is checked: 11 characters, 4 letters for the bank, then `0`, then 6 for the branch. Source: RBI, NEFT FAQ, question 4, "What is Indian Financial System Code?" (https://www.rbi.org.in/commonman/english/scripts/FAQs.aspx?Id=274, checked 2026-12-09).
- **The UPI ID shape** (`handle@provider`, letters, digits, `.`, `-`, `_`) is our rule for synthetic data, not NPCI's full grammar.
- Anything that can't be a payee raises `ValueError`, so a malformed id never silently matches, or fails to match, a real one.

## Why

- It matches what the bank already writes and how an IFSC is printed, so a value pasted from a bank statement already has the stored spelling.
- Matching never depends on casing anyway: both sides always go through the same functions.
- **Cost:** `EVENTS.md`'s example and golden G05's scam account change to upper case (contract 1.9.0).

## Follow-up

The bank still builds payee ids with its own `format_payee_id` (`bank/rails/rails.py`). For today's seed data its output matches these rules, but it doesn't upper-case consumer numbers, remove spaces inside values, or check shapes. It should call `common/identifiers.py` instead (a carried-forward to-do for Teammate 1, or part of PLAN 1.9).
