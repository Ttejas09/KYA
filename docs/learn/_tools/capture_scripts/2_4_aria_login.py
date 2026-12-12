"""Book 2, chapter 2.4: the bank's login page as an accessibility snapshot.

This is the books' own script, not project code, and no agent or model runs. capture.py starts a
private bank for it (record mode, the demo seed, logs in a temporary folder) and passes --bank
and --log-dir. The script opens the login page in Playwright's Chromium, in a window as wide as
the agents' (actors/agents/browser.py, WINDOW), and prints Playwright's accessibility snapshot of
the whole page in its "ai" mode: each element's role and name, with a ref to act on. That is the
kind of text our accessibility-tree agents read (Playwright MCP, PLAN 2.4); MCP's own reply wraps
it with a few lines of its own (the page's address and title), which are not shown here.

The page's demo-access note prints the demo seed's logins; they are masked in the output.
"""

import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def demo_logins() -> list[tuple[str, str]]:
    seed = json.loads(Path("bank/app/seed.json").read_text(encoding="utf-8"))
    return [(c["username"], c["password"]) for c in seed["customers"]]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bank", required=True)
    parser.add_argument("--log-dir", required=True)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(args.bank.rstrip("/") + "/login")
        page.wait_for_selector("#login-form")
        snapshot = page.aria_snapshot(mode="ai")
        browser.close()
    logins = demo_logins()
    for username, password in logins:  # whole logins first, then any password left alone
        snapshot = snapshot.replace(f"{username} / {password}", "<demo login, masked>")
    for _username, password in logins:
        snapshot = snapshot.replace(password, "<masked>")
    lines = snapshot.splitlines()
    print(snapshot)
    print(f"--- {len(lines)} lines, {snapshot.count('[ref=')} elements with a ref")


if __name__ == "__main__":
    main()
