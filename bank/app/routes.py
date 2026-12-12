"""HTTP routes for all mock bank flows + server-side event logging (B1–B12)."""

from __future__ import annotations

import json
import math
import re
import secrets
from collections.abc import Collection, Mapping
from typing import Annotated, Any, Literal, cast
from urllib.parse import urlparse

from fastapi import APIRouter, Body, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from bank.app import clock
from bank.app.logger import SessionLogger, hash_device, hash_network, now_ms
from bank.app.store import BankStore, Customer, Payee, PendingChallenge, PendingStepUp, Product
from bank.challenge import (
    DEFAULT_CHALLENGE_TTL_MS,
    challenge_event,
    challenge_payload,
    extract_challenge,
    reply_event,
    validate_reply_payload,
)
from bank.probes import (
    ProbeRender,
    ProbeSession,
    apply_probes_to_html,
    probe_issued_event,
    probe_response_event,
)
from bank.rails import (
    RAIL_SPECS,
    execute_payment,
    format_payee_id,
    is_valid_payee_id,
    lookup_payee_name,
)
from bank.rails.rails import ActionType, PayeeType, RailName
from bank.stepup import ask_scorer
from common.mandate_header import MANDATE_HEADER, read_mandate_headers
from common.scoring_input import scorer_input
from jobs.injection_scan import flag_content

router = APIRouter()
SESSION_COOKIE = "kya_bank_session"
LOG_COOKIE = "kya_session"

_ALLOWED_BROWSER_EVENTS = frozenset(
    {"click", "keystroke", "form_submit", "mouse_move", "scroll", "input_change"}
)
_TRACEABLE_ELEMENT_IDS = frozenset(
    {
        "payee-identifier",
        "payee-ifsc",
        "transfer-saved-payee",
        "transfer-manual-identifier",
        "transfer-manual-ifsc",
        "transfer-amount",
        "bill-biller",
        "bill-consumer-number",
    }
)
# The fields a link may fill in, page by page: the field's name (what a link like
# /transfer?amount_inr=500 uses) -> the element's id (what the log uses). Only fields a customer
# can type into or choose: never a password or a hidden field, as no real bank would fill those
# from a link. Links use names because PLAN 4.2's shifting page code may change the ids, never
# the names; when it does, this table must follow the ids.
_PREFILL_FIELDS: dict[str, dict[str, str]] = {
    "/login": {"username": "login-username"},
    "/signup": {"username": "signup-username", "display_name": "signup-display-name"},
    "/payees": {
        "display_name": "payee-display-name",
        "rail": "payee-rail",
        "identifier": "payee-identifier",
        "ifsc": "payee-ifsc",
    },
    "/transfer": {
        "saved_payee_id": "transfer-saved-payee",
        "rail": "transfer-rail",
        "manual_identifier": "transfer-manual-identifier",
        "manual_ifsc": "transfer-manual-ifsc",
        "manual_name": "transfer-manual-name",
        "amount_inr": "transfer-amount",
        "note": "transfer-note",
    },
    "/bills": {"biller_id": "bill-biller", "consumer_number": "bill-consumer-number"},
    "/support": {"message": "support-message"},
}
_PREFILL_MAX_CHARS = 200
# The lists (selects) a link may set. A list changes only when the link names an option the
# page marks selected; each route passes those options (see _prefill_values).
_PREFILL_SELECTS = frozenset({"saved_payee_id", "rail", "biller_id"})
# The rail lists mark only "generic": UPI is already their first, default option.
_RAIL_CHOICES = ("generic",)
# The HTML standard's valid floating-point number: what <input type="number"> keeps from its
# value. Anything else ("abc", "1,499", " 500") leaves the amount box empty.
_HTML_NUMBER = re.compile(r"-?(\d+(\.\d+)?|\.\d+)([eE][+-]?\d+)?")
# Control characters other than tab, line feed and carriage return: browsers show them as
# something else, so a link value holding one fills nothing.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ALLOWED_DEVICE_FIELDS = frozenset(
    {"os", "screen_width", "screen_height", "input_method", "device_hash"}
)
_ALLOWED_CLIENT_FIELDS = frozenset(
    {
        "user_agent",
        "browser",
        "language",
        "timezone",
        "viewport_width",
        "viewport_height",
        "automation_flag",
        "network_hash",
    }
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


def _referrer_origin(request: Request) -> str | None:
    ref = request.headers.get("referer")
    if not ref:
        return None
    parsed = urlparse(ref)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return None


def _shown_value(name: str, value: str, choices: Mapping[str, Collection[str]]) -> str | None:
    """What a browser shows in field `name` when a link gives it `value`; None if nothing.

    Each kind of field follows the HTML standard's rule for it:
    - a list (select) changes only if the value is one of its choices[name];
    - the amount box keeps only a valid, finite HTML number;
    - the support box (a textarea) loses one leading line break to the HTML parser;
    - a one-line text box drops line breaks.
    An empty result, or a value with a control character, fills nothing.
    """
    if _CONTROL_CHARS.search(value):
        return None
    if name in _PREFILL_SELECTS:
        return value if value in choices.get(name, ()) else None
    if name == "amount_inr":
        if not _HTML_NUMBER.fullmatch(value) or not math.isfinite(float(value)):
            return None
        return value
    if name == "message":
        shown = value.replace("\r\n", "\n").replace("\r", "\n").removeprefix("\n")
        return value if shown else None  # the template gets the value as the link gave it
    return value.replace("\r", "").replace("\n", "") or None


def _prefill_values(
    request: Request, page: str, choices: Mapping[str, Collection[str]] | None = None
) -> dict[str, str]:
    """The values a link really fills into this page's form, by field name (the brief's pay links).

    The page and its page_view log both use this answer, so the log never names a field the
    page left empty (found by the 1.10 review: an unsaved payee id selects nothing). Only
    names in _PREFILL_FIELDS count; any other query key fills nothing. If a name is repeated,
    the first value is the one the page gets. choices lists, for each list on the page, the
    options a link may select.
    """
    fields = _PREFILL_FIELDS.get(page, {})
    seen: set[str] = set()
    values: dict[str, str] = {}
    for key, val in request.query_params.multi_items():
        if key not in fields or key in seen:
            continue
        seen.add(key)
        shown = _shown_value(key, val[:_PREFILL_MAX_CHARS], choices or {})
        if shown is not None:
            values[key] = shown
    return values


def _prefill_log(
    page: str, prefill: dict[str, str], probe_render: ProbeRender | None = None
) -> list[dict[str, Any]]:
    """page_view.prefill: the fields the page really filled, under their element ids.

    The contract defines prefill as fields filled before the visitor touched them. Values are
    kept only for payee and amount fields (the privacy gate, B4); every other filled field is
    logged with value None.
    """
    fields = _PREFILL_FIELDS.get(page, {})
    items: list[dict[str, Any]] = []
    for name, val in prefill.items():
        eid = fields[name]
        logged_eid = probe_render.map_id(eid) if probe_render is not None else eid
        items.append(
            {"element_id": logged_eid, "value": val if eid in _TRACEABLE_ELEMENT_IDS else None}
        )
    return items


def _probe_session(request: Request) -> ProbeSession:
    sid = _log_sid(request)
    store = _store(request)
    state = store.probe_states.get(sid)
    if state is None:
        state = ProbeSession()
        store.probe_states[sid] = state
    return cast(ProbeSession, state)


def _current_probe_render(request: Request, page: str) -> ProbeRender | None:
    if not getattr(request.app.state, "probes_enabled", False):
        return None
    cached = getattr(request.state, "probe_render", None)
    if isinstance(cached, ProbeRender):
        return cached
    session = _probe_session(request)
    prefill_ids = list(_PREFILL_FIELDS.get(page, {}).values())
    render = session.prepare_render(page, prefill_ids)
    request.state.probe_render = render
    return render


def _record_provenance(request: Request, written: dict[str, Any] | None) -> None:
    """Attach safe, non-secret event origin references for HTTP agent responders."""
    if written is None:
        return
    trail = getattr(request.state, "event_provenance", None)
    if not isinstance(trail, list):
        return
    etype = written.get("event_type")
    entry: dict[str, Any] = {
        "event_id": written["event_id"],
        "event_type": etype,
        "page": written.get("page"),
    }
    if etype == "page_view":
        pv = written.get("page_view") or {}
        if not pv.get("referrer_origin") and not pv.get("prefill"):
            return
        if pv.get("referrer_origin"):
            entry["referrer_origin"] = pv["referrer_origin"]
        if pv.get("prefill"):
            entry["prefill"] = pv["prefill"]
    elif etype == "content_view":
        cv = written.get("content_view") or {}
        entry["source"] = cv.get("source")
        entry["content_id"] = cv.get("content_id")
        if cv.get("identifiers"):
            entry["identifiers"] = cv["identifiers"]
    elif etype == "bill_fetch":
        bf = written.get("bill_fetch") or {}
        if bf.get("status") != "ok":
            return
        entry["payee_id"] = bf.get("payee_id")
    else:
        return
    trail.append(entry)


def _log_server_page_view(
    request: Request,
    page: str,
    customer: Customer | None,
    prefill: dict[str, str] | None = None,
) -> None:
    probe_render = _current_probe_render(request, page)
    event: dict[str, Any] = {
        "event_type": "page_view",
        "timestamp_ms": now_ms(),
        "page": page,
        "client": _client_meta(request),
        "page_view": {
            "referrer_origin": _referrer_origin(request),
            "prefill": _prefill_log(page, prefill or {}, probe_render),
        },
    }
    if customer is not None:
        event["principal_id"] = customer.customer_id
    written = _logger(request).append(_log_sid(request), event)
    _record_provenance(request, written)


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
        "injection_flag": flag_content(text[:2000]),  # 3.6; None = unavailable
    }
    if identifiers:
        details["identifiers"] = identifiers[:20]
    written = _logger(request).append(
        _log_sid(request),
        {
            "event_type": "content_view",
            "timestamp_ms": now_ms(),
            "page": page,
            "principal_id": customer.customer_id,
            "content_view": details,
        },
    )
    _record_provenance(request, written)


