"""Book 1, chapter 1.9: what the gateway writes into a real bank log.

capture.py starts a private bank for this (record mode, logs in a temporary folder) and passes
--bank and --log-dir. No agent or model runs: an agent's requests are imitated with our own
signer (common/web_bot_auth.sign_agent_request) and A0007's key, the RFC 8037 published test key.

Steps: open the sign-in page, sign in as the demo customer, open the transfer page, pay a saved
payee 500 rupees, send that same signed payment again byte for byte, and log out. Then print the
visit's events in the order the bank wrote them.
"""

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlencode

import httpx

from common.web_bot_auth import sign_agent_request
from simulation.registry.agent_keys import agent_key

FORM = "application/x-www-form-urlencoded"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bank", required=True)
    parser.add_argument("--log-dir", required=True)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    key = agent_key("A0007")
    client = httpx.Client(base_url=args.bank, follow_redirects=False, timeout=20)

    def prepare(method: str, path: str, form: dict[str, str] | None = None):
        body = urlencode(form).encode() if form else b""
        headers = {"Content-Type": FORM} if body else {}
        now_s = client.get("/api/time").json()["server_time_ms"] // 1000  # sign on the bank's clock
        added = sign_agent_request(method, args.bank + path, headers, body, key, created=now_s)
        return method, path, body, {**headers, **added}

    def send(prepared) -> int:
        method, path, body, headers = prepared
        return client.request(method, path, content=body, headers=headers).status_code

    statuses = [
        ("GET /login", send(prepare("GET", "/login"))),
        (
            "POST /login",
            send(prepare("POST", "/login", {"username": "aarav", "password": "demo123"})),
        ),
        ("GET /transfer", send(prepare("GET", "/transfer"))),
    ]
    payment = prepare(
        "POST",
        "/transfer",
        {"rail": "upi", "saved_payee_id": "upi:meera.sharma@okfake", "amount_inr": "500"},
    )
    statuses.append(("POST /transfer", send(payment)))
    statuses.append(("POST /transfer (same bytes again)", send(payment)))
    visit = client.cookies.get("kya_session")
    statuses.append(("POST /logout", send(prepare("POST", "/logout"))))

    print("What the agent sent, and the bank's HTTP answers:")
    for label, status in statuses:
        print(f"  {label:34} {status}")

    events = [
        json.loads(line)
        for line in (Path(args.log_dir) / f"{visit}.jsonl").read_text("utf-8").splitlines()
    ]
    print(f"\nThe visit's log: {len(events)} events, in the order the bank wrote them")
    for event in events:
        kind = event["event_type"]
        line = f"  {event['event_id']:>5}  {kind:15} {event.get('page', ''):10}"
        if kind == "agent_identity":
            check = event["agent_identity"]
            reason = str(check["failure_reason"])
            line += f"  {check['signature']:8} {reason:15} agent={event.get('agent_id', '-')}"
        elif kind == "transaction":
            tx = event["transaction"]
            line += f"  {tx['action']} {tx['amount']} {tx['currency']} to {tx['payee_id']}"
        elif kind == "payment_outcome":
            outcome = event["payment_outcome"]
            line += f"  {outcome.get('decided_action')} / {outcome.get('status')}"
        print(line)

    checks = [
        e for e in events if e["event_type"] == "agent_identity" and e.get("page") == "/transfer"
    ]
    for title, event in (("the first payment", checks[-2]), ("the replay", checks[-1])):
        print(f"\nThe agent_identity event for {title}, as written:")
        shown = {k: v for k, v in event.items() if k not in ("device", "network", "client")}
        print(json.dumps(shown, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
