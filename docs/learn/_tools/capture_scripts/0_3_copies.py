"""Book 0, chapter 0.3: check two edited copies of the example mandate with our own commands.

The books' own script. It writes two copies of contracts/examples/mandate.example.json into a
temporary folder it makes (the repo file is never touched), runs `python kya.py validate
--mandate` and `python kya.py mandate check` on each, prints what they say, and deletes the
folder. "Re-spelled": the same fields in reverse order, indented by 4. "Tampered": both limits
raised from 5,000 to 50,000, which keeps the mandate well formed.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
mandate = json.loads(Path("contracts/examples/mandate.example.json").read_text(encoding="utf-8"))
copies = {
    "respelled": dict(reversed(list(mandate.items()))),
    "tampered": dict(mandate, max_amount_per_txn=50000, max_total_per_period=50000),
}
folder = Path(tempfile.mkdtemp(prefix="kya-books-0-3-"))
try:
    for name, content in copies.items():
        path = folder / f"mandate.{name}.json"
        path.write_text(json.dumps(content, indent=4, ensure_ascii=False) + "\n", "utf-8")
        for command in (["validate", "--mandate"], ["mandate", "check"]):
            shown = f"python kya.py {' '.join(command)} <temporary folder>/{path.name}"
            print(f"$ {shown}")
            done = subprocess.run(
                [sys.executable, "kya.py", *command, str(path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            out = (done.stdout + done.stderr).replace(str(path), f"<temporary folder>/{path.name}")
            print(out.rstrip("\n"))
            print(f"(exit code {done.returncode})")
            print()
finally:
    shutil.rmtree(folder, ignore_errors=True)
