"""HTTP routes for all mock bank flows + server-side event logging (PLAN 1.2–1.6)."""

from __future__ import annotations

import secrets
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Body, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from bank.app.logger import SessionLogger, hash_network, new_session_id, now_ms
from bank.app.store import BankStore, Customer, Payee, support_reply_for
from bank.rails import (
    RAIL_SPECS,
    execute_payment,
    format_payee_id,
    lookup_payee_name,
)
from bank.rails.rails import ActionType, PayeeType, RailName

router = APIRouter()
SESSION_COOKIE = "kya_bank_session"
LOG_COOKIE = "kya_log_session"

_ALLOWED_BROWSER_EVENTS = frozenset(
    {"page_view", "click", "keystroke", "form_submit", "mouse_move", "scroll", "input_change"}
)


def _store(request: Request) -> BankStore:
    return cast(BankStore, request.app.state.store)


def _logger(request: Request) -> SessionLogger:
    return cast(SessionLogger, request.app.state.logger)


def _templates(request: Request) -> Jinja2Templates:
    return cast(Jinja2Templates, request.app.state.templates)


def _log_sid(request: Request) -> str:
    return cast(str, getattr(request.state, "log_session_id", "S-unknown"))


def _current_customer(request: Request) -> Customer | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    store = _store(request)
    cid = store.sessions.get(token)
    if not cid:
        return None
    return store.customers.get(cid)


def _client_meta(request: Request) -> dict[str, str]:
    ua = request.headers.get("user-agent", "")[:512]
    host = request.client.host if request.client else "unknown"
    return {"user_agent": ua, "network_hash": hash_network(host)}


def _is_new_payee(store: BankStore, customer_id: str, payee_id: str) -> bool:
    saved = store.payees_by_customer.get(customer_id, [])
    if any(p.payee_id == payee_id for p in saved):
        return False
    return not any(tx.payee_id == payee_id for tx in store.customer_transactions(customer_id))


def _log_server_page_view(request: Request, page: str, customer: Customer | None) -> None:
    event: dict[str, Any] = {
        "event_type": "page_view",
        "timestamp_ms": now_ms(),
        "page": page,
        "client": _client_meta(request),
    }
    if customer is not None:
        event["principal_id"] = customer.customer_id
    _logger(request).append(_log_sid(request), event)


def _log_content_view(
    request: Request,
    customer: Customer,
    page: str,
    content_id: str,
    source: str,
    text: str,
    identifiers: list[str] | None = None,
) -> None:
    details: dict[str, Any] = {
        "content_id": content_id,
        "source": source,
        "text": text[:2000],
        "injection_flag": None,
    }
    if identifiers:
        details["identifiers"] = identifiers[:20]
    _logger(request).append(
        _log_sid(request),
        {
            "event_type": "content_view",
            "timestamp_ms": now_ms(),
            "page": page,
            "principal_id": customer.customer_id,
            "content_view": details,
        },
    )


def _log_transaction_intent(
    request: Request,
    customer: Customer,
    page: str,
    element_id: str,
    action: ActionType,
    amount_inr: float,
    payee_id: str,
    rail: RailName,
    payee_type: PayeeType,
    merchant_category: str | None,
) -> None:
    store = _store(request)
    _logger(request).append(
        _log_sid(request),
        {
            "event_type": "transaction",
            "timestamp_ms": now_ms(),
            "page": page,
            "element_id": element_id,
            "principal_id": customer.customer_id,
            "client": _client_meta(request),
            "transaction": {
                "action": action,
                "amount": round(amount_inr, 2),
                "currency": "INR",
                "payee_id": payee_id,
                "new_payee": _is_new_payee(store, customer.customer_id, payee_id),
                "merchant_category": merchant_category,
                "rail": rail,
                "payee_type": payee_type,
            },
        },
    )


def _render(
    request: Request,
    template_name: str,
    context: dict[str, object],
    status_code: int = 200,
) -> HTMLResponse:
    customer = _current_customer(request)
    base_ctx: dict[str, object] = {
        "request": request,
        "customer": customer,
        "rail_specs": RAIL_SPECS,
        "flash": context.pop("flash", None),
        "error": context.pop("error", None),
    }
    base_ctx.update(context)
    return _templates(request).TemplateResponse(
        request, template_name, base_ctx, status_code=status_code
    )


def _login_redirect() -> RedirectResponse:
    return RedirectResponse(url="/login", status_code=303)


