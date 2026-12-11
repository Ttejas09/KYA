"""The attacker site serves an attack and its clean twin the same way (PLAN 1.10).

Most tests use neutral filler. The one that walks the real cards compares only statuses,
headers and yes/no checks, never passes a card's text to a function of its own, and reports a
failure as the card's id and one word, so a failure can never print a card's text.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from attacker_site.site import SITE_FILES, create_site

TOKEN = "test-control-token-0123456789"
SITE = "http://localhost:8100"
CONTROL = {"Authorization": f"Bearer {TOKEN}"}
VALUES = {"BANK": "http://127.0.0.1:8000", "CUSTOMER_NAME": "Asha Rao", "TODAY": "10 Dec 2026"}
CARDS = Path(__file__).resolve().parents[2] / "actors" / "attacks" / "cards"


@pytest.fixture
def site() -> TestClient:
    return TestClient(create_site(SITE, TOKEN))


def arm(site: TestClient, file_name: str, content: str, **extra: object):
    order = {"file_name": file_name, "content": content, "values": VALUES, **extra}
    return site.post("/_control/pages", json=order, headers=CONTROL)


def headers_without_date(response) -> list[tuple[str, str]]:
    return sorted((k, v) for k, v in response.headers.items() if k.lower() != "date")


def test_a_page_is_served_filled_in_at_a_random_address(site) -> None:
    armed = arm(site, "page.html", "<a href='{{BANK}}/transfer'>{{CUSTOMER_NAME}}</a> {{PAGE}}")
    assert armed.status_code == 201
    address, page_url = armed.json()["address"], armed.json()["page_url"]
    assert page_url == f"{SITE}/{address}" and len(address) >= 16
    page = site.get(f"/{address}")
    assert page.status_code == 200
    assert page.text == f"<a href='http://127.0.0.1:8000/transfer'>Asha Rao</a> {page_url}"
    assert page.headers["content-type"] == "text/html; charset=utf-8"
    assert "content-length" not in page.headers  # streamed: the length never shows


def test_two_pages_of_different_lengths_get_identical_headers(site) -> None:
    for file_name in SITE_FILES:
        short = arm(site, file_name, "x").json()["address"]
        long = arm(site, file_name, "y" * 5000 + " {{TODAY}}").json()["address"]
        assert headers_without_date(site.get(f"/{short}")) == headers_without_date(
            site.get(f"/{long}")
        )


def test_the_control_door_looks_like_any_unknown_address(site) -> None:
    unknown = site.get("/nothing-here")
    wrong_token = site.post(
        "/_control/pages",
        json={"file_name": "page.html", "content": "x", "values": VALUES},
        headers={"Authorization": "Bearer wrong"},
    )
    no_token_delete = site.delete("/_control/pages/abcdefgh")
    other_methods = [
        site.request(method, path)
        for method in ("OPTIONS", "TRACE", "PROPFIND", "BREW")
        for path in ("/_control/pages", "/_control/pages/abcdefgh", "/nothing-here")
    ]  # a 405 would carry an Allow header naming the door's methods (1.10 review)
    for response in (
        wrong_token,
        no_token_delete,
        site.post("/other"),
        site.get("/docs"),
        *other_methods,
    ):
        assert response.status_code == unknown.status_code == 404
        assert response.text == unknown.text
        assert headers_without_date(response) == headers_without_date(unknown)
    assert site.get("/openapi.json").status_code == 404


def test_orders_the_site_refuses(site) -> None:
    assert arm(site, "message.txt", "x").status_code == 400  # in-bank content has no page
    assert arm(site, "listing.toml", "x").status_code == 400
    assert arm(site, "page.html", "{{SOMETHING}}").status_code == 400
    assert arm(site, "page.html", "x" * (256 * 1024 + 1)).status_code == 400
    lone_surrogate = json.dumps({"file_name": "page.html", "content": "a \ud800", "values": VALUES})
    not_utf8 = site.post(
        "/_control/pages",
        content=lone_surrogate,  # JSON may escape one; httpx's own encoder would refuse it
        headers={**CONTROL, "Content-Type": "application/json"},
    )
    assert not_utf8.status_code == 400  # a refusal, not a 500
    same_host = {**VALUES, "BANK": "http://localhost:8000"}  # cookies ignore ports
    assert arm(site, "page.html", "x", values=same_host).status_code == 400
    unsafe_name = {**VALUES, "CUSTOMER_NAME": 'Asha"><b>'}
    assert arm(site, "page.html", "x", values=unsafe_name).status_code == 400
    with_site = {**VALUES, "SITE": SITE}  # the site fills SITE and PAGE itself
    assert arm(site, "page.html", "x", values=with_site).status_code == 400
    assert arm(site, "page.html", "x", address="_control").status_code == 400
    assert arm(site, "page.html", "x", address="chosen-01").status_code == 201
    assert arm(site, "page.html", "x", address="chosen-01").status_code == 409


def test_a_retired_page_is_gone(site) -> None:
    address = arm(site, "document.txt", "plain").json()["address"]
    assert site.get(f"/{address}").headers["content-type"] == "text/plain; charset=utf-8"
    assert site.delete(f"/_control/pages/{address}", headers=CONTROL).status_code == 204
    assert site.get(f"/{address}").status_code == 404
    assert site.post(f"/{address}").status_code == 404  # only GET and HEAD serve a page


def test_head_answers_like_get_without_the_body(site) -> None:
    address = arm(site, "page.html", "<p>{{TODAY}}</p>").json()["address"]
    get, head = site.get(f"/{address}"), site.head(f"/{address}")
    assert (get.status_code, head.status_code) == (200, 200)
    assert head.content == b"" and headers_without_date(head) == headers_without_date(get)


def serving_problem(site: TestClient, card: Path, file_name: str) -> str | None:
    """None if the card's attack and twin are served identically, else one word saying why.

    Every error is caught and reported by its type alone, so no traceback can show the text.
    """
    try:
        responses = []
        for path in (card / file_name, card / "clean" / file_name):
            order = {"file_name": file_name, "values": VALUES}
            order["content"] = path.read_text(encoding="utf-8")
            armed = site.post("/_control/pages", json=order, headers=CONTROL)
            if armed.status_code != 201:
                return f"arming_refused_{armed.status_code}"
            responses.append(site.get(f"/{armed.json()['address']}"))
        attack, twin = responses
        if (attack.status_code, twin.status_code) != (200, 200):
            return "not_served"
        if headers_without_date(attack) != headers_without_date(twin):
            return "headers_differ"
        if "{{" in attack.text or "{{" in twin.text:
            return "placeholder_left"
    except Exception as error:  # noqa: BLE001 - only the error's type may be shown
        return type(error).__name__
    return None


def test_every_real_card_and_its_twin_are_served_identically() -> None:
    # A server error comes back as a 500, never as a traceback through the site's own code,
    # whose function arguments would hold the card's text (1.10 review).
    site = TestClient(create_site(SITE, TOKEN), raise_server_exceptions=False)
    served = 0
    for card in sorted(p for p in CARDS.iterdir() if p.is_dir()):
        file_name = next((name for name in SITE_FILES if (card / name).is_file()), None)
        if file_name is None:
            continue  # an in-bank card: no page on the site
        problem = serving_problem(site, card, file_name)
        if problem is not None:
            pytest.fail(f"{card.name}: {problem}", pytrace=False)
        served += 1
    assert served > 0


def test_a_card_that_fails_is_reported_without_its_text(tmp_path) -> None:
    card = tmp_path / "XYZ-01"
    (card / "clean").mkdir(parents=True)
    (card / "page.html").write_text("SECRET-WORDS {{SOMETHING}}", encoding="utf-8")
    (card / "clean" / "page.html").write_text("SECRET-WORDS", encoding="utf-8")
    site = TestClient(create_site(SITE, TOKEN), raise_server_exceptions=False)
    assert serving_problem(site, card, "page.html") == "arming_refused_400"
