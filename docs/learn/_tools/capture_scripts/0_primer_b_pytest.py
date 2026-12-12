"""Run pytest, then ruff, on the toy test file 0_primer_b_toy_paise.py, as a reader would.

The books' own script. It copies the toy to a new temporary folder as test_paise.py, runs
`python -m pytest test_paise.py` there, then adds an import nothing uses (`import os`) to the copy
and runs `python -m ruff check` with our rules (pyproject.toml: line length 100; E, F, I, B, UP).
The temporary folder's path is printed as <temporary folder>; nothing else is changed.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
TOY = Path(__file__).with_name("0_primer_b_toy_paise.py")


def run(*command: str, folder: Path) -> None:
    print(">", " ".join(["python", *command[1:]]))
    done = subprocess.run(command, cwd=folder, capture_output=True, text=True, encoding="utf-8")
    print((done.stdout + done.stderr).replace(str(folder), "<temporary folder>").rstrip())
    print(f"(exit code {done.returncode})\n")


with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp).resolve()
    test_file = folder / "test_paise.py"
    shutil.copy(TOY, test_file)
    run(sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "test_paise.py", folder=folder)
    test_file.write_text("import os\n\n\n" + TOY.read_text(encoding="utf-8"), encoding="utf-8")
    rules = "--no-cache --output-format concise --line-length 100 --select E,F,I,B,UP".split()
    run(sys.executable, "-m", "ruff", "check", *rules, "test_paise.py", folder=folder)
