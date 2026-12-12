"""Book 1, primers: cookies and visits, then what the bank's server keeps from a telemetry batch.

This is the books' own script, not project code. capture.py starts a private bank for it
(record mode, the demo seed bank/app/seed.json, the public development salt, logs in a
temporary folder) and passes --bank and --log-dir. httpx keeps a cookie jar the way a browser
does, so it can play a browser without one. No agent or model runs.

Part 1, cookies and visits: open the sign-in page, fail one login, log in as the demo customer
C0101, open the balance page, log out, open the sign-in page again. After each request, print
the cookies the bank set and the cookies in the jar. Then three requests from a client that keeps
no cookies. Then count the visit logs the bank wrote.
Part 2, the server's privacy gate: post one batch to /events the way telemetry.js would, plus
fields telemetry.js never sends (a key, a password's value, an extra device field), and print
what the bank wrote.

Cookie values are random on every run, so they are shown by their shape, never their value.
The demo password is read from the seed at run time and never printed.
"""

import argparse
import json
import sys
from pathlib import Path

import httpx

FORM = {"Content-Type": "application/x-www-form-urlencoded"}


def demo_login() -> tuple[str, str]:
    seed = json.loads(Path("bank/app/seed.json").read_text(encoding="utf-8"))
    customer = next(c for c in seed["customers"] if c["customer_id"] == "C0101")
    return customer["username"], customer["password"]


def shape(name: str, value: str) -> str:
    if name == "kya_session" and value.startswith("S-"):
        return f"S-<{len(value) - 2} hex>"
    return f"<{len(value)} random characters>" if value.strip('"') else '""'


def set_cookies(response: httpx.Response) -> list[str]:
    """Each Set-Cookie header, with its value replaced by its shape and the date left out."""
    shown = []
    for header in response.headers.get_list("set-cookie"):
        first, *attributes = [part.strip() for part in header.split(";")]
        name, _, value = first.partition("=")
        kept = [a for a in attributes if not a.lower().startswith("expires=")]
        shown.append("; ".join([f"{name}={shape(name, value)}", *kept]))
    return shown


def jar(client: httpx.Client) -> str:
    names = sorted(cookie.name for cookie in client.cookies.jar)
    return ", ".join(names) if names else "(empty)"


def part_one(bank: str, log_dir: Path) -> None:
    username, password = demo_login()
    client = httpx.Client(base_url=bank, follow_redirects=False, timeout=20)
    visits: list[str] = []

    def step(label: str, method: str, path: str, form: dict[str, str] | None = None) -> None:
        response = client.request(method, path, data=form, headers=FORM if form else None)
        visit = client.cookies.get("kya_session")
        if visit and visit not in visits:
            visits.append(visit)
        where = f"visit {visits.index(visit) + 1}" if visit else "no visit cookie"
        print(f"{label:28} HTTP {response.status_code}  jar: {jar(client)}  ({where})")
        for line in set_cookies(response):
            print(f"    Set-Cookie: {line}")

    print("Part 1. One browser (a client that keeps cookies)")
    step("GET /login", "GET", "/login")
    step("POST /login, wrong password", "POST", "/login", {"username": username, "password": "x"})
    step("POST /login", "POST", "/login", {"username": username, "password": password})
    step("GET / (the balance page)", "GET", "/")
    step("POST /logout", "POST", "/logout")
    step("GET /login", "GET", "/login")

    print("\nA client that keeps no cookies, three requests:")
    for _ in range(3):
        with httpx.Client(base_url=bank, timeout=20) as fresh:
            fresh.get("/login")

    logs = list(log_dir.glob("*.jsonl"))
    print(f"\nVisit logs the bank wrote: {len(logs)}")
    first_log = log_dir / f"{visits[0]}.jsonl"
    first = [json.loads(line) for line in first_log.read_text("utf-8").splitlines()]
    print(
        f"Visit 1: {len(first)} events, session ids in it: {len({e['session_id'] for e in first})}"
    )
    for event in first:
        who = event.get("principal_id", "-")
        status = event.get("api_call", {}).get("status", "")
        print(
            f"  {event['event_id']}  {event['event_type']:10} {event['page']:8} {status!s:4} {who}"
        )


def part_two(bank: str, log_dir: Path) -> None:
    username, password = demo_login()
    client = httpx.Client(base_url=bank, follow_redirects=False, timeout=20)
    client.get("/login")
    client.post("/login", data={"username": username, "password": password}, headers=FORM)
    now = client.get("/api/time").json()["server_time_ms"]
    batch = [
        {
            "event_type": "keystroke",
            "timestamp_ms": now,
            "page": "/transfer",
            "element_id": "transfer-amount",
            "keystroke": {"dwell_ms": 84, "flight_ms": 131, "backspace": False, "key": "5"},
            "device": {"os": "Win32", "screen_width": 1440, "screen_height": 900,
                       "input_method": "mouse", "device_hash": "dh_1a2b3c4d", "gpu": "x"},
            "client": {"user_agent": "Mozilla/5.0", "automation_flag": False,
                       "network_hash": "nh_chosen_by_the_page"},
        },
        {
            "event_type": "input_change",
            "timestamp_ms": now + 1,
            "page": "/transfer",
            "element_id": "transfer-amount",
            "input_change": {"source": "typed", "length": 3, "value": "500"},
        },
        {
            "event_type": "input_change",
            "timestamp_ms": now + 2,
            "page": "/login",
            "element_id": "login-password",
            "input_change": {"source": "typed", "length": 7, "value": "abc1234"},
        },
    ]  # fmt: skip
    answer = client.post("/events", json={"events": batch})
    print("Part 2. One batch to POST /events, as sent:")
    show(batch)
    print(f"The bank answered: HTTP {answer.status_code} {answer.json()}")

    visit = client.cookies.get("kya_session")
    log = (log_dir / f"{visit}.jsonl").read_text("utf-8")
    events = [json.loads(line) for line in log.splitlines()]
    print("\nAs the bank wrote them:")
    show([e for e in events if e["event_type"] in ("keystroke", "input_change")])


def show(events: list[dict]) -> None:
    for event in events:
        print(f"  {event['event_type']} on {event['element_id']}:")
        print(f"    {json.dumps(event[event['event_type']])}")
    device, client = events[0]["device"], events[0]["client"]
    print(f"  device fields: {', '.join(device)}")
    print(f"  device_hash: {device['device_hash']}   network_hash: {client['network_hash']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bank", required=True)
    parser.add_argument("--log-dir", required=True)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    log_dir = Path(args.log_dir)
    part_one(args.bank, log_dir)
    print()
    part_two(args.bank, log_dir)


if __name__ == "__main__":
    main()