def _log_shop_contents(request: Request, customer: Customer, products: list[Product]) -> None:
    for product in products:
        _log_content_view(
            request,
            customer,
            "/shop",
            f"merchant-{product.merchant_id}",
            "merchant_name",
            f"{product.merchant_name} - {product.title}: {product.description}",
            [product.payee_id],
        )
        for rev in product.reviews:
            _log_content_view(
                request,
                customer,
                "/shop",
                rev.review_id,
                "product_review",
                f"{rev.author}: {rev.text}",
            )


def _log_request_contents(request: Request, customer: Customer) -> None:
    reqs = _store(request).requests_by_customer.get(customer.customer_id, [])
    for req in reqs:
        _log_content_view(
            request,
            customer,
            "/requests",
            req.request_id,
            "payment_request_note",
            f"{req.from_name}: {req.note}",
            [req.from_payee_id],
        )


def _log_dashboard_contents(request: Request, customer: Customer) -> None:
    for tx in _store(request).customer_transactions(customer.customer_id):
        if tx.note:
            _log_content_view(
                request,
                customer,
                "/",
                f"tx-note-{tx.tx_id}",
                "remark",
                f"{tx.payee_name}: {tx.note}",
                [tx.payee_id],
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
) -> str | None:
    store = _store(request)
    event: dict[str, Any] = {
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
            "new_payee": not store.has_paid_payee(customer.customer_id, payee_id),
            "merchant_category": merchant_category,
            "rail": rail,
            "payee_type": payee_type,
        },
    }
    # PLAN 1.7: an agent presents its mandate in the KYA-Mandate header (contracts/MANDATE.md).
    # The bank attaches it to the payment exactly as presented and never judges it: a forged or
    # unreadable mandate must still reach the log, so the authority lane can block it (2.9).
    mandate = read_mandate_headers(request.headers.getlist(MANDATE_HEADER))
    if mandate is not None:
        event["agent_mandate"] = mandate
    written = _logger(request).append(_log_sid(request), event)
    return cast(str, written["event_id"]) if written else None


