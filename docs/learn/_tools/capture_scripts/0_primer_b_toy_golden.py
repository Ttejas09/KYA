# Toy example (not our code): a golden is a script whose output is saved as files. A test runs
# the script again and compares, so a file can't drift from its script unnoticed. The books' own
# script; it writes only to a temporary folder, which it deletes.
import json
import tempfile
from pathlib import Path


def render(amount):  # the script: one session -> two files, always the same text
    log = [{"event_id": "e001", "event_type": "transaction", "amount": amount}]
    expected = {"min_action": "allow", "max_action": "allow"}
    return {"log.json": json.dumps(log) + "\n", "expected.json": json.dumps(expected) + "\n"}


def stale(folder, files):  # the freshness test: which saved files differ from the script's?
    return [name for name, text in files.items() if (folder / name).read_text() != text]


with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    for name, text in render(1840).items():  # like `python kya.py golden`: write the files
        (folder / name).write_text(text, newline="\n")
    print("script as saved:", stale(folder, render(1840)) or "every file fresh")
    print("script edited  :", stale(folder, render(1480)) or "every file fresh")
