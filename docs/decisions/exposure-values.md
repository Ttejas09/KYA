# Exposure values for sessions with no payment amount

- **Date:** 2026-12-09 (corrected the same day from primary sources, PLAN 0.11)
- **Design ref:** p.7 (assumption 7), p.27 (cost sensitivity), p.31 (open question)
- **Question:** the brief's cost matrix prices fraud as a share of the amount (100% / 30% / 10% / ₹0). Sign-up, add-payee and login-only sessions have no amount. What amount, or "exposure", do we use for them?

## What the problem statement says

Nothing on this. Brief p.6 defines the fraud row only as "% of amount" and says teams "may substitute justified values". So we choose the values and justify them.

## Decision

| Session type | Exposure A | Why |
|---|---|---|
| **Add payee** | The customer's own **median transfer amount**, from their history in the state store | Adding a payee moves no money by itself; it sets up the next transfer. The best estimate of that transfer is what this customer usually sends. This is the design's own placeholder, kept. |
| **Sign-up** | **₹93,629** | India's average amount reported per financial-fraud complaint in **2025**, the latest full year: ₹22,495 crore reported, against 24,02,579 financial-fraud complaints on NCRP (official I4C data; see Sources). Fake sign-ups become mule accounts that receive victims' money. Assuming one average victim per fake account keeps the value conservative. |
| **Login-only** | **min(customer's balance, ₹93,629)** | A successful credential-stuffing login is an account takeover. It can cost what an average fraud costs, but never more than the account holds. (This refines the design's "fixed" loss with a balance cap.) |

**Arithmetic:** ₹22,495 crore = ₹2,24,95,00,00,000; divided by 24,02,579 complaints ≈ **₹93,629**.

## What this means in practice

Computed with `common/decision_math.py` from the brief's cost matrix. For a sign-up (A = ₹93,629):

| Fraud probability p | Cheapest action |
|---|---|
| below 0.031% | allow |
| 0.031% to 0.69% | step-up |
| 0.69% to 3.60% | hold |
| 3.60% and above | block |

So almost every sign-up gets at least a step-up. Real banks do the same: identity verification (KYC) at account opening is mandatory in India. Our system reaches that policy from the brief's own cost table, not from a hand-written rule.

## Sensitivity study (reported, design p.27)

- Each value ×0.5 (₹46,814) and ×2 (₹1,87,257).
- **The same official table for 2024:** ₹22,848 crore ÷ 19,18,835 complaints ≈ ₹1,19,072.
- **A low-end alternative:** the average loss per **UPI** fraud incident in FY2024-25, ₹981 crore ÷ 12.64 lakh ≈ ₹7,761 (fraud-prevalence.md).

## What changed, and why it matters

The first version of this file used **₹62,810**. That was ₹22,845.73 crore (2024) divided by **36,37,288 "incidents"**, a count that appeared only in news reports of a July 2025 reply.

Checking the primary source (PLAN 0.11) showed that the government's own table pairs the amount with a different count: **financial-fraud complaints on NCRP**. That count is 19,18,835 for 2024 and 24,02,579 for 2025. We now use the official pairing for the latest full year. The old figure still sits inside our ×0.5 to ×2 sensitivity range, so no conclusion depended on it.

## How to say it to judges

> "Where there's no payment amount, we use the money realistically at risk. For a new payee, that's the customer's own typical transfer. For fake accounts and account takeovers, it's India's official average amount per financial-fraud complaint: ₹93,629 in 2025, from the Home Ministry's I4C data. Our first number came from a mismatched news figure; we caught it when we checked the primary source. Our conclusions hold if the figure is halved or doubled."

## Sources

- **Primary:** PIB release "Cybercrime Reporting and Investigation", Ministry of Home Affairs, posted 11 Feb 2026. A written reply in the Rajya Sabha by MoS Home Affairs Bandi Sanjay Kumar, with the table "As per NCRP & CFCFRMS operated by I4C… Number of financial frauds complaints on NCRP / Amount Reported (₹ In Crore)": 2024: 19,18,835 / 22,848; 2025: 24,02,579 / 22,495. The table notes "Data is dynamic in nature". Read on pib.gov.in on 2026-12-09.
- **Low-end alternative:** UPI fraud FY2024-25, from Lok Sabha Unstarred Question No. 2481, answered 15 Dec 2025 (see [fraud-prevalence.md](fraud-prevalence.md)).
