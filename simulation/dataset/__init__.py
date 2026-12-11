"""The dataset builder (PLAN 2.15): from the merged batch in data/ to a cleaned, split dataset.

sources.py   joins each session's log, label, run record or volunteer row into one record
cleaning.py  which sessions are dropped (broken recordings) and what is noted about the rest
splits.py    each kept session's split (runs: the plan's window; volunteers: by customer group),
             and the leave-one-framework-out folds
checks.py    what must hold before a split is frozen: contracts, label against log, held-out
             sessions only in test, cards and volunteer groups in one split
"""
