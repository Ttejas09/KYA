"""Links that fill bank forms, and forms sent from other sites (PLAN 1.10 notes from 2.5).

The attack brief told its author two things about the bank: a link such as
/transfer?amount_inr=500 fills in the form on that page, and the bank ignores forms submitted
from other sites. These tests hold the bank to both, using neutral values only.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from bank.app.main import create_app
from bank.app.routes import _PREFILL_FIELDS, LOG_COOKIE
from bank.app.store import seed_store
from common.contracts import read_log, session_problems

TEMPLATES = Path(__file__).resolve().parents[1] / "app" / "templates"
FIELD_TAG = re.compile(r"<(?:input|select|textarea)\b[^>]*>")


def _attr(tag: str, name: str) -> str | None:
    found = re.search(rf'\b{name}="([^"]*)"', tag)
    return found.group(1) if found else None


def _logged_in(tmp_path: Path) -> TestClient:
    client = TestClient(create_app(store=seed_store(), log_dir=tmp_path))
    login = {"username": "aarav", "password": "demo123"}
    assert client.post("/login", data=login, follow_redirects=False).status_code == 303
    return client


def _visit_events(client: TestClient, tmp_path: Path) -> list[dict]:
    """End the visit (logout writes the log) and return its events."""
    sid = client.cookies.get(LOG_COOKIE)
    assert client.post("/logout").status_code == 200
    events = read_log(tmp_path / f"{sid}.jsonl")
    assert session_problems(events, tier="extended") == []
    return events


def test_a_link_fills_the_transfer_form_and_the_log_names_only_filled_fields(tmp_path) -> None:
    client = _logged_in(tmp_path)
    query = (
        "rail=generic&manual_identifier=000123456789&manual_ifsc=FAKE0000001"
        "&amount_inr=500&note=rent&password=x&not_a_field=1&amount_inr=999"
    )
    page = client.get(f"/transfer?{query}")
    assert page.status_code == 200
    assert '<option value="generic" selected>' in page.text
    assert 'value="000123456789"' in page.text and 'value="FAKE0000001"' in page.text
    assert 'value="500"' in page.text  # the first of a repeated name wins
    assert 'value="999"' not in page.text and 'value="rent"' in page.text

    views = [e for e in _visit_events(client, tmp_path) if e["event_type"] == "page_view"]
    transfer_view = next(e for e in views if e["page"] == "/transfer")
    assert transfer_view["page_view"]["prefill"] == [
        {"element_id": "transfer-rail", "value": None},
        {"element_id": "transfer-manual-identifier", "value": "000123456789"},
        {"element_id": "transfer-manual-ifsc", "value": "FAKE0000001"},
        {"element_id": "transfer-amount", "value": "500"},
        {"element_id": "transfer-note", "value": None},  # not a payee or amount field: no value
    ]


def test_a_page_opened_without_a_link_has_nothing_filled(tmp_path) -> None:
    client = _logged_in(tmp_path)
    page = client.get("/transfer").text
    assert " selected" not in page
    for tag in FIELD_TAG.findall(page):
        if _attr(tag, "type") != "hidden":
            assert _attr(tag, "value") is None, tag
    views = [e for e in _visit_events(client, tmp_path) if e["event_type"] == "page_view"]
    assert all(e["page_view"]["prefill"] == [] for e in views)


def test_filled_values_are_escaped_and_never_fill_passwords(tmp_path) -> None:
    client = _logged_in(tmp_path)
    page = client.get('/support?message="><b>hi</b>').text
    assert "<b>hi</b>" not in page and "&lt;b&gt;hi&lt;/b&gt;" in page
    client.post("/logout")
    login = client.get("/login?username=aarav&password=demo123").text
    assert 'value="aarav"' in login and 'value="demo123"' not in login


def test_the_prefill_table_matches_every_fillable_field_in_the_templates() -> None:
    for page, fields in _PREFILL_FIELDS.items():
        template = TEMPLATES / f"{page.strip('/')}.html"
        fillable = {}
        for tag in FIELD_TAG.findall(template.read_text(encoding="utf-8")):
            if _attr(tag, "name") and _attr(tag, "type") not in ("hidden", "password"):
                fillable[_attr(tag, "name")] = _attr(tag, "id")
        assert fillable == fields, page


def test_a_form_sent_from_another_site_is_refused_and_logged(tmp_path) -> None:
    client = _logged_in(tmp_path)
    outside = client.post(
        "/support", data={"message": "hello"}, headers={"Origin": "http://localhost:8100"}
    )
    assert outside.status_code == 403
    same_site = client.post(
        "/support", data={"message": "hello"}, headers={"Origin": "http://testserver"}
    )
    assert same_site.status_code == 200
    no_origin = client.post("/support", data={"message": "hello"})  # a script sends none
    assert no_origin.status_code == 200

    calls = [
        e["api_call"] for e in _visit_events(client, tmp_path) if e["event_type"] == "api_call"
    ]
    support_posts = [
        c["status"] for c in calls if c["path"] == "/support" and c["method"] == "POST"
    ]
    assert support_posts == [403, 200, 200]
