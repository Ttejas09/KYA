"""UI contract tests locking ids, forms, traceable fields, and bot selectors."""

from __future__ import annotations

import re
from html.parser import HTMLParser

from fastapi.testclient import TestClient

from bank.app.main import create_app
from bank.app.store import seed_store

EXPECTED_TRACEABLE_IDS = {
    "payee-identifier",
    "payee-ifsc",
    "transfer-saved-payee",
    "transfer-manual-identifier",
    "transfer-manual-ifsc",
    "transfer-amount",
    "bill-biller",
    "bill-consumer-number",
}

BALANCE_REGEX = re.compile(r'id="account-balance"[^>]*>\s*([^<]+)<')


class _DOMInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.traceable_ids: set[str] = set()
        self.scripts: list[str] = []
        self.links: list[str] = []
        self.imgs: list[str] = []
        self.forms: dict[str, dict[str, object]] = {}
        self.clickables_without_id: list[str] = []
        self._current_form_id: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        el_id = attr_map.get("id")
        # Telemetry credits a click to the nearest element with an id; a link or button without
        # one is logged with no element and no target box (FRONTEND_UPGRADE.md 2.2).
        if tag in ("a", "button") and not el_id:
            self.clickables_without_id.append(f"<{tag} href={attr_map.get('href')!r}>")
        if el_id:
            self.ids.append(el_id)
            if attr_map.get("data-traceable") == "1":
                self.traceable_ids.add(el_id)
        elif attr_map.get("data-traceable") == "1":
            raise AssertionError(f"data-traceable='1' on <{tag}> without an id")

        if tag == "script" and attr_map.get("src"):
            self.scripts.append(attr_map["src"] or "")
        if tag == "link" and attr_map.get("href"):
            self.links.append(attr_map["href"] or "")
        if tag == "img" and attr_map.get("src"):
            self.imgs.append(attr_map["src"] or "")

        if tag == "form" and el_id:
            self._current_form_id = el_id
            self.forms[el_id] = {
                "action": attr_map.get("action", ""),
                "method": (attr_map.get("method") or "get").lower(),
                "fields": set(),
            }
        elif self._current_form_id and tag in ("input", "select", "textarea"):
            name = attr_map.get("name")
            if name:
                fields = self.forms[self._current_form_id]["fields"]
                assert isinstance(fields, set)
                fields.add(name)

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._current_form_id = None


def _inspect(html: str) -> _DOMInspector:
    parser = _DOMInspector()
    parser.feed(html)
    assert "/telemetry/telemetry.js" in parser.scripts
    for url in parser.scripts + parser.links + parser.imgs:
        assert not url.startswith(("http://", "https://", "//")), f"External asset forbidden: {url}"
    # Bots find elements by id. With an id used twice, Selenium silently takes the first one and
    # Playwright refuses to act, so either way the bot breaks.
    duplicates = sorted({el_id for el_id in parser.ids if parser.ids.count(el_id) > 1})
    assert not duplicates, f"Duplicate ids: {duplicates}"
    assert not parser.clickables_without_id, (
        f"Clickables without an id: {parser.clickables_without_id}"
    )
    return parser


def _login(client: TestClient) -> None:
    resp = client.post(
        "/login",
        data={"username": "aarav", "password": "demo123"},
        follow_redirects=False,
    )
    assert resp.status_code == 303


