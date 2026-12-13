"""Book 1, chapter "The front end and its freeze": the bank's real display filters at work.

This is the books' own script, not project code. It calls the filters in bank/app/display.py,
which the templates use to show money, dates and account numbers. They change only what a
person reads; stored values, form values and the log keep the plain numbers.
"""

from bank.app.display import bank_date, grouped_digits, indian_amount

for amount in (1840, 84500, 150000, 1234567.8):
    print(f"indian_amount({amount!r:>10}) -> {indian_amount(amount)}")
print(f"bank_date('2026-12-08 18:15') -> {bank_date('2026-12-08 18:15')}")
print(f"grouped_digits('500010000101') -> {grouped_digits('500010000101')}")