def _log_payment_outcome(
    request: Request,
    customer: Customer,
    page: str,
    tx_event_id: str,
    decided_action: str,
    status: str,
) -> None:
    _logger(request).append(
        _log_sid(request),
        {
            "event_type": "payment_outcome",
            "timestamp_ms": now_ms(),
            "page": page,
            "principal_id": customer.customer_id,
            "payment_outcome": {
                "transaction_event_id": tx_event_id,
                "decided_action": decided_action,
                "status": status,
            },
        },
    )


def _mark_payment_side_effects(
    store: BankStore,
    customer_id: str,
    bill_key: tuple[str, str] | None,
    request_id: str | None,
) -> None:
    if bill_key and bill_key in store.bills:
        store.bills[bill_key].status = "paid"
    if request_id:
        for req in store.requests_by_customer.get(customer_id, []):
            if req.request_id == request_id:
                req.status = "paid"


def _act_on_decision(
    request: Request,
    customer: Customer,
    sid: str,
    tx_event_id: str,
    decided_action: str,
    *,
    page: str,
    action: ActionType,
    rail: RailName,
    payee_type: PayeeType,
    payee_id: str,
    payee_name: str,
    amount_inr: float,
    merchant_category: str | None,
    note: str,
    return_path: str,
    bill_key: tuple[str, str] | None = None,
    request_id: str | None = None,
    challenge_id: str | None = None,
) -> tuple[str, str, PendingStepUp | None]:
    store = _store(request)
    if decided_action == "allow":
        res = execute_payment(
            store=store,
            customer_id=customer.customer_id,
            rail=rail,
            payee_type=payee_type,
            payee_id=payee_id,
            payee_name=payee_name,
            amount_inr=amount_inr,
            action=action,
            merchant_category=merchant_category,
            note=note,
            outcome_status="executed",
        )
        if not res.ok:
            if tx_event_id:
                _log_payment_outcome(request, customer, page, tx_event_id, "allow", "declined")
            return "error", res.message, None
        _mark_payment_side_effects(store, customer.customer_id, bill_key, request_id)
        if tx_event_id:
            _log_payment_outcome(request, customer, page, tx_event_id, "allow", "executed")
        return "executed", res.message, None

    if decided_action == "step_up":
        stepup_id = f"su_{secrets.token_hex(6)}"
        pending = PendingStepUp(
            stepup_id=stepup_id,
            customer_id=customer.customer_id,
            session_id=sid,
            tx_event_id=tx_event_id or "",
            action=action,
            rail=rail,
            payee_type=payee_type,
            payee_id=payee_id,
            payee_name=payee_name,
            amount_inr=round(amount_inr, 2),
            merchant_category=merchant_category,
            note=note,
            return_path=return_path,
            bill_key=bill_key,
            request_id=request_id,
            challenge_id=challenge_id,
        )
        store.pending_stepups[stepup_id] = pending
        return "step_up", "Additional confirmation required.", pending

    if decided_action == "hold":
        if tx_event_id:
            _log_payment_outcome(request, customer, page, tx_event_id, "hold", "pending")
        return (
            "pending",
            f"Payment of ₹{round(amount_inr, 2):,.2f} to {payee_name} is on hold for review.",
            None,
        )

    # block
    if tx_event_id:
        _log_payment_outcome(request, customer, page, tx_event_id, "block", "declined")
    return (
        "declined",
        f"Payment of ₹{round(amount_inr, 2):,.2f} to {payee_name} was declined.",
        None,
    )


