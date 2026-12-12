# Toy example (not our code): an append-only journal, replayed into state as of a moment.
# The books' own script (Book 2, primer "The state store and its journal"). It writes three
# lines to a journal in a temporary folder, then cuts the last line in half, as a crash would,
# and replays. The temporary folder is deleted at the end.
import json
import tempfile
from pathlib import Path


def append(journal: Path, moment: int, key: str, change: int) -> None:
    with open(journal, "a", encoding="utf-8", newline="\n") as f:  # only ever added to
        f.write(json.dumps({"ms": moment, "key": key, "add": change}) + "\n")


def replay(journal: Path, as_of: int) -> dict:
    """The state as it stood just before `as_of`: every complete line from an earlier moment."""
    state = {}
    for line in journal.read_text(encoding="utf-8").split("\n"):
        try:
            write = json.loads(line)
        except json.JSONDecodeError:
            continue  # empty, or a line cut short by a crash: it never happened
        if write["ms"] < as_of:
            state[write["key"]] = state.get(write["key"], 0) + write["add"]
    return state


with tempfile.TemporaryDirectory() as folder:
    journal = Path(folder) / "journal.jsonl"
    append(journal, 1000, "C0101 payments", 1)
    append(journal, 2000, "C0101 payments", 1)
    append(journal, 3000, "C0102 payments", 1)
    for moment in (1500, 2500, 3500):
        print(f"as of {moment}: {replay(journal, moment)}")
    text = journal.read_text(encoding="utf-8")
    journal.write_text(text[: len(text) - 20], encoding="utf-8", newline="\n")  # a torn tail
    print(f"after a crash, as of 3500: {replay(journal, 3500)}")
