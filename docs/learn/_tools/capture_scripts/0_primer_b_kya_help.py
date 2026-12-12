"""Print `python kya.py --help` exactly as kya.py prints it, at the pinned commit.

The books' own script. capture.py runs it inside the private copy of the pin, so the kya.py it
starts is the pinned one. `--help` only prints argparse's help and stops: it reads no .env file,
starts nothing and writes nothing.
"""

import subprocess
import sys

done = subprocess.run(
    [sys.executable, "kya.py", "--help"], capture_output=True, text=True, encoding="utf-8"
)
print((done.stdout + done.stderr).rstrip())
sys.exit(done.returncode)