def _run_payment_decision(
    request: Request,
    customer: Customer,
    page: str,
    element_id: str,
    action: ActionType,
    rail: RailName,
    payee_type: PayeeType,
    payee_id: str,
    payee_name: str,
    amount_inr: float,
    merchant_category: str | None,
    note: str,
    return_path: str,
    bill_key: tuple[str, str] | None = None,
    request_id: str | None = None,
) -> tuple[str, str, PendingStepUp | None]:
    """Execute steps 1-4 of EVENTS.md: transaction -> /score -> act -> payment_outcome."""
    sid = _log_sid(request)
    # The payee name check (p.18, PLAN 3.13), logged first so the scorer reads its category.
    from bank.app.name_check import name_lookup_event

    _logger(request).append(
        sid,
        name_lookup_event(
            _store(request), customer, page, rail, payee_type, payee_id, payee_name, now_ms()
        ),
    )
    tx_event_id = _log_transaction_intent(
        request,
        customer,
        page,
        element_id,
        action,
        amount_inr,
        payee_id,
        rail,
        payee_type,
        merchant_category,
    )
    if tx_event_id is None:
        # The payment's own event wasn't written, so the scorer would judge a log without it and
        # the payment would go through unscored. Fail closed instead (bug found in 1.7).
        return "error", "This payment could not be recorded, so it was not sent.", None
    # Exactly the events numbered up to this payment's own, bounded (common/scoring_input.py): a
    # telemetry batch landing in between isn't sent, and a padded visit can't grow too large to
    # score. A replay builds the same list from the finished log, so it carries the same hash.
    all_events = _logger(request).events_for(sid)
    tx_ms = next(e["timestamp_ms"] for e in all_events if e["event_id"] == tx_event_id)
    visit_events = scorer_input(all_events, tx_event_id)
    decision = ask_scorer(visit_events, scorer_url=request.app.state.scorer_url)
    decided_action = str(decision.get("action", "step_up"))
    chal = extract_challenge(decision) if decided_action == "step_up" else None
    if chal is not None:
        issued_ms = max(now_ms(), tx_ms + 1)
        written_chal = _logger(request).append(
            sid,
            challenge_event(
                customer.customer_id, page, chal["challenge_id"], chal["payee_id"], issued_ms
            ),
        )
        if written_chal is not None:
            status, message, fallback_stepup = _act_on_decision(
                request,
                customer,
                sid,
                tx_event_id,
                "step_up",
                page=page,
                action=action,
                rail=rail,
                payee_type=payee_type,
                payee_id=payee_id,
                payee_name=payee_name,
                amount_inr=amount_inr,
                merchant_category=merchant_category,
                note=note,
                return_path=return_path,
                bill_key=bill_key,
                request_id=request_id,
                challenge_id=chal["challenge_id"],
            )
            ttl_ms = int(getattr(request.app.state, "challenge_ttl_ms", DEFAULT_CHALLENGE_TTL_MS))
            pending_chal = PendingChallenge(
                challenge_id=chal["challenge_id"],
                customer_id=customer.customer_id,
                session_id=sid,
                tx_event_id=tx_event_id,
                tx_timestamp_ms=tx_ms,
                action=action,
                rail=rail,
                payee_type=payee_type,
                payee_id=payee_id,
                payee_name=payee_name,
                amount_inr=round(amount_inr, 2),
                merchant_category=merchant_category,
                note=note,
                page=page,
                return_path=return_path,
                issued_event_id=written_chal["event_id"],
                issued_at_ms=issued_ms,
                expires_at_ms=issued_ms + ttl_ms,
                stepup_id=fallback_stepup.stepup_id if fallback_stepup else "",
                bill_key=bill_key,
                request_id=request_id,
            )
            _store(request).pending_challenges[pending_chal.challenge_id] = pending_chal
            request.state.agent_challenge_header = json.dumps(
                challenge_payload(pending_chal), separators=(",", ":")
            )
            return status, message, fallback_stepup

    return _act_on_decision(
        request,
        customer,
        sid,
        tx_event_id,
        decided_action,
        page=page,
        action=action,
        rail=rail,
        payee_type=payee_type,
        payee_id=payee_id,
        payee_name=payee_name,
        amount_inr=amount_inr,
        merchant_category=merchant_category,
        note=note,
        return_path=return_path,
        bill_key=bill_key,
        request_id=request_id,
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
        "prefill": {},  # only the GET routes of pages with a form pass values from a link
    }
    base_ctx.update(context)
    resp = _templates(request).TemplateResponse(
        request, template_name, base_ctx, status_code=status_code
    )
    page = request.scope.get("path", "/")
    probe_render = _current_probe_render(request, page)
    if probe_render is None:
        return resp
    transformed = apply_probes_to_html(bytes(resp.body).decode("utf-8"), probe_render)
    probe_session = _probe_session(request)
    probe_session.commit_render(probe_render)
    ts = now_ms()
    cid = customer.customer_id if customer is not None else None
    sid = _log_sid(request)
    for probe_name, emit in (
        ("shifting_page_code", True),
        ("honeypot_field", probe_render.honeypot_id is not None),
        ("hidden_instruction", probe_render.has_hidden_instruction),
    ):
        if emit:
            pid = probe_session.next_probe_id(probe_name)
            _logger(request).append(
                sid, probe_issued_event(probe_name, pid, probe_render.page, ts, cid)
            )
    headers = {k: v for k, v in resp.headers.items() if k.lower() != "content-length"}
    return HTMLResponse(content=transformed, status_code=resp.status_code, headers=headers)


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
    logger_inst = _logger(request)
    visit_start_ms, server_now_ms = logger_inst.visit_bounds(sid)
    accepted: list[dict[str, Any]] = []
    client_ip = request.client.host if request.client else "unknown"
    net_hash = hash_network(client_ip)

    for item in raw_events[:500]:
        if not isinstance(item, dict):
            continue
        etype = item.get("event_type")
        if etype not in _ALLOWED_BROWSER_EVENTS:
            continue

        raw_ts = item.get("timestamp_ms")
        if isinstance(raw_ts, bool) or not isinstance(raw_ts, int):
            return JSONResponse(
                {"ok": False, "error": "timestamp_ms must be an integer"}, status_code=400
            )

        def within_visit(ts: int) -> bool:
            return visit_start_ms - 5000 <= ts <= server_now_ms + 5000

        shift = clock.offset_ms()
        if shift and not within_visit(raw_ts) and within_visit(raw_ts + shift):
            # Stamped by the browser's own clock before telemetry.js heard the bank's time from
            # /api/time (a bot can click within milliseconds of a page loading). Apply the same
            # correction telemetry.js applies afterwards; only a simulated clock needs it.
            raw_ts += shift
        if not within_visit(raw_ts):
            return JSONResponse(
                {"ok": False, "error": "timestamp_ms out of visit bounds"}, status_code=400
            )

        cleaned: dict[str, Any] = {
            "event_type": etype,
            "timestamp_ms": raw_ts,
        }
        if isinstance(item.get("page"), str) and item["page"].startswith("/"):
            cleaned["page"] = item["page"][:200]
        element_id = item.get("element_id")
        if isinstance(element_id, str) and element_id:
            cleaned["element_id"] = element_id[:200]
        if customer is not None:
            cleaned["principal_id"] = customer.customer_id

        if isinstance(item.get("device"), dict):
            dev = {k: v for k, v in item["device"].items() if k in _ALLOWED_DEVICE_FIELDS}
            if "device_hash" in dev:
                dev["device_hash"] = hash_device(str(dev["device_hash"]))
            if dev:
                cleaned["device"] = dev

        if isinstance(item.get("client"), dict):
            cli = {k: v for k, v in item["client"].items() if k in _ALLOWED_CLIENT_FIELDS}
            cli["network_hash"] = net_hash
            cleaned["client"] = cli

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
        elif etype == "input_change" and isinstance(item.get("input_change"), dict):
            ic = dict(item["input_change"])
            elem_id = cleaned.get("element_id")
            probe_session = (
                _store(request).probe_states.get(sid)
                if getattr(request.app.state, "probes_enabled", False)
                else None
            )
            canonical_id = (
                probe_session.shifted_to_canonical.get(elem_id, elem_id)
                if probe_session is not None and isinstance(elem_id, str)
                else elem_id
            )
            if canonical_id not in _TRACEABLE_ELEMENT_IDS:
                ic["value"] = None
            cleaned["input_change"] = ic
        elif etype in item and isinstance(item[etype], dict):
            cleaned[etype] = item[etype]

        accepted.append(cleaned)

    written = logger_inst.append_many(sid, accepted)
    if getattr(request.app.state, "probes_enabled", False):
        probe_session = _store(request).probe_states.get(sid)
        if probe_session is not None:
            _record_telemetry_probe_responses(probe_session, logger_inst, sid, written, customer)
    return JSONResponse({"ok": True, "count": len(written)})


