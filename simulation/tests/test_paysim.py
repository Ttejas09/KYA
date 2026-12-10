"""Tests for fetching PaySim and extracting its shapes (PLAN 1.12). No test touches the network.

The extractor is checked on a 10-row CSV whose answers were worked out by hand:

    row  step  type      amount  orig  dest  fraud   hour = (step-1) mod 24
     0     1   PAYMENT     100    C1    M1     0      0
     1     2   PAYMENT     300    C2    M2     0      1
     2    25   PAYMENT     200    C3    M3     0      0
     3     9   TRANSFER   1000    C4    C9     0      8
     4     9   TRANSFER   3000    C5    C9     0      8    C9 has two senders
     5    10   TRANSFER   2000    C4    C8     0      9
     6    10   TRANSFER    500    C6    C7     1      9    fraud, cashed out in the next row
     7    10   CASH_OUT    500    C7    C11    1      9    sent by the transfer's receiver
     8    12   TRANSFER    700    C12   C13    1      11   fraud, never cashed out
     9    13   CASH_OUT    999    C14   C15    1      12

Its balance columns hold text that isn't a number, so reading them would fail loudly.
"""

from __future__ import annotations

import hashlib
import html
import io
import json
import re
import zipfile

import httpx
import pytest

from simulation.principals import __main__ as paysim_cli
from simulation.principals.paysim import (
    EXPECTED_LICENCE,
    METADATA_URL,
    download,
    fetch_metadata,
    sha256_of,
    unpack_csv,
)
from simulation.principals.paysim_profile import PROFILE_FILE, extract_profile, read_paysim
from simulation.principals.paysim_report import REPORT_FILE, build_report, write_report

HEADER = (
    "step,type,amount,nameOrig,oldbalanceOrg,newbalanceOrig,nameDest,oldbalanceDest,"
    "newbalanceDest,isFraud,isFlaggedFraud\n"
)
ROWS = [
    (1, "PAYMENT", 100, "C1", "M1", 0),
    (2, "PAYMENT", 300, "C2", "M2", 0),
    (25, "PAYMENT", 200, "C3", "M3", 0),
    (9, "TRANSFER", 1000, "C4", "C9", 0),
    (9, "TRANSFER", 3000, "C5", "C9", 0),
    (10, "TRANSFER", 2000, "C4", "C8", 0),
    (10, "TRANSFER", 500, "C6", "C7", 1),
    (10, "CASH_OUT", 500, "C7", "C11", 1),
    (12, "TRANSFER", 700, "C12", "C13", 1),
    (13, "CASH_OUT", 999, "C14", "C15", 1),
]
SOURCE = {"dataset": "test/paysim", "csv": {"sha256": "ab" * 32}, "citation": "a citation"}


@pytest.fixture
def tiny_csv(tmp_path):
    lines = [
        f"{step},{kind},{amount}.0,{orig},bad,bad,{dest},bad,bad,{fraud},0\n"
        for step, kind, amount, orig, dest, fraud in ROWS
    ]
    path = tmp_path / "tiny.csv"
    path.write_text(HEADER + "".join(lines), encoding="utf-8")
    return path


def hours(**counts: int) -> list[int]:
    """A 24-hour list, zero except the hours given as h0=, h8= ..."""
    return [counts.get(f"h{hour}", 0) for hour in range(24)]


# --- the extractor, on the hand-worked CSV ---------------------------------------------


def test_the_shapes_match_the_hand_worked_answers(tiny_csv):
    profile = extract_profile(read_paysim(tiny_csv), SOURCE)

    assert profile["rows"] == {
        "total": 10,
        "steps": [1, 25],
        "by_type": {"CASH_OUT": 2, "PAYMENT": 3, "TRANSFER": 5},
        "fraud_by_type": {"CASH_OUT": 2, "TRANSFER": 2},
    }
    payments = profile["amounts"]["PAYMENT"]  # 100, 200, 300
    assert (payments["count"], payments["mean"], payments["median"]) == (3, 200.0, 200.0)
    assert payments["percentiles"][0] == 100.0
    assert payments["percentiles"][25] == 150.0  # halfway from 100 to 200
    assert payments["percentiles"][100] == 300.0
    transfers = profile["amounts"]["TRANSFER"]  # legitimate only: 1000, 3000, 2000
    assert (transfers["count"], transfers["mean"], transfers["median"]) == (3, 2000.0, 2000.0)

    assert profile["hour_counts"] == {
        "PAYMENT": hours(h0=2, h1=1),
        "TRANSFER": hours(h8=2, h9=1),
        "fraud": hours(h9=2, h11=1, h12=1),
    }
    # Legitimate transfers only: C9 from C4 and C5, C8 from C4.
    assert profile["senders_per_transfer_receiver"] == {
        "receivers": 2,
        "histogram": {"1": 1, "2": 1},
    }
    assert profile["fraud"]["cash_out"] == {
        "transfers": 2,
        "paired": 1,
        "unmatched": 1,
        "cash_out_in_the_next_row": 1,
        "cash_out_sender_is_transfer_receiver": 1,
        "gap_in_steps": {"0": 1},
    }
    assert profile["fraud"]["transfer_amounts"]["count"] == 2
    assert profile["observations"] == {
        "distinct_senders": 9,  # C4 sent twice; C7 receives, then sends
        "senders_seen_more_than_once": 1,
        "most_rows_for_one_sender": 2,
        "rows_per_day": [9, 1],  # step 25 is the first hour of day 2
        "merchant_receivers": 3,
        "merchant_receivers_with_one_sender": 3,
        "transfers_of_exactly_10_million": {"legitimate": 0, "fraud": 0},
    }


