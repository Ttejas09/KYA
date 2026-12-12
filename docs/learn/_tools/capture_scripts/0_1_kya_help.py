"""Book 0, chapter 0.1: what `python kya.py --help` prints at the pinned commit.

This is the books' own script. It runs exactly that command, with the project's Python, in the
private copy of the pin (the capture's working folder), and prints what kya.py printed. With
--help, argparse prints and stops inside parse_known_args, before kya.py reads any .env file
(kya.py:402-407), and the private copy holds no .env anyway.
"""

import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
done = subprocess.run(
    [sys.executable, "kya.py", "--help"], capture_output=True, text=True, encoding="utf-8"
)
print(done.stdout + done.stderr, end="")
sys.exit(done.returncode)
