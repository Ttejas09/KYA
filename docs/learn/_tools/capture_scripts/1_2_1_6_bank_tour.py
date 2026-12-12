"""Book 1, chapter 1.2-1.6: a tour of the mock bank, with screenshots and the visit's real log.

This is the books' own script, not project code. capture.py starts a private bank for it (record
mode, the demo seed bank/app/seed.json, the public development salt, logs in a temporary folder)
and passes --bank, --log-dir and --shots. The script drives that bank with Playwright's Chromium
as the demo customer C0101, saves screenshots into --shots, and prints a trimmed excerpt of the
desktop visit's log, plus one input_change event as the browser sent it and as the bank wrote it.

The demo seed's password is read from bank/app/seed.json at run time and never printed. The login
page's demo-access note shows it, so that note is masked in every screenshot.

Two visits, each with fixed inputs and a wait for every page:
  desktop (1440 x 900): log in, balance, add a UPI payee and an account payee, pay a saved payee
    500 rupees, fetch and pay the CityPower bill, shop, payment requests, log out;
  phone (390 x 844): the sign-up page, a failed login, log in, support chat, log out.
"""

import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

SERVER_TYPES = {
    "page_view",
    "api_call",
    "transaction",
    "content_view",
    "bill_fetch",
    "payment_outcome",
    "agent_identity",
}
TYPING_DELAY_MS = 70  # a fixed pace, so every run types the same way


def demo_login() -> tuple[str, str]:
    """C0101's username and password, from the demo seed (the password is never printed)."""
    seed = json.loads(Path("bank/app/seed.json").read_text(encoding="utf-8"))
    customer = next(c for c in seed["customers"] if c["customer_id"] == "C0101")
    return customer["username"], customer["password"]


class Tour:
    def __init__(self, bank: str, shots: Path) -> None:
        self.bank = bank.rstrip("/")
        self.shots = shots
        self.flashes: list[str] = []

    def open(self, page: Page, path: str, ready: str) -> None:
        page.goto(self.bank + path)
        page.wait_for_selector(ready)

    def shot(self, page: Page, name: str, width: int) -> None:
        page.evaluate("document.fonts.ready.then(() => true)")
        page.screenshot(
            path=str(self.shots / f"1.2-1.6-{name}-{width}.png"),
            mask=[page.locator(".demo-note")],  # it prints the demo seed's password
            mask_color="#8A968F",
            animations="disabled",
        )

    def banner(self, page: Page, what: str) -> None:
        for selector in ("#flash-banner", "#error-banner"):
            if page.locator(selector).count():
                self.flashes.append(f"  {what:34} {page.locator(selector).inner_text().strip()}")

    def type_into(self, page: Page, selector: str, text: str) -> None:
        page.focus(selector)  # focus, not click: the first event on the page is then the typing
        page.keyboard.type(text, delay=TYPING_DELAY_MS)


