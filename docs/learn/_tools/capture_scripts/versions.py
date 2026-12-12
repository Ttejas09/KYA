"""Installed versions of the libraries a chapter names, read from the project's environment."""

import sys
from importlib.metadata import version

sys.stdout.reconfigure(encoding="utf-8")
print(f"Python {sys.version.split()[0]}")
for name in sys.argv[1:]:
    print(f"{name} {version(name)}")
