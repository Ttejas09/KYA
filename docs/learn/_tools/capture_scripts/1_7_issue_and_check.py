"""Book 1, chapter 1.7: issue a mandate, show the file, check it. The books' own script.

Runs our own commands, `python kya.py mandate issue` and `python kya.py mandate check`, exactly as
a reader would, with the running story's terms: customer C0101 lets agent A0007 pay one CityPower
bill a month (golden G02's terms). --seed 7 and --issued-at make the file repeat exactly. Then it
issues the same terms from C0101's second phone (--device 2) and checks that file too: `check`
must find device 2 by itself (a fix from the 1.7 review). Every file goes into a temporary
folder this script makes and deletes; the repo is never written to. kya.py's own echo of the
module it runs (the line starting "  > ") is left out of the output.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
TERMS = [
    "--principal", "C0101", "--agent", "A0007", "--purpose", "utility_bill",
    "--text", "Pay my CityPower bill", "--action", "bill_payment",
    "--max-per-payment", "5000", "--max-per-period", "5000", "--period", "month",
    "--max-per-day", "1", "--category", "utilities", "--payee", "bbps:citypower/123456789",
    "--step-up-above", "3000", "--issued-at", "2026-10-25 10:00", "--seed", "7",
]  # fmt: skip


def run(argv: list[str], folder: Path) -> None:
    done = subprocess.run(
        [sys.executable, "kya.py", *argv], capture_output=True, text=True, encoding="utf-8"
    )
    out = (done.stdout + done.stderr).replace(str(folder), "<temporary folder>")
    print("\n".join(line for line in out.splitlines() if not line.startswith("  > ")))
    print(f"(exit code {done.returncode})\n")


folder = Path(tempfile.mkdtemp(prefix="kya-books-1-7-"))
try:
    first, second = folder / "m.json", folder / "m2.json"
    print("$ python kya.py mandate issue <the terms above> --out <temporary folder>\\m.json")
    run(["mandate", "issue", *TERMS, "--out", str(first)], folder)
    print("The file m.json, as the command wrote it:")
    print(first.read_text(encoding="utf-8"))
    print("$ python kya.py mandate check <temporary folder>\\m.json")
    run(["mandate", "check", str(first)], folder)
    print(
        "$ python kya.py mandate issue <the terms above> --device 2"
        " --out <temporary folder>\\m2.json"
    )
    run(["mandate", "issue", *TERMS, "--device", "2", "--out", str(second)], folder)
    print("$ python kya.py mandate check <temporary folder>\\m2.json")
    run(["mandate", "check", str(second)], folder)
finally:
    shutil.rmtree(folder, ignore_errors=True)
