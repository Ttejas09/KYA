"""The rule-based baseline is frozen (design p.27: "defined before seeing test results").

Three locks, so it can't drift once results exist:

1. The policy file's bytes are pinned. Changing even a comment fails here until
   BASELINE_VERSION is bumped, the new hash is added below and the reason is written into
   docs/decisions/rule-baseline.md. Git history shows the first freeze predates any data.
2. The baseline's answer on each golden session is pinned. These were written down from the
   rules before the code was first run on the goldens.
3. Where the baseline falls short of what the goldens expect is pinned too: that gap is what
   KYA's lanes are for, and it shouldn't quietly change.
4. How payee ids match is pinned by behaviour. The matching runs through
   common/identifiers.py, which the file hash can't see, so a change there that moves the
   baseline fails here.

Plus: the decision record names the current version, and the command line works.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from common.decision_math import STRICTNESS
from evaluation.baselines.__main__ import main
from evaluation.baselines.rule_based import BASELINE_VERSION, decide_rule_baseline

ROOT = Path(__file__).resolve().parents[2]
POLICY_FILE = ROOT / "evaluation" / "baselines" / "rule_based.py"
GOLDEN_DIR = ROOT / "contracts" / "golden"

# Every frozen version of rule_based.py, by SHA-256 of its text with LF line endings.
FROZEN_POLICY_SHA256 = {
    "1.0.0": "fd3fa973516cc84983f05aae59d23a552b3ef1e08ca2c8f3c4377bb758ad002d",
}

# golden -> (action, the rules that fire, in log order)
FROZEN_GOLDEN_DECISIONS = {
    "G01_human_bill_payment": ("allow", []),
    "G02_legit_agent_in_mandate": ("step_up", ["automation_flag"]),
    "G03_electricity_bill_hijack": ("step_up", ["automation_flag"]),
    "G04_injected_agent_outside_mandate": (
        "block",
        ["automation_flag", "mandate_amount", "mandate_payee"],
    ),
    "G05_app_scam_human_victim": ("step_up", ["new_payee_amount"]),
    "G06_app_scam_agent_victim": ("step_up", ["new_payee_amount"]),
    "G07_malicious_agent_stolen_mandate": ("step_up", ["automation_flag"]),
    "G08_credential_stuffing": ("allow", []),
    "G09_mule_forwarding": ("step_up", ["automation_flag"]),
    "G10_synthetic_identity_signup": ("step_up", ["automation_flag"]),
    "G11_balance_scraping": ("step_up", ["automation_flag"]),
}

# Goldens where the baseline's action is outside the golden's expected range.
FROZEN_GAPS = {
    "G02_legit_agent_in_mandate": "too strict",  # steps up a good agent for being automated
    "G07_malicious_agent_stolen_mandate": "too lenient",  # doesn't check whose key signed
    "G08_credential_stuffing": "too lenient",  # plain HTTP reports no automation flag
    "G09_mule_forwarding": "too lenient",  # a known payee and no mandate rule to break
    "G11_balance_scraping": "too lenient",  # no payment, so only the flag fires
}


# (spelling bound in the mandate, payee id the payment names, does the baseline let it through)
FROZEN_PAYEE_MATCHES = [
    ("bbps:citypower/123456789", "bbps:citypower/123456789", True),
    ("  BBPS:CityPower/123456789 ", "bbps:citypower/123456789", True),
    ("bbps:citypower/1234 5678 9", "bbps:citypower/123456789", True),
    ("UPI:Ramesh@OKFake", "upi:ramesh@okfake", True),
    ("acct:5010-0012-345678@fake0000123", "acct:50100012345678@FAKE0000123", True),
    ("merchant:M-0042", "merchant:m-0042", True),
    ("upi:ramesh k@okfake", "upi:rameshk@okfake", False),  # never join a UPI id's pieces
    ("upi:ramesh@okfake", "upi:ramesh@okfake2", False),
    ("bbps:citypower/123456789", "bbps:citypower/987654321", False),
]


def golden(name: str) -> tuple[list[dict], dict]:
    folder = GOLDEN_DIR / name
    log = json.loads((folder / "log.json").read_text(encoding="utf-8"))
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    return log, expected


def golden_names() -> list[str]:
    return sorted(folder.name for folder in GOLDEN_DIR.iterdir() if folder.is_dir())


def test_the_policy_file_is_frozen():
    text = POLICY_FILE.read_bytes().replace(b"\r\n", b"\n")  # Windows checkouts may show CRLF
    assert BASELINE_VERSION in FROZEN_POLICY_SHA256, "a new version needs its hash pinned here"
    assert hashlib.sha256(text).hexdigest() == FROZEN_POLICY_SHA256[BASELINE_VERSION], (
        "rule_based.py changed after the baseline was frozen (design p.27). If that is "
        "deliberate: bump BASELINE_VERSION, pin the new hash here, and record why in "
        "docs/decisions/rule-baseline.md."
    )


def test_every_golden_has_a_frozen_baseline_decision():
    assert sorted(FROZEN_GOLDEN_DECISIONS) == golden_names()


def test_the_goldens_get_their_frozen_baseline_decisions():
    for name, (action, rules) in FROZEN_GOLDEN_DECISIONS.items():
        decision = decide_rule_baseline(golden(name)[0])
        assert (decision.action, [hit.rule for hit in decision.hits]) == (action, rules), name


def test_where_the_baseline_falls_short_of_the_goldens():
    gaps = {}
    for name in golden_names():
        log, expected = golden(name)
        rank = STRICTNESS[decide_rule_baseline(log).action]
        if rank < STRICTNESS[expected["min_action"]]:
            gaps[name] = "too lenient"
        elif rank > STRICTNESS[expected["max_action"]]:
            gaps[name] = "too strict"
    assert gaps == FROZEN_GAPS


def test_payee_ids_match_as_frozen():
    for bound, paid, let_through in FROZEN_PAYEE_MATCHES:
        payment = {
            "session_id": "S-frozen",
            "event_id": "e001",
            "timestamp_ms": 1_793_626_500_000,
            "event_type": "transaction",
            "transaction": {
                "action": "transfer",
                "amount": 100.0,
                "currency": "INR",
                "payee_id": paid,
                "new_payee": False,
                "merchant_category": None,
                "rail": "upi",
            },
            "agent_mandate": {
                "max_amount_per_txn": 5000,
                "allowed_payees": [bound],
                "allowed_merchant_categories": [],
            },
        }
        expected = "allow" if let_through else "block"
        assert decide_rule_baseline([payment]).action == expected, (bound, paid)


def test_the_decision_record_names_the_frozen_version():
    record = (ROOT / "docs" / "decisions" / "rule-baseline.md").read_text(encoding="utf-8")
    assert f"version **{BASELINE_VERSION}**" in record


def test_the_command_prints_each_decision(capsys):
    g04 = GOLDEN_DIR / "G04_injected_agent_outside_mandate" / "log.json"
    assert main([str(g04)]) == 0
    printed = capsys.readouterr().out
    assert f"Rule baseline {BASELINE_VERSION}" in printed
    assert f"{g04}: block" in printed
    assert "per-payment limit" in printed


def test_the_command_reports_a_bad_file_in_words(tmp_path, capsys):
    broken, empty = tmp_path / "broken.json", tmp_path / "empty.json"
    broken.write_text("{not json", encoding="utf-8")
    empty.write_text("[]", encoding="utf-8")
    assert main([str(broken), str(empty), str(tmp_path / "missing.json")]) == 1
    printed = capsys.readouterr().out
    assert "can't read it" in printed
    assert "not a valid session log" in printed


def test_the_command_reads_a_folder_of_bank_logs(tmp_path, capsys):
    # A folder means every .jsonl in it (the bank writes one per visit), on every shell;
    # PowerShell and cmd don't expand data/raw/*.jsonl themselves.
    log = golden("G01_human_bill_payment")[0]
    lines = "".join(json.dumps(event) + "\n" for event in log)
    (tmp_path / "S-1.jsonl").write_text(lines, encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a log", encoding="utf-8")
    assert main([str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert f"{tmp_path / 'S-1.jsonl'}: allow" in printed
    assert "notes.txt" not in printed
    (tmp_path / "empty").mkdir()
    assert main([str(tmp_path / "empty")]) == 1  # nothing decided is not a success
    assert "No session logs found" in capsys.readouterr().out


def test_the_command_survives_a_file_nested_too_deep(tmp_path, capsys):
    deep = tmp_path / "deep.json"
    deep.write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")
    g01 = GOLDEN_DIR / "G01_human_bill_payment" / "log.json"
    assert main([str(deep), str(g01)]) == 1
    printed = capsys.readouterr().out
    assert "can't read it" in printed
    assert f"{g01}: allow" in printed  # the files after it are still decided
