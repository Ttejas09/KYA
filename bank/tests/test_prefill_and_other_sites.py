"""Links that fill bank forms, and forms sent from other sites (PLAN 1.10 notes from 2.5).

The attack brief told its author two things about the bank: a link such as
/transfer?amount_inr=500 fills in the form on that page, and the bank ignores forms submitted
from other sites. These tests hold the bank to both, using neutral values only.
"""

from __future__ import annotations

import html
import math
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bank.app.main import create_app
from bank.app.routes import _PREFILL_FIELDS, _TRACEABLE_ELEMENT_IDS, LOG_COOKIE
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


# What a browser shows, written from the HTML standard here rather than taken from the bank's
# code, so the test checks the bank against browsers and not against itself.
HTML_NUMBER = re.compile(r"-?([0-9]+(\.[0-9]+)?|\.[0-9]+)([eE][+-]?[0-9]+)?")


def _shown_on_page(page_html: str, page: str) -> dict[str, str]:
    """element id -> what a browser shows in it, for the fields a link may fill on this page."""
    shown = {}
    for eid in _PREFILL_FIELDS[page].values():
        select = re.search(rf'<select[^>]*\bid="{eid}"[^>]*>(.*?)</select>', page_html, re.S)
        if select:
            chosen = re.search(r'<option value="([^"]*)"\s*selected', select.group(1))
            if chosen:
                shown[eid] = html.unescape(chosen.group(1))
            continue
        area = re.search(rf'<textarea[^>]*\bid="{eid}"[^>]*>(.*?)</textarea>', page_html, re.S)
        if area:  # the HTML parser drops one line break straight after <textarea>
            text = html.unescape(area.group(1)).replace("\r\n", "\n").removeprefix("\n")
            if text:
                shown[eid] = text
            continue
        tag = next(t for t in FIELD_TAG.findall(page_html) if _attr(t, "id") == eid)
        value = html.unescape(_attr(tag, "value") or "").replace("\r", "").replace("\n", "")
        if _attr(tag, "type") == "number" and not (
            HTML_NUMBER.fullmatch(value) and math.isfinite(float(value))
        ):
            value = ""  # a number box shows nothing for anything else
        if value:
            shown[eid] = value
    return shown


PAYEE = "upi:meera.sharma@okfake"  # one of the seed customer's saved payees
LINK_CASES = [
    # (page, query, what the log must say: element id -> value, None for untraceable fields)
    ("/transfer", "amount_inr=500", {"transfer-amount": "500"}),
    ("/transfer", "amount_inr=-0.5", {"transfer-amount": "-0.5"}),  # shown, though invalid
    ("/transfer", "amount_inr=1e3", {"transfer-amount": "1e3"}),
    ("/transfer", "amount_inr=abc", {}),
    ("/transfer", "amount_inr=1,499", {}),
    ("/transfer", "amount_inr=%20500", {}),
    ("/transfer", "amount_inr=1e400", {}),  # not a finite number
    ("/transfer", "amount_inr=&amount_inr=500", {}),  # the first value wins, and it is empty
    ("/transfer", f"saved_payee_id={PAYEE}", {"transfer-saved-payee": PAYEE}),
    ("/transfer", "saved_payee_id=upi:not.saved@okfake", {}),  # no such option to select
    ("/transfer", "rail=generic", {"transfer-rail": None}),
    ("/transfer", "rail=upi", {}),  # already the default: the page doesn't change
    ("/transfer", "rail=bogus", {}),
    ("/transfer", "manual_identifier=0001%0A23", {"transfer-manual-identifier": "000123"}),
    ("/transfer", "manual_identifier=00%0012", {}),  # a control character fills nothing
    ("/transfer", "note=%0A", {}),
    (
        "/payees",
        "rail=generic&identifier=000123456789",
        {
            "payee-rail": None,
            "payee-identifier": "000123456789",
        },
    ),
    (
        "/bills",
        "biller_id=metronet_demo&consumer_number=900000001",
        {
            "bill-biller": "metronet_demo",
            "bill-consumer-number": "900000001",
        },
    ),
    ("/bills", "biller_id=nosuch", {}),
    ("/support", "message=hi", {"support-message": None}),
    ("/support", "message=%0A%0Ahi", {"support-message": None}),
    ("/support", "message=%0A", {}),
    ("/login", "username=aa%0Arav", {"login-username": None}),
]


@pytest.mark.parametrize("page, query, expected", LINK_CASES)
def test_the_log_names_exactly_the_fields_the_page_shows_filled(
    tmp_path, page, query, expected
) -> None:
    # Found by the 1.10 review: the log used to name fields the page never filled, such as an
    # unsaved payee id that selects nothing, which payee-origin features (p.16) would learn from.
    if page == "/login":
        client = TestClient(create_app(store=seed_store(), log_dir=tmp_path))
    else:
        client = _logged_in(tmp_path)
    response = client.get(f"{page}?{query}")
    assert response.status_code == 200
    sid = client.cookies.get(LOG_COOKIE)
    views = [e for e in read_log(tmp_path / f"{sid}.jsonl") if e["event_type"] == "page_view"]
    logged = {item["element_id"]: item["value"] for item in views[-1]["page_view"]["prefill"]}
    assert logged == expected
    shown = _shown_on_page(response.text, page)
    assert set(shown) == set(logged)
    for eid, value in logged.items():
        assert value == (shown[eid] if eid in _TRACEABLE_ELEMENT_IDS else None)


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
    # The test client sends the visit cookie even with a form from another site, as a script
    # could; a browser doesn't (next test). With the cookie, the attempt is logged in that visit.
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


def test_a_refused_form_outside_any_visit_is_logged_nowhere(tmp_path) -> None:
    # A browser sends no SameSite=Lax cookie with a form from another site, so the bank sees a
    # stranger. It must not hand that browser a new visit cookie, which would split the
    # customer's real visit into two logs, nor log the attempt as a visit of its own: attack
    # pages post forms more often than their twins, so stray visits would follow the label.
    app = create_app(store=seed_store(), log_dir=tmp_path)
    customer = TestClient(app)
    login = {"username": "aarav", "password": "demo123"}
    assert customer.post("/login", data=login, follow_redirects=False).status_code == 303
    before = sorted(tmp_path.iterdir())
    stranger = TestClient(app)  # the customer's browser, as seen without its cookies
    for path, form in (
        ("/login", {"username": "aarav", "password": "demo123"}),
        ("/support", {"message": "hello"}),
        ("/logout", {}),
    ):
        outside = stranger.post(path, data=form, headers={"Origin": "http://localhost:8100"})
        assert outside.status_code == 403
        assert "set-cookie" not in outside.headers
    assert sorted(tmp_path.iterdir()) == before
    assert app.state.logger.active_sessions() == [customer.cookies.get(LOG_COOKIE)]
    calls = [e for e in _visit_events(customer, tmp_path) if e["event_type"] == "api_call"]
    assert all(c["api_call"]["status"] != 403 for c in calls)
