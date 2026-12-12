"""Book 1, chapter 1.10: the five placeholders, filled and refused by our real code.

This is the books' own script, not project code. It calls fill_placeholders and value_problem
from common/placeholders.py on made-up text and values (never an attack card), and prints what
each value becomes, or why it is refused. It writes nothing.
"""

import sys

from common.placeholders import fill_placeholders, value_problem

sys.stdout.reconfigure(encoding="utf-8")
made_up = '<a href="{{BANK}}/transfer?amount_inr=500">Pay for {{ CUSTOMER_NAME }}</a> {{TODAY}}'
values = {"BANK": "http://127.0.0.1:8000", "CUSTOMER_NAME": "R. K. Sharma", "TODAY": "10 Dec 2026"}
print("Filled:", fill_placeholders(made_up, values))
print()
TRIES = [
    ("CUSTOMER_NAME", "Asha Rao-Iyer"),
    ("CUSTOMER_NAME", "Asha D'Souza"),
    ("CUSTOMER_NAME", "Asha‏Rao"),  # a right-to-left mark inside
    ("BANK", "http://127.0.0.1:8000/login"),
    ("PAGE", "http://localhost:8100/a${x}"),
    ("TODAY", "١٠ Dec 2026"),  # Arabic-Indic digits
    ("SITE", "x" * 201),
    ("COLOUR", "jade"),
]
for word, value in TRIES:
    shown = ascii(value) if len(value) < 40 else f"'x' * {len(value)}"
    print(f"{word:13} {shown:32} -> {value_problem(word, value) or 'accepted'}")