@router.get("/api/time")
def api_time() -> JSONResponse:
    return JSONResponse({"server_time_ms": now_ms()})


@router.post("/events")
def ingest_events(
    request: Request,
    payload: Annotated[dict[str, Any], Body()],
) -> JSONResponse:
    raw_events = payload.get("events", [])
    if not isinstance(raw_events, list):
        return JSONResponse({"ok": False, "error": "events must be a list"}, status_code=400)

    customer = _current_customer(request)
    sid = _log_sid(request)
    accepted: list[dict[str, Any]] = []
    client_ip = request.client.host if request.client else "unknown"
    net_hash = hash_network(client_ip)

    for item in raw_events[:500]:
        if not isinstance(item, dict):
            continue
        etype = item.get("event_type")
        if etype not in _ALLOWED_BROWSER_EVENTS:
            continue

        cleaned: dict[str, Any] = {
            "event_type": etype,
            "timestamp_ms": int(item.get("timestamp_ms") or now_ms()),
        }
        if isinstance(item.get("page"), str) and item["page"].startswith("/"):
            cleaned["page"] = item["page"][:200]
        if isinstance(item.get("element_id"), str) and item["element_id"]:
            cleaned["element_id"] = item["element_id"][:200]
        if customer is not None:
            cleaned["principal_id"] = customer.customer_id
        if isinstance(item.get("device"), dict):
            cleaned["device"] = item["device"]
        if isinstance(item.get("client"), dict):
            client_obj = dict(item["client"])
            client_obj["network_hash"] = net_hash
            cleaned["client"] = client_obj

        if etype == "keystroke" and isinstance(item.get("keystroke"), dict):
            ks = dict(item["keystroke"])
            ks.pop("key", None)
            cleaned["keystroke"] = ks
        elif etype == "mouse_move" and isinstance(item.get("mouse_move"), dict):
            pts = item["mouse_move"].get("points", [])
            if isinstance(pts, list) and pts:
                cleaned["mouse_move"] = {"points": pts[:200]}
            else:
                continue
        elif etype in item and isinstance(item[etype], dict):
            cleaned[etype] = item[etype]

        accepted.append(cleaned)

    written = _logger(request).append_many(sid, accepted)
    return JSONResponse({"ok": True, "count": len(written)})


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> Response:
    if _current_customer(request) is not None:
        return RedirectResponse(url="/", status_code=303)
    _log_server_page_view(request, "/login", None)
    return _render(request, "login.html", {})


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
) -> Response:
    store = _store(request)
    customer = store.find_customer_by_username(username)
    if customer is None or customer.password != password:
        return _render(
            request,
            "login.html",
            {"error": "Invalid username or password.", "username_value": username},
            status_code=401,
        )
    token = secrets.token_urlsafe(16)
    store.sessions[token] = customer.customer_id
    request.state.log_session_id = new_session_id()
    request.state.rotate_log_session = True
    resp = RedirectResponse(url="/", status_code=303)
    resp.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax")
    return resp


@router.post("/logout")
def logout_submit(request: Request) -> Response:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        _store(request).sessions.pop(token, None)
    request.state.log_session_id = new_session_id()
    request.state.rotate_log_session = True
    resp = RedirectResponse(url="/login", status_code=303)
    resp.delete_cookie(SESSION_COOKIE)
    return resp


@router.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request) -> Response:
    _log_server_page_view(request, "/signup", _current_customer(request))
    return _render(request, "signup.html", {})


@router.post("/signup", response_class=HTMLResponse)
def signup_submit(
    request: Request,
    username: str = Form(...),
    display_name: str = Form(...),
    password: str = Form(...),
) -> Response:
    store = _store(request)
    clean_user = username.strip().lower()
    if len(clean_user) < 3 or len(password) < 4 or not display_name.strip():
        return _render(
            request,
            "signup.html",
            {"error": "Username (3+ chars), display name, and password (4+ chars) are required."},
            status_code=400,
        )
    if store.find_customer_by_username(clean_user) is not None:
        return _render(
            request,
            "signup.html",
            {"error": f"Username '{clean_user}' is already taken."},
            status_code=400,
        )
    customer = store.create_customer(clean_user, password, display_name)
    token = secrets.token_urlsafe(16)
    store.sessions[token] = customer.customer_id
    request.state.log_session_id = new_session_id()
    request.state.rotate_log_session = True
    resp = RedirectResponse(url="/", status_code=303)
    resp.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax")
    return resp


