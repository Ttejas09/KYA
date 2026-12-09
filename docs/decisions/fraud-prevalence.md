# Real-world fraud prevalence for re-weighting cost per 1,000 sessions

- **Date:** 2026-12-09 (sources upgraded to primary, PLAN 0.11)
- **Design ref:** p.7 (assumption 8), p.27 (cost sensitivity), p.31 (open question)
- **Question:** our dataset has far more fraud than real life, on purpose, so the models see enough examples. What real-world fraud rate do we re-weight the cost results to?

## What the problem statement says

The brief asks for expected cost per 1,000 sessions under the cost matrix (p.6), but gives no real-world rate. The design says to report the cost at dataset prevalence **and** re-weighted to a stated real-world rate (p.7).

## Decision

**0.00068%: about 1 fraud in every 1,47,046 UPI transactions (FY2024-25).**

| Input | Value | Source |
|---|---|---|
| UPI fraud incidents, FY2024-25 | 12.64 lakh (₹981 crore involved) | Lok Sabha Unstarred Question No. 2481, answered 15 Dec 2025 by MoS Finance Pankaj Chaudhary |
| UPI transactions, FY2024-25 | 18,586.60 crore (₹260.56 lakh crore) | PIB Release ID 2286608, Ministry of Finance, 20 Jul 2026: a written Lok Sabha reply by MoS Finance Pankaj Chaudhary; table "UPI transactions during the last five financial years" (NPCI data) |
| **Rate** | 12,64,000 ÷ 1,85,86,60,00,000 ≈ **0.00068%** | |

**Why this source:**
1. It's Indian, and our main payment rail is UPI-style.
2. Both numbers come from the Finance Ministry's replies in Parliament.
3. FY2024-25 is the latest financial year with **both** a full-year fraud count and a full-year volume. For FY2025-26, only a partial fraud count to November 2025 has been published.

**Its limits, stated openly:**
- It counts only *reported* fraud, so the true rate is higher.
- It covers all UPI payments, not payments made by AI agents. No official fraud rate for agent payments exists yet, so we don't invent one. Instead we show the whole curve (below).
- The RBI publishes a separate count of digital-payment frauds that changed after the revised Master Directions of 15 July 2024. We use the Finance Ministry's UPI count.

## How we report it

1. **Headline (brief):** cost per 1,000 sessions at the dataset's own fraud rate.
2. **Re-weighted:** the same decisions, with genuine sessions weighted by (1 − π_real) / (1 − π_data) and fraud sessions by π_real / π_data.
3. **As deployed:** a real bank would also correct the model's probabilities for the lower base rate (the "prior-shift correction"). On our points scale this is one constant: every session's log-odds moves by log(odds_real ÷ odds_data). The actions are then re-chosen with the same cost formula.
4. **Sweep chart:** cost per 1,000 for allow-all, the rule baseline, "block every agent" and the full system, at fraud rates of 0.00068%, 0.01%, 0.1%, 1%, 10% and the dataset rate. The chart marks the **break-even rate** above which KYA saves money.

## What to expect, and be ready to explain

At 1 in 1.47 lakh, fraud is so rare that friction dominates the cost: every genuine customer who gets a step-up costs ₹20. Allow-all is cheap at that rate. A system only wins there if it adds almost no friction to genuine sessions.

This is exactly why the design puts deterministic guarantees first and lets the model only tighten. Rule floors still stop every mandate breach and bad signature at any fraud rate. The sweep chart shows where the full system pays for itself, so judges can read off the cost at any fraud rate they believe applies to agent payments.

## How to say it to judges

> "Our data is fraud-heavy on purpose, so the models can learn. To show real-world economics, we re-weight to India's official UPI fraud rate for FY2024-25, about 1 in 1.47 lakh transactions, from the Finance Ministry's own Lok Sabha replies, and correct the model's probabilities for that base rate. There's no official figure for agent payments yet, so we show the full curve rather than guess one."

## Sources

- **Volume (primary, read on pib.gov.in on 2026-12-09):** PIB Release ID 2286608, "UPI transactions grow 24,162 Cr in Volume and 314 lakh Cr in Value in FY 2025-26", posted 20 Jul 2026.
- **Fraud count (primary):** Lok Sabha Unstarred Question No. 2481, answered 15 Dec 2025, Ministry of Finance (Department of Financial Services). The official PDF is in the Lok Sabha e-library (eparlib.sansad.in, item 123456789/3018042). That site didn't respond from our network, so **someone should open it in a browser once to confirm the 12.64 lakh / ₹981 crore row**. The same figures are reported by [YourStory](https://yourstory.com/2025/12/upi-frauds-peak-in-fy24-show-signs-of-decline-parliament-data) and [Free Press Journal](https://www.freepressjournal.in/tech/india-reports-805-crore-upi-fraud-till-nov-fy26-amid-rising-digital-payments).
