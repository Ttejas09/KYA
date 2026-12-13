# Toy example (not our code): make a brand-new, empty virtual environment in a temporary folder
# and ask it the same three questions as the project's own .venv. The books' own script; the
# temporary folder is deleted at the end.
import os
import subprocess
import sys
import tempfile
from pathlib import Path

QUESTION = (
    "import importlib.util, platform, sys; "
    "print(f'Python {platform.python_version()}, in a box: {sys.prefix != sys.base_prefix}, '"
    "f'jsonschema installed: {importlib.util.find_spec(\"jsonschema\") is not None}')"
)
env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}  # nothing borrowed from outside


def ask(python):
    return subprocess.run([python, "-c", QUESTION], env=env, capture_output=True, text=True).stdout


with tempfile.TemporaryDirectory() as tmp:
    box = Path(tmp, "box")
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", box], check=True)
    fresh = box / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    print("the project's .venv:", ask(sys.executable), end="")
    print("a brand-new venv   :", ask(fresh), end="")
