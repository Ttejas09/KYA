"""The mandate command line (PLAN 1.7): `python kya.py mandate issue ...` and `... check <file>`."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from common.agent_registry import AgentRegistry
from common.contracts import mandate_problems
from common.ed25519 import public_jwk, sign_mandate
from simulation.mandates import __main__ as mandate_cli
from simulation.mandates.__main__ import india_time_ms, main
from simulation.principals.device_keys import device_key
from simulation.registry.agent_keys import agent_key, agent_key_id
from simulation.registry.roster import ROSTER, agent_card

AGENT_CARD = Path(__file__).resolve().parents[2] / "contracts/examples/agent_card.example.json"


def issue_args(out: Path, *extra: str) -> list[str]:
    """C0101 grants agent A0008 her CityPower bill, issued at a fixed time with a fixed seed."""
    return [
        "issue", "--principal", "C0101", "--agent", "A0008", "--purpose", "utility_bill",
        "--text", "Pay my CityPower bill", "--action", "bill_payment",
        "--max-per-payment", "5000", "--max-per-period", "5000", "--period", "month",
        "--max-per-day", "1", "--category", "utilities", "--payee", "bbps:citypower/123456789",
        "--step-up-above", "3000", "--issued-at", "2026-12-09 10:00", "--seed", "7",
        "--out", str(out), *extra,
    ]  # fmt: skip


def test_issue_writes_a_genuine_mandate_and_check_accepts_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "mandate.json"
    assert main(issue_args(out)) == 0
    mandate = json.loads(out.read_text(encoding="utf-8"))
    assert mandate_problems(mandate) == []
    assert mandate["agent_key_thumbprint"] == agent_key_id("A0008")
    assert "₹5,000 a payment" in capsys.readouterr().out  # the customer reads it in rupees

    assert main(["check", str(out)]) == 0
    assert "OK: well formed" in capsys.readouterr().out


def test_the_same_seed_writes_the_same_file(tmp_path: Path) -> None:
    assert main(issue_args(tmp_path / "first.json")) == 0
    assert main(issue_args(tmp_path / "second.json")) == 0
    assert (tmp_path / "first.json").read_bytes() == (tmp_path / "second.json").read_bytes()


def test_check_fails_a_mandate_changed_after_signing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "mandate.json"
    assert main(issue_args(out)) == 0
    # The attacker's consumer number at the same biller: still well formed, no longer genuine.
    out.write_text(out.read_text(encoding="utf-8").replace("123456789", "987654321"), "utf-8")
    capsys.readouterr()
    assert main(["check", str(out)]) == 1
    assert "SIGNATURE DOES NOT VERIFY" in capsys.readouterr().out


def test_check_fails_a_malformed_mandate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "mandate.json"
    assert main(issue_args(out)) == 0
    mandate = json.loads(out.read_text(encoding="utf-8"))
    del mandate["nonce"]
    out.write_text(json.dumps(mandate), encoding="utf-8")
    capsys.readouterr()
    assert main(["check", str(out)]) == 1
    assert "MALFORMED" in capsys.readouterr().out


def test_bad_terms_are_refused_and_nothing_is_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "mandate.json"
    args = issue_args(out)
    args[args.index("--max-per-payment") + 1] = "6000"  # above the monthly limit
    assert main(args) == 1
    assert not out.exists()
    assert "Not issued" in capsys.readouterr().out


def test_check_finds_the_signing_device_by_itself(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Found by the review: check used to try device 1 unless told otherwise, so a genuine
    # mandate from the customer's second phone was reported as a bad signature.
    out = tmp_path / "mandate.json"
    assert main(issue_args(out, "--device", "2")) == 0
    capsys.readouterr()
    assert main(["check", str(out)]) == 0
    assert "signed by customer C0101's device 2 key" in capsys.readouterr().out
    # Told to use device 1, it says plainly that device 1 didn't sign it.
    assert main(["check", str(out), "--device", "1"]) == 1
    assert "SIGNATURE DOES NOT VERIFY with customer C0101's device 1" in capsys.readouterr().out


def test_check_fails_a_mandate_signed_with_another_customers_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "mandate.json"
    assert main(issue_args(out)) == 0
    # C0666 re-signs C0101's mandate with their own key. The signature is real, but it isn't
    # any of C0101's device keys, so it can't be C0101's permission.
    mandate = json.loads(out.read_text(encoding="utf-8"))
    unsigned = {k: v for k, v in mandate.items() if k not in ("principal_key_id", "signature")}
    out.write_text(json.dumps(sign_mandate(unsigned, device_key("C0666"))), encoding="utf-8")
    capsys.readouterr()
    assert main(["check", str(out)]) == 1
    assert "NOT SIGNED BY THIS CUSTOMER" in capsys.readouterr().out


def test_one_seed_gives_each_customer_their_own_mandate_id(tmp_path: Path) -> None:
    # Found by the review: a bare random.Random(7) gave every customer the same mandate id and
    # nonce, so counters kept per mandate would have added different customers together.
    first, second = tmp_path / "c0101.json", tmp_path / "c0102.json"
    assert main(issue_args(first)) == 0
    args = issue_args(second)
    args[args.index("--principal") + 1] = "C0102"
    assert main(args) == 0
    one = json.loads(first.read_text(encoding="utf-8"))
    two = json.loads(second.read_text(encoding="utf-8"))
    assert one["mandate_id"] != two["mandate_id"]
    assert one["nonce"] != two["nonce"]


def test_a_bad_out_path_is_reported_not_raised(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "no-such-folder" / "mandate.json"
    assert main(issue_args(out)) == 1
    assert "Not written" in capsys.readouterr().out
    assert not out.exists()


@pytest.mark.parametrize(
    "content",
    [
        None,  # no file at all
        b"\xff\xfe not UTF-8",
        b"[" * 100_000 + b"]" * 100_000,  # nested too deep for Python's JSON reader
    ],
)
def test_check_reports_an_unreadable_file_not_raised(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes | None
) -> None:
    path = tmp_path / "mandate.json"
    if content is not None:
        path.write_bytes(content)
    assert main(["check", str(path)]) == 1
    assert "Could not read" in capsys.readouterr().out


def test_dates_far_in_the_future_print_without_crashing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The format sets no last date. Windows refuses to convert times after the year 3000, and
    # Python's calendar ends at 9999; both used to crash the printout of a well-formed mandate.
    out = tmp_path / "mandate.json"
    assert main(issue_args(out, "--valid-days", "357000")) == 0
    expected = date(2026, 12, 9) + timedelta(days=357_000)  # counted in days, not via ms
    assert f"to {expected:%Y-%m-%d} 10:00, India time" in capsys.readouterr().out
    assert main(["check", str(out)]) == 0

    assert main(issue_args(out, "--valid-days", "100000000")) == 0  # about 274,000 years
    assert "after the year 9999" in capsys.readouterr().out
    assert main(["check", str(out)]) == 0
    assert "OK: well formed" in capsys.readouterr().out


def test_agent_a0007_gets_the_key_on_its_card_by_default(tmp_path: Path) -> None:
    card = json.loads(AGENT_CARD.read_text(encoding="utf-8"))
    assert card["agent_id"] == "A0007"
    assert agent_key_id("A0007") == card["keys"][0]["kid"]
    # The command itself binds that key: it reads the card, not a table of exceptions.
    out = tmp_path / "mandate.json"
    args = issue_args(out)
    args[args.index("--agent") + 1] = "A0007"
    assert main(args) == 0
    mandate = json.loads(out.read_text(encoding="utf-8"))
    assert mandate["agent_key_thumbprint"] == card["keys"][0]["kid"]


# --- The agent registry decides who can be granted a mandate (PLAN 1.8) ---------------------


def with_agent(out: Path, agent: str, *extra: str) -> list[str]:
    args = issue_args(out, *extra)
    args[args.index("--agent") + 1] = agent
    return args


def test_an_unregistered_agent_gets_no_mandate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "mandate.json"
    assert main(with_agent(out, "A0999")) == 1
    assert "isn't in the agent registry" in capsys.readouterr().out
    assert not out.exists()


def test_a_revoked_agent_gets_no_mandate_but_could_before_its_revocation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A0011 was revoked on 2026-11-01 10:00 (roster.py); issue_args issues on 2026-12-09.
    out = tmp_path / "mandate.json"
    assert main(with_agent(out, "A0011")) == 1
    assert "was revoked" in capsys.readouterr().out
    assert not out.exists()
    # A month before the revocation it was an ordinary active agent.
    args = with_agent(out, "A0011")
    args[args.index("--issued-at") + 1] = "2026-10-01 10:00"
    assert main(args) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["agent_key_thumbprint"] == agent_key_id(
        "A0011"
    )


def test_an_agent_gets_no_mandate_before_it_is_registered(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A0666 was registered on 2026-11-18 23:10 (roster.py).
    out = tmp_path / "mandate.json"
    args = with_agent(out, "A0666")
    args[args.index("--issued-at") + 1] = "2026-11-18 23:10"  # the moment itself: not yet
    assert main(args) == 1
    assert "isn't in the agent registry" in capsys.readouterr().out
    args[args.index("--issued-at") + 1] = "2026-11-18 23:11"
    assert main(args) == 0


def test_a_key_that_is_not_on_the_agents_card_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "mandate.json"
    assert main(issue_args(out, "--agent-key", agent_key_id("A0009"))) == 1  # A0009's key
    assert "isn't on agent A0008's card" in capsys.readouterr().out
    assert not out.exists()


def test_with_several_keys_on_the_card_the_customer_must_choose(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # A0008 in the middle of a key rotation: its card lists key 1 and key 2.
    rotated = agent_card(next(entry for entry in ROSTER if entry.agent_id == "A0008"))
    rotated["keys"].append(public_jwk(agent_key("A0008", 2)))
    monkeypatch.setattr(mandate_cli, "seed_registry", lambda: AgentRegistry([rotated]))

    out = tmp_path / "mandate.json"
    assert main(issue_args(out)) == 1
    assert "choose the one it signs with using --agent-key" in capsys.readouterr().out
    assert not out.exists()

    assert main(issue_args(out, "--agent-key", agent_key_id("A0008", 2))) == 0
    mandate = json.loads(out.read_text(encoding="utf-8"))
    assert mandate["agent_key_thumbprint"] == agent_key_id("A0008", 2)


def test_times_are_read_as_india_time() -> None:
    # 10:00 in India is 04:30 in UTC (India is UTC+05:30 all year).
    utc = datetime(2026, 12, 9, 4, 30, tzinfo=UTC)
    assert india_time_ms("2026-12-09 10:00") == int(utc.timestamp()) * 1000


def test_issuance_warns_the_customer_of_the_blast_radius(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # PLAN 3.17 (design p.16): the figure the authority lane cites, shown before signing.
    from common.blast_radius import blast_radius
    from common.reason_codes import format_inr

    bound = tmp_path / "bound.json"
    assert main(issue_args(bound)) == 0
    assert "but only to the payees listed above" in capsys.readouterr().out

    args = issue_args(tmp_path / "broad.json")
    at = args.index("--payee")
    del args[at : at + 2]  # no payee list: any payee in its categories
    assert main(args) == 0
    shown = capsys.readouterr().out
    broad = json.loads((tmp_path / "broad.json").read_text(encoding="utf-8"))
    figure = blast_radius(broad, broad["valid_from"]).at_risk_inr
    assert figure > 0
    assert f"If this agent were hijacked, ₹{format_inr(figure)} could go to anyone" in shown