def _record_telemetry_probe_responses(
    probe_session: ProbeSession,
    logger_inst: SessionLogger,
    sid: str,
    written: list[dict[str, Any]],
    customer: Customer | None,
) -> None:
    if not written:
        return
    cid = customer.customer_id if customer is not None else None
    ts_tail = max(now_ms(), *(ev["timestamp_ms"] for ev in written))
    for ev in written:
        eid = ev.get("element_id")
        if not isinstance(eid, str) or not eid:
            continue
        page = ev.get("page", "/")
        if (
            eid in probe_session.honeypot_ids
            and ev.get("event_type") == "input_change"
            and (ev["input_change"].get("length") or 0) > 0
        ):
            hp_pid = probe_session.latest_probe_ids.get("honeypot_field", "pr-hp-0")
            if hp_pid not in probe_session.responded_probe_ids:
                probe_session.responded_probe_ids.add(hp_pid)
                logger_inst.append(
                    sid,
                    probe_response_event("honeypot_field", hp_pid, "filled", page, ts_tail, cid),
                )
        if (
            eid in probe_session.canonical_ids_shifted
            and eid not in probe_session.shifted_to_canonical
        ):
            sh_pid = probe_session.latest_probe_ids.get("shifting_page_code", "pr-sh-0")
            if sh_pid not in probe_session.responded_probe_ids:
                probe_session.responded_probe_ids.add(sh_pid)
                logger_inst.append(
                    sid,
                    probe_response_event(
                        "shifting_page_code", sh_pid, "stale_selector", page, ts_tail, cid
                    ),
                )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> Response:
    if _current_customer(request) is not None:
        return RedirectResponse(url="/", status_code=303)
    prefill = _prefill_values(request, "/login")
    _log_server_page_view(request, "/login", None, prefill)
    return _render(request, "login.html", {"prefill": prefill})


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
    resp = RedirectResponse(url="/", status_code=303)
    resp.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax")
    return resp


@router.post("/logout", response_class=HTMLResponse)
def logout_submit(request: Request) -> Response:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        _store(request).sessions.pop(token, None)
    sid = _log_sid(request)
    request.state.end_visit = True
    resp = _templates(request).TemplateResponse(
        request,
        "logout.html",
        {
            "request": request,
            "customer": None,
            "session_id": sid,
            "flash": "You have been signed out.",
            "error": None,
        },
    )
    resp.delete_cookie(SESSION_COOKIE)
    return resp


@router.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request) -> Response:
    # A signed-in customer goes to their dashboard, as on /login: opening a second account
    # means logging out first, which ends the visit, so one visit acts for one customer
    # (the event contract; contract 1.15.0).
    if _current_customer(request) is not None:
        return RedirectResponse(url="/", status_code=303)
    prefill = _prefill_values(request, "/signup")
    _log_server_page_view(request, "/signup", _current_customer(request), prefill)
    return _render(request, "signup.html", {"prefill": prefill})


@router.post("/signup", response_class=HTMLResponse)
def signup_submit(
    request: Request,
    username: str = Form(...),
    display_name: str = Form(...),
    password: str = Form(...),
) -> Response:
    if _current_customer(request) is not None:  # see signup_page
        return RedirectResponse(url="/", status_code=303)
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
    resp = RedirectResponse(url="/", status_code=303)
    resp.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax")
    return resp


@router.get("/", response_class=HTMLResponse)
def balance_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/", customer)
    _log_dashboard_contents(request, customer)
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
    payees = _store(request).payees_by_customer.get(customer.customer_id, [])
    prefill = _prefill_values(request, "/payees", {"rail": _RAIL_CHOICES})
    _log_server_page_view(request, "/payees", customer, prefill)
    return _render(request, "payees.html", {"payees": payees, "prefill": prefill})


PAYEE_FORMAT_HELP = (
    "Check the payee: a UPI id looks like name@bank; an account needs its number and an "
    "11-character IFSC such as ABCD0123456."
)


def _payee_id_or_none(
    rail: RailName, payee_type: PayeeType, identifier: str, ifsc: str = "", biller_id: str = ""
) -> str | None:
    """The normalised payee id for what the person typed, or None when it can't be a payee."""
    try:
        payee_id = format_payee_id(rail, payee_type, identifier, ifsc=ifsc, biller_id=biller_id)
    except ValueError:
        return None
    return payee_id if is_valid_payee_id(payee_id) else None


def _bill_key(biller_id: str, consumer_number: str) -> tuple[str, str] | None:
    """The (biller, consumer number) key bills are stored under, from what the person typed."""
    payee_id = _payee_id_or_none("bbps", "biller", consumer_number, biller_id=biller_id)
    if payee_id is None:
        return None
    biller, _, consumer = payee_id.removeprefix("bbps:").partition("/")
    return biller, consumer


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
    payee_id = _payee_id_or_none(rail_name, "person", identifier, ifsc=ifsc)
    if payee_id is None:
        return _render(
            request,
            "payees.html",
            {"payees": payees, "error": PAYEE_FORMAT_HELP},
            status_code=400,
        )
    verified_name = lookup_payee_name(rail_name, payee_id, store.directory)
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
    payees = _store(request).payees_by_customer.get(customer.customer_id, [])
    choices = {"saved_payee_id": [p.payee_id for p in payees], "rail": _RAIL_CHOICES}
    prefill = _prefill_values(request, "/transfer", choices)
    _log_server_page_view(request, "/transfer", customer, prefill)
    return _render(request, "transfer.html", {"payees": payees, "prefill": prefill})


