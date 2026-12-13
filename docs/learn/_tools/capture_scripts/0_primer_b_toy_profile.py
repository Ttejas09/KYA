# Toy example (not our code): a customer "profile" computed fairly, from the rows before the
# decision, and with a leak, from every row in the file. The books' own script; it writes nothing.
import sys

sys.stdout.reconfigure(encoding="utf-8")

payments = [  # one customer's payments in time order: (day, payee, rupees)
    (1, "upi:lantern.groceries@okfake", 640),
    (3, "upi:lantern.groceries@okfake", 560),
    (5, "upi:collector-01@okfake", 48000),  # the payment being decided, on day 5
    (6, "upi:collector-01@okfake", 45000),  # the next day: nobody can know this on day 5
]
DECIDED_DAY = 5


def profile(rows):
    paid = {payee for _, payee, _ in rows}
    average = round(sum(rupees for _, _, rupees in rows) / len(rows))
    return f"collector paid before: {'upi:collector-01@okfake' in paid}, average ₹{average:,}"


print("fair  (days 1-4):", profile([row for row in payments if row[0] < DECIDED_DAY]))
print("leaky (all days):", profile(payments))