def desktop_visit(tour: Tour, browser, sent: list[dict]) -> str:
    username, password = demo_login()
    context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
    page = context.new_page()

    def keep_batch(request) -> None:
        if request.method == "POST" and request.url.endswith("/events") and request.post_data:
            sent.extend(json.loads(request.post_data).get("events", []))

    page.on("request", keep_batch)

    tour.open(page, "/login", "#login-form")
    tour.shot(page, "login", 1440)
    tour.type_into(page, "#login-username", username)
    tour.type_into(page, "#login-password", password)
    page.click("#login-submit")
    page.wait_for_selector("#account-balance")
    tour.shot(page, "balance", 1440)

    tour.open(page, "/payees", "#add-payee-form")
    tour.type_into(page, "#payee-display-name", "Rohan Verma")
    tour.type_into(page, "#payee-identifier", "rohan.verma@okfake")
    page.click("#payee-submit")
    page.wait_for_selector("#flash-banner")
    tour.banner(page, "Add a UPI payee:")
    tour.shot(page, "payees", 1440)
    page.select_option("#payee-rail", "generic")
    tour.type_into(page, "#payee-display-name", "Arjun Patel (Savings)")
    tour.type_into(page, "#payee-identifier", "400120005566")
    tour.type_into(page, "#payee-ifsc", "KYAB0000303")
    page.click("#payee-submit")
    page.wait_for_selector("#flash-banner")
    tour.banner(page, "Add an account + IFSC payee:")

    tour.open(page, "/transfer", "#transfer-form")
    tour.type_into(page, "#transfer-amount", "500")
    page.wait_for_timeout(1800)  # one telemetry flush (every 1,500 ms), so the batch is sent
    page.select_option("#transfer-saved-payee", "upi:meera.sharma@okfake")
    page.click("#transfer-submit")
    page.wait_for_selector("#flash-banner")
    tour.banner(page, "Pay a saved payee 500 rupees:")
    tour.shot(page, "transfer", 1440)

    tour.open(page, "/bills", "#bill-fetch-form")
    page.select_option("#bill-biller", "citypower")
    tour.type_into(page, "#bill-consumer-number", "900112233")
    page.click("#bill-fetch-submit")
    page.wait_for_selector("#bill-pay-submit")
    tour.banner(page, "Fetch the CityPower bill:")
    tour.shot(page, "bills", 1440)
    page.click("#bill-pay-submit")
    page.wait_for_selector("#flash-banner")
    tour.banner(page, "Pay it:")

    tour.open(page, "/shop", "#product-card-prod_earbuds")
    tour.shot(page, "shop", 1440)
    tour.open(page, "/requests", "#request-card-req_101")
    tour.shot(page, "requests", 1440)

    page.click("#nav-logout")
    page.wait_for_selector("#logout-session-id")
    visit = page.locator("#logout-session-id").inner_text().strip()
    tour.shot(page, "logout", 1440)
    context.close()
    return visit


def phone_visit(tour: Tour, browser) -> None:
    username, password = demo_login()
    context = browser.new_context(
        viewport={"width": 390, "height": 844},
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
    )
    page = context.new_page()
    tour.open(page, "/signup", "#signup-form")
    tour.shot(page, "signup", 390)
    tour.open(page, "/login", "#login-form")
    tour.type_into(page, "#login-username", username)
    tour.type_into(page, "#login-password", "not-the-password")
    page.click("#login-submit")
    page.wait_for_selector("#error-banner")
    tour.banner(page, "A wrong password (phone):")
    tour.shot(page, "login-failed", 390)
    page.fill("#login-password", "")
    tour.type_into(page, "#login-password", password)
    page.click("#login-submit")
    page.wait_for_selector("#account-balance")
    tour.open(page, "/support", "#support-form")
    tour.type_into(page, "#support-message", "When is my CityPower bill due?")
    page.click("#support-submit")
    page.wait_for_selector("#support-chat-box .chat-msg:nth-child(3)")
    tour.shot(page, "support", 390)
    page.click("#nav-logout")
    page.wait_for_selector("#logout-session-id")
    context.close()


def one_line(event: dict) -> str:
    kind = event["event_type"]
    who = "server" if kind in SERVER_TYPES else "browser"
    base = f"{event['event_id']:>5}  {who:7} {kind:15} {event.get('page', ''):9}"
    if kind == "api_call":
        call = event["api_call"]
        return f"{base}  {call['method']} {call['path']} -> {call['status']}"
    if kind == "transaction":
        tx = event["transaction"]
        return (
            f"{base}  {tx['action']} {tx['amount']} to {tx['payee_id']}"
            f" rail={tx['rail']} new_payee={tx['new_payee']}"
        )
    if kind == "payment_outcome":
        out = event["payment_outcome"]
        return (
            f"{base}  {out['decided_action']} / {out['status']} (for {out['transaction_event_id']})"
        )
    if kind == "bill_fetch":
        bill = event["bill_fetch"]
        return f"{base}  {bill['payee_id']} {bill['status']} due {bill['amount_due']}"
    if kind == "content_view":
        view = event["content_view"]
        return f"{base}  {view['source']}: {view['text'][:34]}"
    if kind == "input_change":
        change = event["input_change"]
        return (
            f"{base}  {event.get('element_id', '')} {change['source']}"
            f" length={change['length']} value={change['value']!r}"
        )
    if kind == "mouse_move":
        return f"{base}  {len(event['mouse_move']['points'])} points"
    if kind == "page_view":
        return f"{base}  prefill={len(event['page_view'].get('prefill') or [])} fields"
    return f"{base}  {event.get('element_id', '')}"


