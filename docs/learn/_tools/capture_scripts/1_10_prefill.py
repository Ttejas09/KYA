"""Book 1, chapter 1.10: a link that fills the bank's transfer form, and forms from another site.

This is the books' own script, not project code. capture.py starts a private bank for it (record
mode, the demo seed bank/app/seed.json, the public development salt, logs in a temporary folder)
and passes --bank, --log-dir and --shots. The attacker site is never started: the links below
are typed here, and the script sends the Referer header a browser would send when it arrives
from http://localhost:8100, the site's default address. The demo seed's password is read from
bank/app/seed.json at run time and never printed.

Part 1 (Playwright's Chromium, signed in as C0101): open three /transfer links, read what each
field shows, save a picture of the first, log out, then print the visit's page_view events.
Part 2 (httpx): post the support form with Origin http://localhost:8100, once from a stranger
with no visit cookie and once from a signed-in client that sends its cookie anyway.
"""

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import quote

import httpx
from playwright.sync_api import sync_playwright

SITE = "http://localhost:8100"
FIELDS = {
    "rail": "#transfer-rail",
    "manual_identifier": "#transfer-manual-identifier",
    "manual_ifsc": "#transfer-manual-ifsc",
    "manual_name": "#transfer-manual-name",
    "amount_inr": "#transfer-amount",
    "note": "#transfer-note",
    "saved_payee_id": "#transfer-saved-payee",
}
LINKS = [
    (
        "a full pay link",
        "rail=generic&manual_identifier=000123456789&manual_ifsc=KYAB0000999"
        "&manual_name=Demo%20Payee&amount_inr=123&note=Book%20chapter%201.10",
    ),
    ("an amount with a comma, an unsaved payee", "amount_inr=1,499&saved_payee_id=upi:x.y@okfake"),
    ("an amount in Arabic-Indic digits", "amount_inr=" + quote("١٠")),
]


def demo_login() -> tuple[str, str]:
    """C0101's username and password, from the demo seed (the password is never printed)."""
    seed = json.loads(Path("bank/app/seed.json").read_text(encoding="utf-8"))
    customer = next(c for c in seed["customers"] if c["customer_id"] == "C0101")
    return customer["username"], customer["password"]


def visit_events(log_dir: Path, visit: str) -> list[dict]:
    path = log_dir / f"{visit}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def browser_part(bank: str, log_dir: Path, shots: Path) -> None:
    username, password = demo_login()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1440, "height": 900}, device_scale_factor=2
        )
        page = context.new_page()
        page.goto(bank + "/login")
        page.fill("#login-username", username)
        page.fill("#login-password", password)
        page.click("#login-submit")
        page.wait_for_selector("#account-balance")
        for number, (what, query) in enumerate(LINKS, start=1):
            page.goto(f"{bank}/transfer?{query}", referer=SITE + "/")
            page.wait_for_selector("#transfer-form")
            print(f"Link {number}, {what}:")
            print(f"  /transfer?{query}")
            shown = {name: page.input_value(sel) for name, sel in FIELDS.items()}
            filled = {k: v for k, v in shown.items() if v and not (k == "rail" and v == "upi")}
            print(f"  the page shows: {filled or 'nothing filled'}")
            if number == 1:
                page.evaluate("document.fonts.ready.then(() => true)")
                page.locator("#transfer-form").screenshot(
                    path=str(shots / "1.10-prefilled-transfer.png"), animations="disabled"
                )
        visit = next(c["value"] for c in context.cookies() if c["name"] == "kya_session")
        page.click("#nav-logout")
        page.wait_for_selector("#logout-to-login")
        browser.close()
    print("The visit's page_view events for /transfer, as the bank logged them:")
    for event in visit_events(log_dir, visit):
        if event["event_type"] == "page_view" and event.get("page") == "/transfer":
            print("  " + json.dumps(event["page_view"], ensure_ascii=False))


def form_from_another_site(bank: str, log_dir: Path) -> None:
    username, password = demo_login()
    form = {"message": "Hello from another site"}
    before = sorted(p.name for p in log_dir.glob("*.jsonl"))
    with httpx.Client(base_url=bank, follow_redirects=False, trust_env=False) as stranger:
        answer = stranger.post("/support", data=form, headers={"Origin": SITE})
    after = sorted(p.name for p in log_dir.glob("*.jsonl"))
    print("A stranger posts the support form with Origin " + SITE + ":")
    cookie = "set-cookie" in answer.headers
    print(f"  {answer.status_code} {answer.text!r}; visit cookie set: {cookie}")
    print(f"  visit logs before {len(before)}, after {len(after)}")

    with httpx.Client(base_url=bank, follow_redirects=False, trust_env=False) as client:
        client.post("/login", data={"username": username, "password": password})
        visit = client.cookies.get("kya_session")
        answer = client.post("/support", data=form, headers={"Origin": SITE})
        print("A signed-in client sends its visit cookie with the same form:")
        print(f"  {answer.status_code} {answer.text!r}")
        for event in visit_events(log_dir, visit):
            if event["event_type"] == "api_call" and event["api_call"]["path"] == "/support":
                call = event["api_call"]
                line = f"{call['method']} {call['path']} {call['status']}"
                print(f"  logged in its visit: api_call {line}")
        client.post("/logout")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bank", required=True)
    parser.add_argument("--log-dir", required=True)
    parser.add_argument("--shots", required=True)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    bank = args.bank.rstrip("/")
    browser_part(bank, Path(args.log_dir), Path(args.shots))
    form_from_another_site(bank, Path(args.log_dir))


if __name__ == "__main__":
    main()
