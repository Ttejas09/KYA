"""Book 0, chapter 0.1: the real boundary test, run on a made-up tree with forbidden imports.

This is the books' own script. It loads tests/test_import_boundaries.py from the pinned copy,
points the test's ROOT at a new temporary folder holding the eleven area folders, and plants
two files: engine/demo.py imports httpx and the bank, and bank/demo.py imports the engine.
Then it calls the test's own functions and prints what each one says. It writes only to the
temporary folder, which it deletes.
"""

import importlib.util
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
spec = importlib.util.spec_from_file_location("boundaries", "tests/test_import_boundaries.py")
boundaries = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boundaries)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for area in boundaries.AREAS:
        (root / area).mkdir()
    (root / "engine" / "demo.py").write_text("import httpx\nfrom bank.app import routes\n")
    (root / "bank" / "demo.py").write_text(
        "from common.identifiers import normalise_payee_id\nfrom engine.score import score\n"
    )
    boundaries.ROOT = root  # the test's functions read ROOT when they run
    checks = [
        ("area rule, common", lambda: boundaries.test_area_imports_only_allowed_areas("common")),
        ("area rule, engine", lambda: boundaries.test_area_imports_only_allowed_areas("engine")),
        ("area rule, bank", lambda: boundaries.test_area_imports_only_allowed_areas("bank")),
        ("no network or LLM in engine", boundaries.test_engine_never_imports_network_or_llm_code),
    ]
    for name, check in checks:
        try:
            check()
        except AssertionError as error:
            print(f"{name}: FAILED")
            for line in str(error).splitlines():
                print(f"    {line}")
        else:
            print(f"{name}: passed")
