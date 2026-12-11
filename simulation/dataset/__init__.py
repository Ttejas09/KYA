"""The dataset builder (PLAN 2.15): from the merged batch in data/ to a cleaned, split dataset.

sources.py   joins each session's log, label, run record or volunteer row into one record
cleaning.py  which sessions are dropped (broken recordings) and what is noted about the rest
"""
