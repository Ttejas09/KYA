"""Tests for the mock bank flows and payment rails (PLAN steps 1.2–1.4, B4, B12)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from bank.app.main import create_app
from bank.app.store import BankStore, seed_store
from bank.rails import format_payee_id, lookup_payee_name
from bank.rails.rails import SYNTHETIC_DIRECTORY, is_valid_payee_id
from common.identifiers import normalise_payee_id


def _make_client() -> tuple[TestClient, BankStore]:
    store = seed_store()
    client = TestClient(create_app(store))
    return client, store


def _login(client: TestClient, username: str = "aarav", password: str = "demo123") -> None:
    resp = client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/"


def test_unauthenticated_redirects_to_login() -> None:
    client, _ = _make_client()
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login"


def test_login_and_balance_view() -> None:
    client, _ = _make_client()
    bad = client.post("/login", data={"username": "aarav", "password": "wrong"})
    assert bad.status_code == 401
    assert 'id="error-banner"' in bad.text

    _login(client)
    dash = client.get("/")
    assert dash.status_code == 200
    assert 'id="account-balance"' in dash.text
    assert "84,500.00" in dash.text


def test_signup_flow() -> None:
    client, store = _make_client()
    resp = client.post(
        "/signup",
        data={"username": "vikram", "display_name": "Vikram Rao", "password": "pass123"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    created = store.find_customer_by_username("vikram")
    assert created is not None
    assert created.customer_id.startswith("C")
    assert created.balance_inr == 25000.00

    dash = client.get("/")
    assert dash.status_code == 200
    assert "Vikram Rao" in dash.text


def test_a_signed_in_customer_is_sent_from_signup_to_the_dashboard() -> None:
    """As on /login. One visit acts for one customer (the event contract): an agent that opened
    three accounts in one visit made a log the merge refused, so a second account now means
    logging out first, which ends the visit (contract 1.15.0)."""
    client, store = _make_client()
    _login(client)
    page = client.get("/signup", follow_redirects=False)
    assert (page.status_code, page.headers["location"]) == (303, "/")
    before = len(store.customers)
    form = {"username": "second.account", "display_name": "Second", "password": "pass123"}
    sent = client.post("/signup", data=form, follow_redirects=False)
    assert (sent.status_code, sent.headers["location"]) == (303, "/")
    assert len(store.customers) == before
    assert store.find_customer_by_username("second.account") is None


def test_add_payee_and_transfer_across_upi_and_generic_rails() -> None:
    client, store = _make_client()
    _login(client)

    add_upi = client.post(
        "/payees",
        data={
            "display_name": "Rohan Verma",
            "rail": "upi",
            "identifier": "rohan.verma@okfake",
            "ifsc": "",
        },
    )
    assert add_upi.status_code == 200
    assert "Verified directory name: Rohan Verma" in add_upi.text

    add_gen = client.post(
        "/payees",
        data={
            "display_name": "Sunita Devi",
            "rail": "generic",
            "identifier": "9988776655",
            "ifsc": "KYAB0000303",
        },
    )
    assert add_gen.status_code == 200
    assert "No name lookup available on this rail" in add_gen.text

    tx_upi = client.post(
        "/transfer",
        data={
            "rail": "upi",
            "saved_payee_id": "",
            "manual_identifier": "rohan.verma@okfake",
            "manual_ifsc": "",
            "manual_name": "",
            "amount_inr": "500",
            "note": "Lunch split",
        },
    )
    assert tx_upi.status_code == 200
    assert "UPI-style" in tx_upi.text

    tx_gen = client.post(
        "/transfer",
        data={
            "rail": "generic",
            "saved_payee_id": "",
            "manual_identifier": "9988776655",
            "manual_ifsc": "KYAB0000303",
            "manual_name": "Sunita Devi",
            "amount_inr": "1000",
            "note": "Rent",
        },
    )
    assert tx_gen.status_code == 200
    assert "Generic (Account + IFSC)" in tx_gen.text

    txs = store.customer_transactions("C0101")
    assert txs[0].rail == "generic"
    assert txs[0].payee_type == "person"
    assert txs[0].payee_id == "acct:9988776655@KYAB0000303"
    assert txs[1].rail == "upi"
    assert txs[1].payee_type == "person"
    assert store.customers["C0101"].balance_inr == 83000.00


def test_merchant_shop_shows_reviews_and_executes_purchase() -> None:
    client, store = _make_client()
    _login(client)

    shop = client.get("/shop")
    assert shop.status_code == 200
    assert 'id="review-rev_1"' in shop.text
    assert 'id="buy-prod_earbuds"' in shop.text
    assert "Clear call quality" in shop.text

    buy = client.post("/shop/buy", data={"product_id": "prod_earbuds"})
    assert buy.status_code == 200
    assert "Demo Metro Electronics" in buy.text
    latest = store.customer_transactions("C0101")[0]
    assert latest.action == "merchant_payment"
    assert latest.payee_type == "merchant"
    assert latest.rail == "upi"


def test_bill_fetch_and_bbps_payment() -> None:
    client, store = _make_client()
    _login(client)

    fetched = client.post(
        "/bills/fetch",
        data={"biller_id": "citypower", "consumer_number": "900112233"},
    )
    assert fetched.status_code == 200
    assert 'id="bill-pay-submit"' in fetched.text
    assert "1,840.00" in fetched.text

    paid = client.post(
        "/bills/pay",
        data={"biller_id": "citypower", "consumer_number": "900112233"},
    )
    assert paid.status_code == 200
    assert "BBPS-style" in paid.text

    latest = store.customer_transactions("C0101")[0]
    assert latest.action == "bill_payment"
    assert latest.rail == "bbps"
    assert latest.payee_type == "biller"
    assert latest.payee_id == "bbps:citypower/900112233"

    again = client.post(
        "/bills/pay",
        data={"biller_id": "citypower", "consumer_number": "900112233"},
    )
    assert again.status_code == 400


def test_payment_requests_with_notes_and_support_chat() -> None:
    client, store = _make_client()
    _login(client)

    reqs = client.get("/requests")
    assert reqs.status_code == 200
    assert "Split dinner bill from Friday" in reqs.text
    assert 'id="request-pay-req_101"' in reqs.text
    assert 'id="request-decline-req_102"' in reqs.text

    pay_resp = client.post("/requests/req_101/respond", data={"decision": "pay"})
    assert pay_resp.status_code == 200
    assert store.customer_transactions("C0101")[0].action == "request_payment"

    dec_resp = client.post("/requests/req_102/respond", data={"decision": "decline"})
    assert dec_resp.status_code == 200
    assert "Declined request" in dec_resp.text

    chat = client.post("/support", data={"message": "How do BBPS bills work?"})
    assert chat.status_code == 200
    assert 'id="support-chat-box"' in chat.text
    assert "Fetch Bill" in chat.text


def test_rail_helpers() -> None:
    assert format_payee_id("upi", "person", "Meera.Sharma@okfake") == "upi:meera.sharma@okfake"
    assert (
        format_payee_id("generic", "person", "12345", ifsc="kyab0000101")
        == "acct:12345@KYAB0000101"
    )
    assert (
        format_payee_id("bbps", "biller", "900112233", biller_id="CityPower")
        == "bbps:citypower/900112233"
    )
    assert lookup_payee_name("upi", "upi:meera.sharma@okfake") == "Meera Sharma"
    assert lookup_payee_name("generic", "acct:12345@KYAB0000101") is None


def _add_payee(client: TestClient, rail: str, identifier: str, ifsc: str = ""):
    data = {"display_name": "Test Payee", "rail": rail, "identifier": identifier, "ifsc": ifsc}
    return client.post("/payees", data=data)


def test_typed_payees_are_normalised_or_refused() -> None:
    # Payee ids follow contracts/EVENTS.md, built by common/identifiers.py.
    client, store = _make_client()
    _login(client)
    spaced = _add_payee(client, "generic", "5010 0012 3456", "kyab0000303")
    assert spaced.status_code == 200
    saved = [p.payee_id for p in store.payees_by_customer["C0101"]]
    assert "acct:501000123456@KYAB0000303" in saved

    for rail, identifier, ifsc in [
        ("upi", "ramesh", ""),  # no "@bank"
        ("generic", "50100012", "KYAB000010"),  # a 10-character IFSC
        ("generic", "50100012", "KYABO000101"),  # letter O where RBI puts a zero
        ("generic", "12a45", "KYAB0000303"),  # letters in an account number
    ]:
        refused = _add_payee(client, rail, identifier, ifsc)
        assert refused.status_code == 400
        assert "name@bank" in refused.text
    assert len(store.payees_by_customer["C0101"]) == len(saved)  # nothing broken was saved


def test_manual_transfer_and_bill_fetch_accept_spaces_and_casing() -> None:
    client, store = _make_client()
    _login(client)
    data = {
        "rail": "upi",
        "saved_payee_id": "",
        "manual_identifier": " Rohan.Verma@OKFake ",
        "manual_ifsc": "",
        "manual_name": "",
        "amount_inr": "100",
        "note": "",
    }
    assert client.post("/transfer", data=data).status_code == 200
    assert store.customer_transactions("C0101")[0].payee_id == "upi:rohan.verma@okfake"

    fetched = client.post(
        "/bills/fetch", data={"biller_id": "CityPower", "consumer_number": "900 112 233"}
    )
    assert fetched.status_code == 200
    assert "1,840.00" in fetched.text


def test_a_payee_id_with_a_trailing_newline_is_invalid() -> None:
    # Python's $ also matches before a final newline; the check must not.
    assert is_valid_payee_id("upi:ramesh@okfake")
    assert not is_valid_payee_id("upi:ramesh@okfake\n")


def test_seed_and_directory_payee_ids_are_already_normalised() -> None:
    store = seed_store()
    ids = [p.payee_id for payees in store.payees_by_customer.values() for p in payees]
    ids += [t.payee_id for cid in store.customers for t in store.customer_transactions(cid)]
    ids += list(SYNTHETIC_DIRECTORY)
    assert ids
    for payee_id in ids:
        assert normalise_payee_id(payee_id) == payee_id
