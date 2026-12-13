"""Book 1, the running story: C0101's CityPower bill, paid by agent A0007 through the real bank.

The books' own script: read-only, not project code. capture.py starts a private bank for it
(record mode, no scorer, the demo seed bank/app/seed.json, the public development salt, logs in
a temporary folder) and passes --bank and --log-dir. No agent or model runs: the agent's requests
are imitated with our own signer and A0007's key, the published RFC 8037 test key.

1. Read A0007's card from the committed registry, as of the bank's clock.
2. Issue a mandate from C0101 to A0007 with step 1.7's issuer, signed by C0101's device key, and
   check its signature.
3. Run one visit the way an agent would: every request signed by A0007 and carrying the mandate
   in the KYA-Mandate header. Sign in, open the bills page, fetch the CityPower bill, pay it,
   log out.
4. Print the visit's log as the bank wrote it, then the payment's transaction event.

The demo password is read from the seed at run time and never printed. No private key is printed.
"""

import argparse
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import httpx

from common.agent_registry import REGISTRY_FILE, read_registry
from common.ed25519 import mandate_signature_valid, public_jwk
from common.mandate_header import MANDATE_HEADER, encode_mandate_header
from common.web_bot_auth import sign_agent_request
from simulation.mandates.issue import MandateTerms, issue_mandate
from simulation.principals.device_keys import device_key
from simulation.registry.agent_keys import agent_key

FORM = "application/x-www-form-urlencoded"
INDIA = timezone(timedelta(hours=5, minutes=30))
BILL = {"biller_id": "citypower", "consumer_number": "900112233"}  # the demo seed's bill


def day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, INDIA).strftime("%d %b %Y")


def demo_login() -> dict[str, str]:
    seed = json.loads(Path("bank/app/seed.json").read_text(encoding="utf-8"))
    customer = next(c for c in seed["customers"] if c["customer_id"] == "C0101")
    return {"username": customer["username"], "password": customer["password"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bank", required=True)
    parser.add_argument("--log-dir", required=True)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    client = httpx.Client(base_url=args.bank, follow_redirects=False, timeout=20)
    now_ms = client.get("/api/time").json()["server_time_ms"]

    print("1. A0007's card in the registry, as of the bank's clock")
    card = read_registry(REGISTRY_FILE).card("A0007", now_ms)
    print(f"  operator   {card['operator_id']} ({card['operator_name']})")
    print(f"  framework  {card['declared_framework']} (declared, a claim only)")
    print(f"  status     {card['status']}, registered {day(card['registered_at'])}")
    print(f"  key id     {card['keys'][0]['kid']}")

    print("\n2. C0101 grants A0007 a mandate, signed on C0101's phone")
    terms = MandateTerms(
        agent_id="A0007",
        agent_key_thumbprint=card["keys"][0]["kid"],
        purpose_code="utility_bill",
        purpose_text="Pay my CityPower electricity bill each month.",
        permitted_actions=["bill_payment"],
        max_amount_per_txn=5000,
        max_total_per_period=5000,
        period="month",
        max_txn_per_day=1,
        allowed_merchant_categories=["utilities"],
        allowed_payees=[f"bbps:{BILL['biller_id']}/{BILL['consumer_number']}"],
        valid_from=now_ms,
        expires_at=now_ms + 30 * 24 * 3600 * 1000,
        step_up_above=3000,
    )
    registry = read_registry(REGISTRY_FILE)
    mandate = issue_mandate(
        "C0101", terms, issued_at=now_ms, registry=registry, rng=random.Random("book 1 story")
    )
    for field in ("mandate_id", "principal_id", "agent_id", "principal_key_id", "allowed_payees"):
        print(f"  {field:18} {mandate[field]}")
    print(f"  {'limits':18} ₹{mandate['max_amount_per_txn']:,} a payment, step-up above ₹3,000")
    print(f"  {'valid':18} {day(mandate['valid_from'])} to {day(mandate['expires_at'])}")
    valid = mandate_signature_valid(mandate, public_jwk(device_key("C0101")))
    print(f"  signature checks against C0101's device key: {valid}")

    print("\n3. One visit, every request signed by A0007 and carrying the mandate")
    key = agent_key("A0007")
    carried = {MANDATE_HEADER: encode_mandate_header(mandate)}

    def send(method: str, path: str, form: dict[str, str] | None = None) -> int:
        body = urlencode(form).encode() if form else b""
        headers = {**carried, **({"Content-Type": FORM} if body else {})}
        now_s = client.get("/api/time").json()["server_time_ms"] // 1000  # the bank's clock
        added = sign_agent_request(method, args.bank + path, headers, body, key, created=now_s)
        answer = client.request(method, path, content=body, headers={**headers, **added})
        print(f"  {method} {path:15} {answer.status_code}")
        return answer.status_code

    send("GET", "/login")
    send("POST", "/login", demo_login())
    send("GET", "/bills")
    send("POST", "/bills/fetch", BILL)
    send("POST", "/bills/pay", BILL)
    visit = client.cookies.get("kya_session")
    send("POST", "/logout")

    log = Path(args.log_dir) / f"{visit}.jsonl"
    events = [json.loads(line) for line in log.read_text("utf-8").splitlines()]
    print(f"\n4. The visit's log: {len(events)} events, in the order the bank wrote them")
    for event in events:
        kind = event["event_type"]
        line = f"  {event['event_id']:>5}  {kind:15} {event.get('page', ''):14}"
        if kind == "agent_identity":
            check = event["agent_identity"]
            line += f" {check['signature']} agent={event.get('agent_id', '-')}"
        elif kind == "bill_fetch":
            line += f" amount due {event['bill_fetch'].get('amount_due')}"
        elif kind == "payment_outcome":
            outcome = event["payment_outcome"]
            line += f" {outcome.get('decided_action')} / {outcome.get('status')}"
        print(line)

    payment = next(e for e in events if e["event_type"] == "transaction")
    print(f"\nThe payment's transaction event ({payment['event_id']}), trimmed")
    print(json.dumps(payment["transaction"], indent=2, ensure_ascii=False))
    print("agent_mandate attached:", "agent_mandate" in payment)
    print("  the same document C0101 signed:", payment.get("agent_mandate") == mandate)


if __name__ == "__main__":
    main()
