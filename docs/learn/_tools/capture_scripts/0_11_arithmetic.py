"""Chapter 0.11: the exposure and prevalence arithmetic, recomputed from the official inputs.

The books' own script. Inputs are the figures written in docs/decisions/exposure-values.md and
fraud-prevalence.md (crore = 10^7, lakh = 10^5). The bands at the end come from our pinned
common/decision_math.py, the same function the engine decides with.
"""

import sys

from common.decision_math import cost_optimal_action, trust_score
from common.reason_codes import format_inr

sys.stdout.reconfigure(encoding="utf-8")
CRORE, LAKH = 10**7, 10**5

# 2025 sign-up exposure: amount reported / financial-fraud complaints on NCRP (MHA, 11 Feb 2026)
signup = 22_495 * CRORE / 24_02_579
print(
    f"2025: 22,495 crore / 24,02,579 complaints = {signup:,.2f} -> Rs {format_inr(round(signup))}"
)
print(f"  x0.5 = {signup * 0.5:,.2f}    x2 = {signup * 2:,.2f}    2 x 93,629 = {2 * 93_629:,}")

old = 22_845.73 * CRORE / 36_37_288  # the first value: amount over a news "incidents" count
print(f"old:  22,845.73 crore / 36,37,288 incidents = Rs {format_inr(round(old))}")
year_2024 = 22_848 * CRORE / 19_18_835
print(f"2024: 22,848 crore / 19,18,835 complaints = Rs {format_inr(round(year_2024))}")
upi_loss = 981 * CRORE / (12.64 * LAKH)
print(f"UPI:  981 crore / 12.64 lakh incidents = Rs {format_inr(round(upi_loss))}")

# Real-world prevalence: UPI fraud incidents / UPI transactions, FY2024-25
rate = 12.64 * LAKH / (18_586.60 * CRORE)
print(f"prevalence: 12.64 lakh / 18,586.60 crore = {rate:.8f} = {rate * 100:.5f}%")
print(f"  about 1 in {format_inr(round(1 / rate))}")

# Where the cheapest action changes for a sign-up (A = Rs 93,629), found by bisection
A = 93_629.0
print(f"cheapest action for A = Rs {format_inr(A)}:")
low = 1e-9
for _ in range(3):
    action, high = cost_optimal_action(low, A), 1.0
    for _ in range(80):
        middle = (low + high) / 2
        low, high = (middle, high) if cost_optimal_action(middle, A) == action else (low, middle)
    print(
        f"  {action:<8} up to p = {high:.6f} ({high * 100:.3f}%), then {cost_optimal_action(high, A)}"
    )
    low = high
p_today = 0.5  # fusion is not built at the pin, so every decision carries p = 0.5
print(
    f"at p = {p_today} (no fusion yet): {cost_optimal_action(p_today, A)}, score {trust_score(p_today)}"
)
