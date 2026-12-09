# Exposure values for sessions with no payment amount

- **Date:** 2026-12-09
- **Design ref:** p.7 (assumption 7), p.27 (cost sensitivity), p.31 (open question)
- **Question:** The brief's cost matrix prices fraud as a share of the amount (100% / 30% / 10% / ₹0). Sign-up, add-payee and login-only sessions have no amount. What amount, or "exposure", do we use for them?

## What the problem statement says

Nothing on this. Brief p.6 defines the fraud row only as "% of amount" and says teams "may substitute justified values". So we choose the values and justify them.

## Decision

| Session type | Exposure A | Why |
|---|---|---|
| **Add payee** | The customer's own **median transfer amount**, from their history in the state store | Adding a payee moves no money by itself; it sets up the next transfer, and the best estimate of that transfer is what this customer usually sends. The value is personal and comes from data, not an invented constant. This is the design's own placeholder, kept. |
| **Sign-up** | **₹62,810** | India's average loss per financial cyber-fraud incident in 2024: ₹22,845.73 crore lost across 36,37,288 incidents reported on NCRP and CFCFRMS (Minister of State for Home Affairs, Lok Sabha written reply, 22 July 2025). Fake sign-ups become mule accounts that receive victims' money. Assuming just one average victim per fake account keeps the value conservative. |
| **Login-only** | **min(customer's balance, ₹62,810)** | A successful credential-stuffing login is an account takeover. It can cost what an average fraud costs, but never more than the account holds. |

Arithmetic: ₹22,845.73 crore = ₹2,28,45,73,00,000; divided by 36,37,288 incidents ≈ **₹62,810**.

## What this means in practice

These figures come straight from the brief's cost matrix. For a sign-up (A = ₹62,810):

| Fraud probability p | Cheapest action |
|---|---|
| below 0.045% | allow |
| 0.045% to 1.02% | step-up |
| 1.02% to 5.28% | hold |
| 5.28% and above | block |

So almost every sign-up gets at least a step-up. Real banks do the same: identity verification (KYC) at account opening is mandatory in India. Our system reaches that policy from the brief's own cost table, not from a hand-written rule, which makes a good point to make to judges.

## Sensitivity study (reported, design p.27)

- Each value ×0.5 and ×2.
- A low-end alternative: the average loss per **UPI** fraud incident in FY2024-25, ₹981 crore ÷ 12.64 lakh ≈ **₹7,761** (Minister of State for Finance, Parliament, December 2025).

## How to say it to judges

> "The brief prices fraud as a share of the amount. Where there's no amount, we use the money realistically at risk. For a new payee, that's the customer's own typical transfer. For fake accounts and account takeovers, it's India's official average loss per cyber-fraud incident, ₹62,810 in 2024. We also show that our conclusions hold if that figure is halved or doubled."

## Sources

- Lok Sabha written reply, MoS Home Affairs, 22 July 2025, as reported by [YourStory](https://yourstory.com/2025/07/citizens-lost-over-rs-22845-cr-to-cyber-criminals-in-2024), [Scroll](https://scroll.in/latest/1084796/indians-lost-rs-22845-crore-to-cyber-fraud-in-2024-a-206-rise-from-previous-year-centre) and [The Week (PTI)](https://www.theweek.in/wire-updates/business/2025/07/22/del23-lsq-cyber-fraud.html).
- UPI fraud FY2024-25 (12.64 lakh incidents, ₹981 crore), MoS Finance reply, December 2025, as reported by [YourStory](https://yourstory.com/2025/12/upi-frauds-peak-in-fy24-show-signs-of-decline-parliament-data).
- **To do before the report (PLAN 0.11):** find the original Lok Sabha replies on sansad.in or the PIB release and cite those instead of news reports. Outlets print the incident count with different digit grouping, so confirm the exact number.