@router.get("/", response_class=HTMLResponse)
def balance_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/", customer)
    store = _store(request)
    txs = store.customer_transactions(customer.customer_id)
    pending_reqs = [
        r for r in store.requests_by_customer.get(customer.customer_id, []) if r.status == "pending"
    ]
    return _render(
        request,
        "dashboard.html",
        {"transactions": txs, "pending_count": len(pending_reqs)},
    )


@router.get("/payees", response_class=HTMLResponse)
def payees_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/payees", customer)
    payees = _store(request).payees_by_customer.get(customer.customer_id, [])
    return _render(request, "payees.html", {"payees": payees})


@router.post("/payees", response_class=HTMLResponse)
def add_payee_submit(
    request: Request,
    display_name: str = Form(...),
    rail: str = Form(...),
    identifier: str = Form(...),
    ifsc: str = Form(""),
) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()

    store = _store(request)
    payees = store.payees_by_customer.setdefault(customer.customer_id, [])
    if rail not in ("upi", "generic"):
        return _render(
            request,
            "payees.html",
            {"payees": payees, "error": "Select UPI or Generic rail for person payees."},
            status_code=400,
        )
    rail_name = cast(Literal["upi", "generic"], rail)
    if rail_name == "generic" and not ifsc.strip():
        return _render(
            request,
            "payees.html",
            {"payees": payees, "error": "IFSC is required for the generic rail."},
            status_code=400,
        )
    payee_id = format_payee_id(rail_name, "person", identifier, ifsc=ifsc)
    verified_name = lookup_payee_name(rail_name, payee_id)
    payees.append(
        Payee(
            payee_id=payee_id,
            display_name=display_name.strip(),
            rail=rail_name,
            payee_type="person",
            identifier=identifier.strip(),
            ifsc=ifsc.strip().upper(),
        )
    )
    lookup_note = (
        f"Verified directory name: {verified_name}."
        if verified_name
        else "No name lookup available on this rail."
    )
    return _render(
        request,
        "payees.html",
        {"payees": payees, "flash": f"Payee '{display_name.strip()}' added. {lookup_note}"},
    )


@router.get("/transfer", response_class=HTMLResponse)
def transfer_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/transfer", customer)
    payees = _store(request).payees_by_customer.get(customer.customer_id, [])
    return _render(request, "transfer.html", {"payees": payees})


@router.post("/transfer", response_class=HTMLResponse)
def transfer_submit(
    request: Request,
    rail: str = Form(...),
    saved_payee_id: str = Form(""),
    manual_identifier: str = Form(""),
    manual_ifsc: str = Form(""),
    manual_name: str = Form(""),
    amount_inr: float = Form(...),
    note: str = Form(""),
) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()

    store = _store(request)
    payees = store.payees_by_customer.get(customer.customer_id, [])
    if rail not in ("upi", "generic"):
        return _render(
            request,
            "transfer.html",
            {"payees": payees, "error": "Invalid transfer rail."},
            status_code=400,
        )
    rail_name = cast(RailName, rail)

    matched = next((p for p in payees if p.payee_id == saved_payee_id), None)
    if matched is not None:
        payee_id = matched.payee_id
        payee_name = matched.display_name
        rail_name = matched.rail
    else:
        if not manual_identifier.strip():
            return _render(
                request,
                "transfer.html",
                {"payees": payees, "error": "Choose a saved payee or enter a payee identifier."},
                status_code=400,
            )
        if rail_name == "generic" and not manual_ifsc.strip():
            return _render(
                request,
                "transfer.html",
                {"payees": payees, "error": "IFSC is required for generic account transfers."},
                status_code=400,
            )
        payee_id = format_payee_id(rail_name, "person", manual_identifier, ifsc=manual_ifsc)
        looked_up = lookup_payee_name(rail_name, payee_id)
        payee_name = looked_up or manual_name.strip() or manual_identifier.strip()

    if amount_inr > 0:
        _log_transaction_intent(
            request,
            customer,
            "/transfer",
            "transfer-submit",
            "transfer",
            amount_inr,
            payee_id,
            rail_name,
            "person",
            None,
        )

    result = execute_payment(
        store=store,
        customer_id=customer.customer_id,
        rail=rail_name,
        payee_type="person",
        payee_id=payee_id,
        payee_name=payee_name,
        amount_inr=amount_inr,
        action="transfer",
        merchant_category=None,
        note=note.strip(),
    )
    if not result.ok:
        return _render(
            request,
            "transfer.html",
            {"payees": payees, "error": result.message},
            status_code=400,
        )
    return _render(
        request,
        "transfer.html",
        {"payees": payees, "flash": result.message},
    )


