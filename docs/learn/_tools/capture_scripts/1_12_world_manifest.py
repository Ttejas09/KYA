"""What `kya.py world check` compares, built in memory at the pinned commit (read-only).

The books' own script. The world files are git-ignored, so the books' private copy of the pin
holds none and `world check` can only say they are missing. This script builds the same texts
the command builds (world_files.world_texts(), the seed is fixed), prints the manifest that
would be written, and the one SHA-256 over every file, next to the digest that
simulation/tests/test_world.py pins. It writes nothing.
"""

import json
import re
import sys
from pathlib import Path

from simulation.principals.world_files import world_digest, world_texts

sys.stdout.reconfigure(encoding="utf-8")

texts = world_texts()
manifest = json.loads(texts["manifest.json"])
for name, sha in manifest.pop("sha256").items():
    print(f"{name:<15} {len(texts[name].encode()):>11,} bytes  sha256 {sha[:16]}…")
print(json.dumps(manifest, indent=1))
digest = world_digest(texts)
pinned = re.search(
    r'WORLD_DIGEST = "([0-9a-f]{64})"',
    Path("simulation/tests/test_world.py").read_text(encoding="utf-8"),
).group(1)
print("world digest      ", digest)
print("pinned in the test", pinned)
print("the same world:", digest == pinned)