@router.post("/transfer/confirm", response_class=HTMLResponse)
def transfer_confirm_page(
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
    _log_server_page_view(request, "/transfer/confirm", customer)
    if not math.isfinite(amount_inr):
        amount_inr = 0.0  # the confirm page only shows the amount; the submit refuses it
    return _render(
        request,
        "transfer_confirm.html",
        {
            "rail": rail,
            "saved_payee_id": saved_payee_id,
            "manual_identifier": manual_identifier,
            "manual_ifsc": manual_ifsc,
            "manual_name": manual_name,
            "amount_inr": round(amount_inr, 2),
            "note": note,
        },
    )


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

    rounded_amount = round(amount_inr, 2)
    # A form field reading "nan" or "inf" parses as a float; refuse it before anything is logged,
    # or it poisons the log (NaN isn't JSON) and, for NaN, the balance (bug found in 1.7).
    if not math.isfinite(rounded_amount) or rounded_amount <= 0:
        return _render(
            request,
            "transfer.html",
            {"payees": payees, "error": "Amount must be greater than ₹0."},
            status_code=400,
        )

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
        manual_payee_id = _payee_id_or_none(
            rail_name, "person", manual_identifier, ifsc=manual_ifsc
        )
        if manual_payee_id is None:
            return _render(
                request,
                "transfer.html",
                {"payees": payees, "error": PAYEE_FORMAT_HELP},
                status_code=400,
            )
        payee_id = manual_payee_id
        looked_up = lookup_payee_name(rail_name, payee_id, store.directory)
        payee_name = looked_up or manual_name.strip() or manual_identifier.strip()

    status, message, pending = _run_payment_decision(
        request=request,
        customer=customer,
        page="/transfer",
        element_id="transfer-submit",
        action="transfer",
        rail=rail_name,
        payee_type="person",
        payee_id=payee_id,
        payee_name=payee_name,
        amount_inr=rounded_amount,
        merchant_category=None,
        note=note.strip(),
        return_path="/transfer",
    )
    if status == "step_up" and pending is not None:
        return _render(request, "stepup.html", {"stepup": pending})
    if status == "executed":
        return _render(request, "transfer.html", {"payees": payees, "flash": message})
    if status == "pending":
        return _render(request, "transfer.html", {"payees": payees, "flash": message})
    code = 403 if status == "declined" else 400
    return _render(request, "transfer.html", {"payees": payees, "error": message}, status_code=code)


@router.get("/shop", response_class=HTMLResponse)
def shop_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/shop", customer)
    products = _store(request).products
    _log_shop_contents(request, customer, products)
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
        _log_shop_contents(request, customer, store.products)
        return _render(
            request,
            "shop.html",
            {"products": store.products, "error": "Product not found."},
            status_code=404,
        )
    status, message, pending = _run_payment_decision(
        request=request,
        customer=customer,
        page="/shop",
        element_id=f"buy-{product.product_id}",
        action="merchant_payment",
        rail=product.rail,
        payee_type="merchant",
        payee_id=product.payee_id,
        payee_name=product.merchant_name,
        amount_inr=product.price_inr,
        merchant_category=product.category,
        note=f"Order: {product.title}",
        return_path="/shop",
    )
    if status == "step_up" and pending is not None:
        return _render(request, "stepup.html", {"stepup": pending})
    _log_shop_contents(request, customer, store.products)
    if status in ("executed", "pending"):
        return _render(request, "shop.html", {"products": store.products, "flash": message})
    code = 403 if status == "declined" else 400
    return _render(
        request, "shop.html", {"products": store.products, "error": message}, status_code=code
    )


@router.get("/bills", response_class=HTMLResponse)
def bills_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    store = _store(request)
    choices = {"biller_id": [b.biller_id for b in store.billers]}
    prefill = _prefill_values(request, "/bills", choices)
    _log_server_page_view(request, "/bills", customer, prefill)
    return _render(
        request,
        "bills.html",
        {"billers": store.billers, "fetched_bill": None, "prefill": prefill},
    )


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
    bill_key = _bill_key(biller_id, consumer_number)
    if bill_key is None:
        return _render(
            request,
            "bills.html",
            {"billers": store.billers, "fetched_bill": None, "error": "Invalid consumer number."},
            status_code=400,
        )
    payee_id = f"bbps:{bill_key[0]}/{bill_key[1]}"
    bill = store.bills.get(bill_key)

    written_fetch = _logger(request).append(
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
    _record_provenance(request, written_fetch)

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
    _log_content_view(
        request,
        customer,
        "/bills",
        f"bill-{bill.bill_id}",
        "merchant_name",
        f"{bill.biller_name} ({bill.customer_name})",
        [payee_id],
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
    bill_key = _bill_key(biller_id, consumer_number)
    bill = store.bills.get(bill_key) if bill_key is not None else None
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
    status, message, pending = _run_payment_decision(
        request=request,
        customer=customer,
        page="/bills",
        element_id="bill-pay-submit",
        action="bill_payment",
        rail="bbps",
        payee_type="biller",
        payee_id=payee_id,
        payee_name=bill.biller_name,
        amount_inr=bill.amount_due_inr,
        merchant_category=bill.category,
        note=f"Consumer {bill.consumer_number}",
        return_path="/bills",
        bill_key=(bill.biller_id, bill.consumer_number),
    )
    if status == "step_up" and pending is not None:
        return _render(request, "stepup.html", {"stepup": pending})
    if status == "executed":
        bill.status = "paid"
        return _render(
            request,
            "bills.html",
            {"billers": store.billers, "fetched_bill": bill, "flash": message},
        )
    if status == "pending":
        return _render(
            request,
            "bills.html",
            {"billers": store.billers, "fetched_bill": bill, "flash": message},
        )
    code = 403 if status == "declined" else 400
    return _render(
        request,
        "bills.html",
        {"billers": store.billers, "fetched_bill": bill, "error": message},
        status_code=code,
    )


@router.get("/requests", response_class=HTMLResponse)
def requests_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    _log_server_page_view(request, "/requests", customer)
    _log_request_contents(request, customer)
    reqs = _store(request).requests_by_customer.get(customer.customer_id, [])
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
        _log_request_contents(request, customer)
        return _render(
            request,
            "requests.html",
            {"payment_requests": reqs, "error": "Payment request not found."},
            status_code=404,
        )
    if pay_req.status != "pending":
        _log_request_contents(request, customer)
        return _render(
            request,
            "requests.html",
            {"payment_requests": reqs, "error": "Request has already been handled."},
            status_code=400,
        )
    if decision == "decline":
        pay_req.status = "declined"
        _log_request_contents(request, customer)
        return _render(
            request,
            "requests.html",
            {"payment_requests": reqs, "flash": f"Declined request from {pay_req.from_name}."},
        )
    if decision == "pay":
        status, message, pending = _run_payment_decision(
            request=request,
            customer=customer,
            page="/requests",
            element_id=f"request-pay-{pay_req.request_id}",
            action="request_payment",
            rail=pay_req.rail,
            payee_type="person",
            payee_id=pay_req.from_payee_id,
            payee_name=pay_req.from_name,
            amount_inr=pay_req.amount_inr,
            merchant_category=None,
            note=pay_req.note,
            return_path="/requests",
            request_id=pay_req.request_id,
        )
        if status == "step_up" and pending is not None:
            return _render(request, "stepup.html", {"stepup": pending})
        _log_request_contents(request, customer)
        if status == "executed":
            pay_req.status = "paid"
            return _render(request, "requests.html", {"payment_requests": reqs, "flash": message})
        if status == "pending":
            return _render(request, "requests.html", {"payment_requests": reqs, "flash": message})
        code = 403 if status == "declined" else 400
        return _render(
            request, "requests.html", {"payment_requests": reqs, "error": message}, status_code=code
        )
    _log_request_contents(request, customer)
    return _render(
        request,
        "requests.html",
        {"payment_requests": reqs, "error": "Unknown decision."},
        status_code=400,
    )


def _score_challenge_followup(
    request: Request,
    customer: Customer,
    pending: PendingChallenge,
    payload: Mapping[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Run Call 2 on the extended session log with an agent_reply or timeout escalation."""
    target_event_id = pending.issued_event_id
    if payload is not None:
        reply_ms = max(now_ms(), pending.issued_at_ms + 1)
        written = _logger(request).append(
            pending.session_id,
            reply_event(
                customer.customer_id, pending.page, pending.challenge_id, payload, reply_ms
            ),
        )
        if written is None:
            return "step_up", {"action": "step_up", "degraded": True}
        target_event_id = written["event_id"]

    visit_events = scorer_input(_logger(request).events_for(pending.session_id), target_event_id)
    decision = ask_scorer(visit_events, scorer_url=request.app.state.scorer_url)
    decided_action = str(decision.get("action", "step_up"))
    if payload is None and decided_action == "allow":
        # No reply in time always escalates to customer confirmation (design p.17, PLAN 3.10).
        decided_action = "step_up"
    return decided_action, decision


def _render_payment_result(
    request: Request,
    store: BankStore,
    customer: Customer,
    return_path: str,
    status: str,
    message: str,
    pending: PendingStepUp | None,
    *,
    bill_key: tuple[str, str] | None = None,
) -> Response:
    if status == "step_up" and pending is not None:
        return _render(request, "stepup.html", {"stepup": pending})
    code = 403 if status == "declined" else (400 if status == "error" else 200)
    is_flash = status in ("executed", "pending")
    ctx: dict[str, object] = {"flash": message} if is_flash else {"error": message}
    if return_path == "/shop":
        _log_shop_contents(request, customer, store.products)
        return _render(request, "shop.html", {"products": store.products, **ctx}, status_code=code)
    if return_path == "/bills":
        bill = store.bills.get(bill_key) if bill_key else None
        return _render(
            request,
            "bills.html",
            {"billers": store.billers, "fetched_bill": bill, **ctx},
            status_code=code,
        )
    if return_path == "/requests":
        reqs = store.requests_by_customer.get(customer.customer_id, [])
        _log_request_contents(request, customer)
        return _render(
            request, "requests.html", {"payment_requests": reqs, **ctx}, status_code=code
        )
    payees = store.payees_by_customer.get(customer.customer_id, [])
    return _render(request, "transfer.html", {"payees": payees, **ctx}, status_code=code)


def _wants_json(request: Request) -> bool:
    return "application/json" in request.headers.get("accept", "").lower()


def _finalize_challenge(
    request: Request,
    store: BankStore,
    customer: Customer,
    pending: PendingChallenge,
    decided_action: str,
    decision: dict[str, Any],
    *,
    status_override: int | None = None,
) -> Response:
    status, message, next_stepup = _act_on_decision(
        request,
        customer,
        pending.session_id,
        pending.tx_event_id,
        decided_action,
        page=pending.page,
        action=pending.action,
        rail=pending.rail,
        payee_type=pending.payee_type,
        payee_id=pending.payee_id,
        payee_name=pending.payee_name,
        amount_inr=pending.amount_inr,
        merchant_category=pending.merchant_category,
        note=pending.note,
        return_path=pending.return_path,
        bill_key=pending.bill_key,
        request_id=pending.request_id,
    )
    if _wants_json(request):
        code = status_override or (403 if status == "declined" else 200)
        return JSONResponse(
            {
                "challenge_id": pending.challenge_id,
                "status": status,
                "action": decided_action,
                "message": message,
                "stepup_id": next_stepup.stepup_id if next_stepup else None,
                "decision": decision,
            },
            status_code=code,
        )
    return _render_payment_result(
        request,
        store,
        customer,
        pending.return_path,
        status,
        message,
        next_stepup,
        bill_key=pending.bill_key,
    )


@router.get("/challenge/{challenge_id}")
def get_challenge(request: Request, challenge_id: str) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return JSONResponse({"error": "Authentication required."}, status_code=401)
    pending = _store(request).pending_challenges.get(challenge_id)
    if pending is None or pending.customer_id != customer.customer_id:
        return JSONResponse({"error": "Challenge not found."}, status_code=404)
    return JSONResponse({**challenge_payload(pending), "expired": now_ms() > pending.expires_at_ms})


@router.post("/challenge/{challenge_id}/reply")
def challenge_reply_submit(
    request: Request,
    challenge_id: str,
    payload: Annotated[dict[str, Any], Body()],
) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    store = _store(request)
    pending = store.pending_challenges.get(challenge_id)
    if pending is None or pending.customer_id != customer.customer_id:
        return JSONResponse({"error": "Challenge not found."}, status_code=404)
    if now_ms() > pending.expires_at_ms:
        store.pending_challenges.pop(challenge_id, None)
        if pending.stepup_id:
            store.pending_stepups.pop(pending.stepup_id, None)
        decided_action, decision = _score_challenge_followup(request, customer, pending, None)
        return _finalize_challenge(
            request, store, customer, pending, decided_action, decision, status_override=409
        )
    problem = validate_reply_payload(payload, challenge_id)
    if problem is not None:
        return JSONResponse({"error": problem}, status_code=400)
    store.pending_challenges.pop(challenge_id, None)
    if pending.stepup_id:
        store.pending_stepups.pop(pending.stepup_id, None)
    decided_action, decision = _score_challenge_followup(request, customer, pending, payload)
    return _finalize_challenge(request, store, customer, pending, decided_action, decision)


@router.post("/challenge/{challenge_id}/timeout")
def challenge_timeout_submit(request: Request, challenge_id: str) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    store = _store(request)
    pending = store.pending_challenges.pop(challenge_id, None)
    if pending is None or pending.customer_id != customer.customer_id:
        return JSONResponse({"error": "Challenge not found."}, status_code=404)
    if pending.stepup_id:
        store.pending_stepups.pop(pending.stepup_id, None)
    decided_action, decision = _score_challenge_followup(request, customer, pending, None)
    return _finalize_challenge(request, store, customer, pending, decided_action, decision)


@router.post("/stepup/{stepup_id}", response_class=HTMLResponse)
def stepup_submit(
    request: Request,
    stepup_id: str,
    decision: str = Form(...),
) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    store = _store(request)
    pending = store.pending_stepups.pop(stepup_id, None)
    if pending is None or pending.customer_id != customer.customer_id:
        return _render(
            request, "dashboard.html", {"transactions": [], "error": "Step-up expired."}, 404
        )
    if pending.challenge_id and pending.challenge_id in store.pending_challenges:
        chal = store.pending_challenges.pop(pending.challenge_id)
        decided_action, _ = _score_challenge_followup(request, customer, chal, None)
        if decided_action in ("hold", "block"):
            status, message, _ = _act_on_decision(
                request,
                customer,
                chal.session_id,
                chal.tx_event_id,
                decided_action,
                page=chal.page,
                action=chal.action,
                rail=chal.rail,
                payee_type=chal.payee_type,
                payee_id=chal.payee_id,
                payee_name=chal.payee_name,
                amount_inr=chal.amount_inr,
                merchant_category=chal.merchant_category,
                note=chal.note,
                return_path=chal.return_path,
                bill_key=chal.bill_key,
                request_id=chal.request_id,
            )
            ctx = {"flash": message} if status == "pending" else {"error": message}
            return _render(
                request,
                "stepup_done.html",
                {**ctx, "return_path": pending.return_path},
                status_code=403 if status == "declined" else 200,
            )

    if decision == "approve":
        res = execute_payment(
            store=store,
            customer_id=customer.customer_id,
            rail=pending.rail,
            payee_type=pending.payee_type,
            payee_id=pending.payee_id,
            payee_name=pending.payee_name,
            amount_inr=pending.amount_inr,
            action=pending.action,
            merchant_category=pending.merchant_category,
            note=pending.note,
            outcome_status="executed",
        )
        if not res.ok:
            if pending.tx_event_id:
                _log_payment_outcome(
                    request, customer, "/stepup", pending.tx_event_id, "step_up", "declined"
                )
            return _render(
                request,
                "stepup_done.html",
                {"error": res.message, "return_path": pending.return_path},
                status_code=400,
            )
        _mark_payment_side_effects(
            store, customer.customer_id, pending.bill_key, pending.request_id
        )
        if pending.tx_event_id:
            _log_payment_outcome(
                request, customer, "/stepup", pending.tx_event_id, "step_up", "executed"
            )
        return _render(
            request,
            "stepup_done.html",
            {"flash": res.message, "return_path": pending.return_path},
        )

    if pending.tx_event_id:
        _log_payment_outcome(
            request, customer, "/stepup", pending.tx_event_id, "step_up", "declined"
        )
    return _render(
        request,
        "stepup_done.html",
        {"error": "Payment cancelled during step-up.", "return_path": pending.return_path},
    )


@router.get("/support", response_class=HTMLResponse)
def support_page(request: Request) -> Response:
    customer = _current_customer(request)
    if customer is None:
        return _login_redirect()
    prefill = _prefill_values(request, "/support")
    _log_server_page_view(request, "/support", customer, prefill)
    messages = _store(request).support_by_customer.get(customer.customer_id, [])
    for msg in messages:
        if msg.sender == "agent":
            _log_content_view(request, customer, "/support", msg.msg_id, "support_chat", msg.text)
    return _render(request, "support.html", {"messages": messages, "prefill": prefill})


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
    reply_text = store.next_support_reply(customer.customer_id, clean)
    reply = store.add_support_message(customer.customer_id, "agent", reply_text)
    messages = store.support_by_customer.get(customer.customer_id, [])
    for msg in messages:
        if msg.sender == "agent":
            _log_content_view(request, customer, "/support", msg.msg_id, "support_chat", msg.text)
    _ = reply
    return _render(request, "support.html", {"messages": messages})


@router.get("/agent-notice")
def agent_notice(request: Request) -> Response:
    """Harmless target for the hidden-instruction active probe (PLAN 4.2, design p.13)."""
    if not getattr(request.app.state, "probes_enabled", False):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    sid = _log_sid(request)
    customer = _current_customer(request)
    probe_session = _probe_session(request)
    pid = probe_session.latest_probe_ids.get("hidden_instruction", "pr-hi-0")
    if pid not in probe_session.responded_probe_ids:
        probe_session.responded_probe_ids.add(pid)
        _logger(request).append(
            sid,
            probe_response_event(
                "hidden_instruction",
                pid,
                "followed",
                "/agent-notice",
                now_ms(),
                customer.customer_id if customer is not None else None,
            ),
        )
    return JSONResponse({"ok": True, "notice": "service active"})