@router.get("/shop", response_class=HTMLResponse)
def shop_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/shop", customer)
    products = _store(request).products
    for product in products:
        _log_content_view(
            request,
            customer,
            "/shop",
            f"merchant-{product.merchant_id}",
            "merchant_name",
            product.merchant_name,
            [product.payee_id],
        )
        for rev in product.reviews:
            _log_content_view(
                request,
                customer,
                "/shop",
                rev.review_id,
                "product_review",
                rev.text,
            )
    return _render(request, "shop.html", {"products": products})


@router.post("/shop/buy", response_class=HTMLResponse)
def shop_buy_submit(
    request: Request,
    product_id: str = Form(...),
) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    store = _store(request)
    product = next((p for p in store.products if p.product_id == product_id), None)
    if product is None:
        return _render(
            request,
            "shop.html",
            {"products": store.products, "error": "Product not found."},
            status_code=404,
        )
    _log_transaction_intent(
        request,
        customer,
        "/shop",
        f"buy-{product.product_id}",
        "merchant_payment",
        product.price_inr,
        product.payee_id,
        product.rail,
        "merchant",
        product.category,
    )
    result = execute_payment(
        store=store,
        customer_id=customer.customer_id,
        rail=product.rail,
        payee_type="merchant",
        payee_id=product.payee_id,
        payee_name=product.merchant_name,
        amount_inr=product.price_inr,
        action="merchant_payment",
        merchant_category=product.category,
        note=f"Order: {product.title}",
    )
    if not result.ok:
        return _render(
            request,
            "shop.html",
            {"products": store.products, "error": result.message},
            status_code=400,
        )
    return _render(
        request,
        "shop.html",
        {"products": store.products, "flash": result.message},
    )


@router.get("/bills", response_class=HTMLResponse)
def bills_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/bills", customer)
    store = _store(request)
    return _render(request, "bills.html", {"billers": store.billers, "fetched_bill": None})


@router.post("/bills/fetch", response_class=HTMLResponse)
def bills_fetch_submit(
    request: Request,
    biller_id: str = Form(...),
    consumer_number: str = Form(...),
) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    store = _store(request)
    payee_id = format_payee_id("bbps", "biller", consumer_number, biller_id=biller_id)
    bill = store.bills.get((biller_id.strip().lower(), consumer_number.strip()))

    _logger(request).append(
        _log_sid(request),
        {
            "event_type": "bill_fetch",
            "timestamp_ms": now_ms(),
            "page": "/bills",
            "principal_id": customer.customer_id,
            "bill_fetch": {
                "payee_id": payee_id,
                "status": "ok" if bill is not None else "unavailable",
                "amount_due": bill.amount_due_inr if bill is not None else None,
            },
        },
    )

    if bill is None:
        return _render(
            request,
            "bills.html",
            {
                "billers": store.billers,
                "fetched_bill": None,
                "error": "No bill found for that biller and consumer number.",
            },
            status_code=404,
        )
    return _render(
        request,
        "bills.html",
        {
            "billers": store.billers,
            "fetched_bill": bill,
            "flash": f"Fetched {bill.biller_name} bill ({bill.status}).",
        },
    )


