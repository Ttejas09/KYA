# Real-world fraud prevalence for re-weighting cost per 1,000 sessions

- **Date:** 2026-12-09
- **Design ref:** p.7 (assumption 8), p.27 (cost sensitivity), p.31 (open question)
- **Question:** Our dataset has far more fraud than real life, on purpose, so the models see enough examples. What real-world fraud rate do we re-weight the cost results to?

## What the problem statement says

The brief asks for expected cost per 1,000 sessions under the cost matrix (p.6), but gives no real-world rate. The design says to report the cost at dataset prevalence **and** re-weighted to a stated real-world rate (p.7).

## Decision

**0.00068%, about 1 fraud in every 1,47,000 payments.**

| Input | Value | Source |
|---|---|---|
| UPI fraud incidents, FY2024-25 | 12.64 lakh | MoS Finance (Pankaj Chaudhary), reply in Parliament, December 2025 |
| UPI transactions, FY2024-25 | ≈ 18,586 crore | NPCI data, as reported by Mint and others |
| Rate | 12,64,000 ÷ 1,85,86,00,00,000 ≈ **0.00068%** | |

**Why this source:**
1. It's Indian, and our main payment rail is UPI-style.
2. It's an official government figure tabled in Parliament.
3. It's the latest complete financial year.

**Its limits, stated openly:**
- It counts only *reported* fraud, so the true rate is higher.
- It covers all UPI payments, not payments made by AI agents. No official fraud rate for agent payments exists yet, so we don't invent one. Instead we show the whole curve (below).
- The RBI publishes a separate count of digital-payment frauds that changed after the revised Master Directions of 15 July 2024. We use the Finance Ministry's UPI count, which is consistent across years.

## How we report it

1. **Headline (brief):** cost per 1,000 sessions at the dataset's own fraud rate.
2. **Re-weighted:** the same decisions, with genuine sessions weighted by (1 − π_real) / (1 − π_data) and fraud sessions by π_real / π_data.
3. **As deployed:** a real bank would also correct the model's probabilities for the lower base rate (the "prior-shift correction"). On our points scale this is one constant: every session's log-odds moves by log(odds_real ÷ odds_data). The actions are then re-chosen with the same cost formula.
4. **Sweep chart:** cost per 1,000 for allow-all, the rule baseline, "block every agent" and the full system, at fraud rates of 0.00068%, 0.01%, 0.1%, 1%, 10% and the dataset rate. The chart marks the **break-even rate** above which KYA saves money.

## What to expect, and be ready to explain

At 1 in 1.47 lakh, fraud is so rare that friction dominates the cost: every genuine customer who gets a step-up costs ₹20. Allow-all is cheap at that rate. A system only wins there if it adds almost no friction to genuine sessions.

This is exactly why the design puts deterministic guarantees first and lets the model only tighten. Rule floors still stop every mandate breach and bad signature at any fraud rate, because they don't depend on probability. The sweep chart shows where the full system pays for itself, so judges can read off the cost at any fraud rate they believe applies to agent payments.

## How to say it to judges

> "Our data is fraud-heavy on purpose, so the models can learn. To show real-world economics, we re-weight to India's official UPI fraud rate for FY2024-25, about 1 in 1.47 lakh payments, and correct the model's probabilities for that base rate. There's no official figure for agent payments yet, so we show the full curve rather than guess one."

## Sources

- UPI fraud FY2024-25: [YourStory, Dec 2025 (Parliament data)](https://yourstory.com/2025/12/upi-frauds-peak-in-fy24-show-signs-of-decline-parliament-data); also [Moneylife](https://moneylife.in/article/upi-frauds-27-lakh-cases-worth-rs2145-crore-registered-in-30-months-govt/75709.html).
- UPI volume FY2024-25: [Angel One (RBI/NPCI data)](https://www.angelone.in/news/economy/upi-dominates-digital-payments-hits-84-share-in-fy25) and [Business Standard, Apr 2025](https://www.business-standard.com/finance/news/upi-value-hits-record-rs-24-77-trillion-in-march-marks-new-high-in-fy25-125040100744_1.html).
- **To do before the report (PLAN 0.11):** replace the news citations with the original Parliament reply (sansad.in) and NPCI's monthly UPI statistics, and recompute the rate from those.