def test_ui_contract_all_pages(tmp_path) -> None:
    store = seed_store()
    app = create_app(store=store, log_dir=tmp_path)
    client = TestClient(app)

    # 1. Login page
    login_dom = _inspect(client.get("/login").text)
    assert {
        "nav-login",
        "nav-signup",
        "login-form",
        "login-username",
        "login-password",
        "login-submit",
        "login-to-signup",
    }.issubset(login_dom.ids)
    assert login_dom.forms["login-form"] == {
        "action": "/login",
        "method": "post",
        "fields": {"username", "password"},
    }

    # 2. Sign-up page
    signup_dom = _inspect(client.get("/signup").text)
    assert {
        "signup-form",
        "signup-username",
        "signup-display-name",
        "signup-password",
        "signup-submit",
    }.issubset(signup_dom.ids)
    assert signup_dom.forms["signup-form"] == {
        "action": "/signup",
        "method": "post",
        "fields": {"username", "display_name", "password"},
    }

    # Sign in for authenticated pages
    _login(client)
    nav_ids = {
        "nav-balance",
        "nav-payees",
        "nav-transfer",
        "nav-shop",
        "nav-bills",
        "nav-requests",
        "nav-support",
        "nav-logout-form",
        "nav-logout",
    }

    # 3. Dashboard
    dash_html = client.get("/").text
    dash_dom = _inspect(dash_html)
    assert nav_ids.issubset(dash_dom.ids)
    assert {"account-balance", "dashboard-view-requests", "transactions-table"}.issubset(
        dash_dom.ids
    )
    m = BALANCE_REGEX.search(dash_html)
    assert m is not None and "84,500.00" in m.group(1)

    # 4. Payees
    payees_dom = _inspect(client.get("/payees").text)
    assert {
        "add-payee-form",
        "payee-display-name",
        "payee-rail",
        "payee-rail-hint",
        "payee-identifier",
        "payee-ifsc-wrap",
        "payee-ifsc",
        "payee-submit",
        "payees-table",
    }.issubset(payees_dom.ids)
    assert payees_dom.forms["add-payee-form"] == {
        "action": "/payees",
        "method": "post",
        "fields": {"display_name", "rail", "identifier", "ifsc"},
    }

    # 5. Transfer + Transfer Confirm
    transfer_dom = _inspect(client.get("/transfer").text)
    assert {
        "transfer-balance",
        "transfer-form",
        "transfer-saved-payee",
        "transfer-rail",
        "transfer-rail-hint",
        "transfer-manual-identifier",
        "transfer-ifsc-wrap",
        "transfer-manual-ifsc",
        "transfer-manual-name",
        "transfer-amount",
        "transfer-note",
        "transfer-submit",
    }.issubset(transfer_dom.ids)
    assert transfer_dom.forms["transfer-form"] == {
        "action": "/transfer",
        "method": "post",
        "fields": {
            "rail",
            "saved_payee_id",
            "manual_identifier",
            "manual_ifsc",
            "manual_name",
            "amount_inr",
            "note",
        },
    }

    confirm_dom = _inspect(
        client.post(
            "/transfer/confirm",
            data={"rail": "upi", "manual_identifier": "meera.sharma@okfake", "amount_inr": "100"},
        ).text
    )
    assert {"transfer-confirm-form", "transfer-confirm-submit"}.issubset(confirm_dom.ids)
    assert confirm_dom.forms["transfer-confirm-form"] == {
        "action": "/transfer",
        "method": "post",
        "fields": {
            "rail",
            "saved_payee_id",
            "manual_identifier",
            "manual_ifsc",
            "manual_name",
            "amount_inr",
            "note",
        },
    }

    # 6. Bills (after fetch)
    bills_dom = _inspect(
        client.post(
            "/bills/fetch", data={"biller_id": "citypower", "consumer_number": "900112233"}
        ).text
    )
    assert {
        "bill-fetch-form",
        "bill-biller",
        "bill-consumer-number",
        "bill-fetch-submit",
        "bill-amount-due",
        "bill-status",
        "bill-pay-form",
        "bill-pay-submit",
    }.issubset(bills_dom.ids)
    assert bills_dom.forms["bill-fetch-form"] == {
        "action": "/bills/fetch",
        "method": "post",
        "fields": {"biller_id", "consumer_number"},
    }
    assert bills_dom.forms["bill-pay-form"] == {
        "action": "/bills/pay",
        "method": "post",
        "fields": {"biller_id", "consumer_number"},
    }

    # 7. Shop
    shop_dom = _inspect(client.get("/shop").text)
    assert {
        "product-card-prod_earbuds",
        "shop-link-metro_electronics",
        "shop-form-prod_earbuds",
        "buy-prod_earbuds",
        "review-rev_1",
    }.issubset(shop_dom.ids)
    assert shop_dom.forms["shop-form-prod_earbuds"] == {
        "action": "/shop/buy",
        "method": "post",
        "fields": {"product_id"},
    }

    # 8. Requests
    reqs_dom = _inspect(client.get("/requests").text)
    assert {
        "request-card-req_101",
        "request-pay-form-req_101",
        "request-pay-req_101",
        "request-decline-form-req_101",
        "request-decline-req_101",
    }.issubset(reqs_dom.ids)

    # 9. Support
    support_dom = _inspect(client.get("/support").text)
    assert {
        "support-chat-box",
        "chat-msg_1",
        "support-form",
        "support-message",
        "support-submit",
    }.issubset(support_dom.ids)
    assert support_dom.forms["support-form"] == {
        "action": "/support",
        "method": "post",
        "fields": {"message"},
    }

    # 10. Step-up + Step-up Done
    app.state.scorer_url = None
    # Trigger step_up via monkeypatch-style direct store or ask_scorer override
    import bank.app.routes as routes_mod

    orig_ask = routes_mod.ask_scorer
    routes_mod.ask_scorer = lambda *_a, **_kw: {"action": "step_up"}
    try:
        su_html = client.post(
            "/transfer",
            data={"rail": "upi", "manual_identifier": "meera.sharma@okfake", "amount_inr": "100"},
        ).text
    finally:
        routes_mod.ask_scorer = orig_ask

    su_dom = _inspect(su_html)
    assert "Additional Confirmation Required" in su_html
    assert {
        "stepup-amount",
        "stepup-approve-form",
        "stepup-approve",
        "stepup-cancel-form",
        "stepup-cancel",
    }.issubset(su_dom.ids)
    stepup_id = next(iter(store.pending_stepups))
    done_dom = _inspect(client.post(f"/stepup/{stepup_id}", data={"decision": "cancel"}).text)
    assert "stepup-return" in done_dom.ids

    # 11. Logout
    logout_dom = _inspect(client.post("/logout").text)
    assert {"logout-session-id", "logout-to-login"}.issubset(logout_dom.ids)

    # Exactly the 8 data-traceable fields, counted over EVERY page rendered above. A stray mark
    # on any other page (say the login password) would make the browser send what's typed
    # there, leaving the server's own list as the only guard against logging it.
    every_page = [
        login_dom, signup_dom, dash_dom, payees_dom, transfer_dom, confirm_dom, bills_dom,
        shop_dom, reqs_dom, support_dom, su_dom, done_dom, logout_dom,
    ]  # fmt: skip
    found_traceable = set().union(*(dom.traceable_ids for dom in every_page))
    assert found_traceable == EXPECTED_TRACEABLE_IDS