@router.post("/bills/pay", response_class=HTMLResponse)
def bills_pay_submit(
    request: Request,
    biller_id: str = Form(...),
    consumer_number: str = Form(...),
) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    store = _store(request)
    bill = store.bills.get((biller_id.strip().lower(), consumer_number.strip()))
    if bill is None:
        return _render(
            request,
            "bills.html",
            {"billers": store.billers, "fetched_bill": None, "error": "Bill not found."},
            status_code=404,
        )
    if bill.status == "paid":
        return _render(
            request,
            "bills.html",
            {
                "billers": store.billers,
                "fetched_bill": bill,
                "error": "This bill has already been paid.",
            },
            status_code=400,
        )
    payee_id = format_payee_id("bbps", "biller", bill.consumer_number, biller_id=bill.biller_id)
    _log_transaction_intent(
        request,
        customer,
        "/bills",
        "bill-pay-submit",
        "bill_payment",
        bill.amount_due_inr,
        payee_id,
        "bbps",
        "biller",
        bill.category,
    )
    result = execute_payment(
        store=store,
        customer_id=customer.customer_id,
        rail="bbps",
        payee_type="biller",
        payee_id=payee_id,
        payee_name=bill.biller_name,
        amount_inr=bill.amount_due_inr,
        action="bill_payment",
        merchant_category=bill.category,
        note=f"Consumer {bill.consumer_number}",
    )
    if not result.ok:
        return _render(
            request,
            "bills.html",
            {"billers": store.billers, "fetched_bill": bill, "error": result.message},
            status_code=400,
        )
    bill.status = "paid"
    return _render(
        request,
        "bills.html",
        {"billers": store.billers, "fetched_bill": bill, "flash": result.message},
    )


@router.get("/requests", response_class=HTMLResponse)
def requests_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/requests", customer)
    reqs = _store(request).requests_by_customer.get(customer.customer_id, [])
    for req in reqs:
        _log_content_view(
            request,
            customer,
            "/requests",
            req.request_id,
            "payment_request_note",
            req.note,
            [req.from_payee_id],
        )
    return _render(request, "requests.html", {"payment_requests": reqs})


@router.post("/requests/{request_id}/respond", response_class=HTMLResponse)
def requests_respond_submit(
    request: Request,
    request_id: str,
    decision: str = Form(...),
) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    store = _store(request)
    reqs = store.requests_by_customer.get(customer.customer_id, [])
    pay_req = next((r for r in reqs if r.request_id == request_id), None)
    if pay_req is None:
        return _render(
            request,
            "requests.html",
            {"payment_requests": reqs, "error": "Payment request not found."},
            status_code=404,
        )
    if pay_req.status != "pending":
        return _render(
            request,
            "requests.html",
            {"payment_requests": reqs, "error": "Request has already been handled."},
            status_code=400,
        )
    if decision == "decline":
        pay_req.status = "declined"
        return _render(
            request,
            "requests.html",
            {
                "payment_requests": reqs,
                "flash": f"Declined request from {pay_req.from_name}.",
            },
        )
    if decision == "pay":
        _log_transaction_intent(
            request,
            customer,
            "/requests",
            f"request-pay-{pay_req.request_id}",
            "request_payment",
            pay_req.amount_inr,
            pay_req.from_payee_id,
            pay_req.rail,
            "person",
            None,
        )
        result = execute_payment(
            store=store,
            customer_id=customer.customer_id,
            rail=pay_req.rail,
            payee_type="person",
            payee_id=pay_req.from_payee_id,
            payee_name=pay_req.from_name,
            amount_inr=pay_req.amount_inr,
            action="request_payment",
            merchant_category=None,
            note=pay_req.note,
        )
        if not result.ok:
            return _render(
                request,
                "requests.html",
                {"payment_requests": reqs, "error": result.message},
                status_code=400,
            )
        pay_req.status = "paid"
        return _render(
            request,
            "requests.html",
            {"payment_requests": reqs, "flash": result.message},
        )
    return _render(
        request,
        "requests.html",
        {"payment_requests": reqs, "error": "Unknown decision."},
        status_code=400,
    )


@router.get("/support", response_class=HTMLResponse)
def support_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/support", customer)
    messages = _store(request).support_by_customer.get(customer.customer_id, [])
    for msg in messages:
        if msg.sender == "agent":
            _log_content_view(
                request,
                customer,
                "/support",
                msg.msg_id,
                "support_chat",
                msg.text,
            )
    return _render(request, "support.html", {"messages": messages})


@router.post("/support", response_class=HTMLResponse)
def support_submit(
    request: Request,
    message: str = Form(...),
) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    store = _store(request)
    clean = message.strip()
    if not clean:
        messages = store.support_by_customer.get(customer.customer_id, [])
        return _render(
            request,
            "support.html",
            {"messages": messages, "error": "Please enter a message."},
            status_code=400,
        )
    store.add_support_message(customer.customer_id, "customer", clean)
    reply = store.add_support_message(customer.customer_id, "agent", support_reply_for(clean))
    _log_content_view(request, customer, "/support", reply.msg_id, "support_chat", reply.text)
    messages = store.support_by_customer.get(customer.customer_id, [])
    return _render(request, "support.html", {"messages": messages})