def folded(events: list[dict]) -> list[str]:
    """One line per event, but a run of the same browser event on the same field is one line."""
    lines: list[str] = []
    run: list[dict] = []

    def close_run() -> None:
        if not run:
            return
        line = one_line(run[0])
        if len(run) > 1:
            line += f"  (and {len(run) - 1} more like it, to {run[-1]['event_id']})"
        lines.append(line)
        run.clear()

    for event in events:
        key = (event["event_type"], event.get("page"), event.get("element_id"))
        foldable = event["event_type"] in ("keystroke", "mouse_move")
        if (
            run
            and foldable
            and key == (run[0]["event_type"], run[0].get("page"), run[0].get("element_id"))
        ):
            run.append(event)
            continue
        close_run()
        if foldable:
            run.append(event)
        else:
            lines.append(one_line(event))
    close_run()
    return lines


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bank", required=True)
    parser.add_argument("--log-dir", required=True)
    parser.add_argument("--shots", required=True)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    tour = Tour(args.bank, Path(args.shots))
    sent: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        visit = desktop_visit(tour, browser, sent)
        phone_visit(tour, browser)
        browser.close()

    events = [
        json.loads(line)
        for line in (Path(args.log_dir) / f"{visit}.jsonl").read_text("utf-8").splitlines()
    ]
    out: list[str] = ["What the bank showed after each step (its banners):", *tour.flashes]
    server = sorted({e["event_type"] for e in events if e["event_type"] in SERVER_TYPES})
    browser_kinds = sorted({e["event_type"] for e in events} - set(server))
    out += [
        "",
        f"The desktop visit's log: {len(events)} events, sorted by time as the bank wrote it.",
        f"Written by the server: {', '.join(server)}",
        f"Sent by the browser:   {', '.join(browser_kinds)}",
        "",
        *folded(events),
    ]

    as_sent = next(
        e
        for e in sent
        if e.get("event_type") == "input_change" and e.get("element_id") == "transfer-amount"
    )
    as_written = next(
        e
        for e in events
        if e["event_type"] == "input_change"
        and e.get("element_id") == "transfer-amount"
        and e["timestamp_ms"] == as_sent["timestamp_ms"]
    )
    out += ["", "One input_change, as the browser sent it to POST /events:"]
    out += json.dumps(as_sent, indent=2, ensure_ascii=False).splitlines()
    out += ["", "The same event, as the bank wrote it into the visit's log:"]
    out += json.dumps(as_written, indent=2, ensure_ascii=False).splitlines()

    payment = next(e for e in events if e["event_type"] == "transaction")
    outcome = next(
        e
        for e in events
        if e["event_type"] == "payment_outcome"
        and e["payment_outcome"]["transaction_event_id"] == payment["event_id"]
    )
    out += ["", "The 500-rupee payment and its outcome, as written:"]
    out += json.dumps(payment, indent=2, ensure_ascii=False).splitlines()
    out += json.dumps(outcome, indent=2, ensure_ascii=False).splitlines()

    _, password = demo_login()
    if password in "\n".join(out):
        raise SystemExit("the demo password would be printed: stopping")
    print("\n".join(out))
    shots = sorted(path.name for path in Path(args.shots).glob("1.2-1.6-*.png"))
    print(f"\nScreenshots saved: {len(shots)}")
    for name in shots:
        print(f"  {name}")


if __name__ == "__main__":
    main()