def test_the_balance_columns_are_never_read(tiny_csv):
    assert "oldbalanceOrg" not in read_paysim(tiny_csv).columns  # they hold "bad" here


# --- fetching, with a fake Kaggle --------------------------------------------------------


def fake_kaggle(licence: str, zip_bytes: bytes = b"") -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        if str(request.url) == METADATA_URL:
            return httpx.Response(200, json={"licenseName": licence, "title": "PaySim"})
        return httpx.Response(200, content=zip_bytes)

    return httpx.Client(transport=httpx.MockTransport(answer))


def test_a_changed_licence_stops_the_fetch():
    with pytest.raises(RuntimeError, match="licences.md"):
        fetch_metadata(fake_kaggle("CC BY-NC 4.0"))
    assert fetch_metadata(fake_kaggle(EXPECTED_LICENCE))["title"] == "PaySim"


def zip_with(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_the_download_lands_whole_and_unpacks_inside_its_folder(tmp_path):
    content = zip_with({"../../escape/PS_log.csv": b"step,type\n1,PAYMENT\n"})
    target = tmp_path / "paysim1.zip"
    download(fake_kaggle(EXPECTED_LICENCE, content), target)
    assert target.read_bytes() == content and not target.with_suffix(".part").exists()
    csv_path = unpack_csv(target)
    assert csv_path == tmp_path / "PS_log.csv"  # a path inside the zip can't climb out
    assert csv_path.read_bytes() == b"step,type\n1,PAYMENT\n"


def test_a_zip_without_exactly_one_csv_is_refused(tmp_path):
    for files in ({"a.csv": b"x", "b.csv": b"y"}, {"readme.txt": b"x"}):
        path = tmp_path / "bad.zip"
        path.write_bytes(zip_with(files))
        with pytest.raises(RuntimeError, match="one CSV"):
            unpack_csv(path)


def test_the_profile_command_refuses_a_csv_that_isnt_the_recorded_one(
    tiny_csv, tmp_path, monkeypatch, capsys
):
    source = tmp_path / "paysim_source.json"
    source.write_text(json.dumps({"csv": {"name": tiny_csv.name, "sha256": "0" * 64}}))
    monkeypatch.setattr(paysim_cli, "SOURCE_FILE", source)
    monkeypatch.setattr(paysim_cli, "RAW_DIR", tiny_csv.parent)
    assert paysim_cli.main(["profile"]) == 1
    assert "not the file" in capsys.readouterr().out


# --- the committed profile -------------------------------------------------------------


def committed_profile() -> dict:
    return json.loads(PROFILE_FILE.read_text(encoding="utf-8"))


def test_the_committed_profile_names_the_recorded_source():
    source = json.loads(paysim_cli.SOURCE_FILE.read_text(encoding="utf-8"))
    profile = committed_profile()
    assert profile["about"]["source_csv_sha256"] == source["csv"]["sha256"]
    assert source["licence"] == EXPECTED_LICENCE
    assert len(source["csv"]["sha256"]) == 64


def test_the_committed_profile_adds_up():
    profile = committed_profile()
    rows = profile["rows"]
    assert sum(rows["by_type"].values()) == rows["total"]
    for kind, shape in profile["amounts"].items():
        legitimate = rows["by_type"][kind] - rows["fraud_by_type"].get(kind, 0)
        assert shape["count"] == legitimate == sum(profile["hour_counts"][kind])
        assert len(shape["percentiles"]) == 101
        assert shape["percentiles"] == sorted(shape["percentiles"])
    assert sum(profile["hour_counts"]["fraud"]) == sum(rows["fraud_by_type"].values())
    cash_out = profile["fraud"]["cash_out"]
    assert cash_out["paired"] + cash_out["unmatched"] == cash_out["transfers"]
    assert cash_out["transfers"] == rows["fraud_by_type"]["TRANSFER"]


def test_sha256_of_reads_in_chunks(tmp_path):
    data = bytes(range(256)) * 12_289  # a little over 3 MiB: not a whole number of chunks
    path = tmp_path / "big.bin"
    path.write_bytes(data)
    assert sha256_of(path) == hashlib.sha256(data).hexdigest()


# --- the provenance report (docs/datasets/paysim.html, printed to the PDF beside it) -----


def committed_source() -> dict:
    return json.loads(paysim_cli.SOURCE_FILE.read_text(encoding="utf-8"))


def words_of(page: str) -> str:
    """The page without its charts: the SVG depends on matplotlib's version, the words don't."""
    return re.sub(r"<svg.*?</svg>", "<svg/>", page, flags=re.DOTALL)


def test_the_report_repeats_exactly_and_names_its_source():
    source, profile = committed_source(), committed_profile()
    page = build_report(source, profile)
    assert page == build_report(source, profile)
    for must_show in (
        source["csv"]["sha256"],
        source["zip"]["sha256"],
        html.escape(source["citation"]),
        EXPECTED_LICENCE,
        METADATA_URL,
    ):
        assert must_show in page
    assert page.count("<svg") == 4  # amounts, hours, senders, fraud
    assert "$" not in words_of(page)  # every placeholder was filled


def test_the_committed_report_is_current():
    """Like the goldens: after the profile or the template changes, rerun the report."""
    committed = REPORT_FILE.read_text(encoding="utf-8")
    fresh = build_report(committed_source(), committed_profile())
    assert words_of(committed) == words_of(fresh), "run: python kya.py paysim report"


def test_the_report_command_writes_the_page(tmp_path, monkeypatch):
    target = tmp_path / "docs" / "datasets" / "paysim.html"
    monkeypatch.setattr(paysim_cli, "write_report", lambda: write_report(target))
    assert paysim_cli.main(["report"]) == 0
    assert target.read_bytes() == build_report(committed_source(), committed_profile()).encode()
