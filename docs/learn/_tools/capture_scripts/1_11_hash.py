"""Book 1, chapter 1.11: the frozen baseline's fingerprint, checked by hand. Books' own script.

Computes the SHA-256 of evaluation/baselines/rule_based.py with LF line endings, exactly as
evaluation/tests/test_rule_baseline_frozen.py does, and compares it with the hash that test
pins for the file's BASELINE_VERSION. Reads the pinned copy only; writes nothing.
"""

import hashlib
from pathlib import Path

from evaluation.baselines.rule_based import BASELINE_VERSION
from evaluation.tests.test_rule_baseline_frozen import FROZEN_POLICY_SHA256

text = Path("evaluation/baselines/rule_based.py").read_bytes().replace(b"\r\n", b"\n")
actual = hashlib.sha256(text).hexdigest()
print("BASELINE_VERSION:", BASELINE_VERSION)
print("SHA-256 of rule_based.py (LF):", actual)
print("pinned for this version:      ", FROZEN_POLICY_SHA256[BASELINE_VERSION])
print("frozen:", actual == FROZEN_POLICY_SHA256[BASELINE_VERSION])
