"""Book 1, chapter "The front end and its freeze": the frozen Balance page, as a browser shows it.

This is the books' own script, not project code. capture.py starts a private bank for it (record
mode, the demo seed bank/app/seed.json, the public development salt, logs in a temporary folder)
and passes --bank, --log-dir and --shots. The script signs in as the demo customer C0101 with
Playwright's Chromium, once at 1440 x 900 (a desktop) and once at 390 x 844 (a phone), and saves
the two Balance pages side by side as one picture. The demo seed's password is read from
bank/app/seed.json at run time and never printed.

It then prints what the live page itself loaded: the colour tokens on :root (read back from the
browser's computed style, so they are the tokens styles.css really delivers), the three typefaces
in use, and the text of #account-balance, the one element every bot reads.
"""

import argparse
import json
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

TOKENS_JS = """() => {
  const names = [];
  for (const sheet of document.styleSheets) {
    for (const rule of sheet.cssRules) {
      if (rule.selectorText === ':root') {
        for (const name of rule.style) { if (name.startsWith('--')) names.push(name); }
      }
    }
  }
  const root = getComputedStyle(document.documentElement);
  return names.map(n => [n, root.getPropertyValue(n).trim()]);
}"""
FONTS_JS = """() => [...document.fonts].filter(f => f.status === 'loaded')
  .map(f => f.family.replaceAll('"', '') + ' ' + f.weight)"""


def demo_login() -> tuple[str, str]:
    """C0101's username and password, from the demo seed (the password is never printed)."""
    seed = json.loads(Path("bank/app/seed.json").read_text(encoding="utf-8"))
    customer = next(c for c in seed["customers"] if c["customer_id"] == "C0101")
    return customer["username"], customer["password"]


def balance_page(browser, bank: str, width: int, height: int, path: Path):  # type: ignore[no-untyped-def]
    username, password = demo_login()
    context = browser.new_context(
        viewport={"width": width, "height": height}, device_scale_factor=2
    )
    page = context.new_page()
    page.goto(bank + "/login")
    page.fill("#login-username", username)
    page.fill("#login-password", password)
    page.click("#login-submit")
    page.wait_for_selector("#account-balance")
    page.evaluate("document.fonts.ready.then(() => true)")
    page.screenshot(path=str(path), animations="disabled")
    return context, page


def side_by_side(left: Path, right: Path, out: Path) -> None:
    """The desktop and the phone page at one height, with a white gap between them."""
    a, b = Image.open(left), Image.open(right)
    height = 1400
    a = a.resize((round(a.width * height / a.height), height), Image.LANCZOS)
    b = b.resize((round(b.width * height / b.height), height), Image.LANCZOS)
    gap = 60
    canvas = Image.new("RGB", (a.width + gap + b.width, height), "white")
    canvas.paste(a, (0, 0))
    canvas.paste(b, (a.width + gap, 0))
    canvas.save(out, optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bank", required=True)
    parser.add_argument("--log-dir", required=True)
    parser.add_argument("--shots", required=True)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    shots = Path(args.shots)
    work = Path(args.log_dir).parent  # capture.py's temporary folder, deleted after the run
    desktop, phone = work / "desktop.png", work / "phone.png"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        _, page = balance_page(browser, args.bank, 1440, 900, desktop)
        tokens = page.evaluate(TOKENS_JS)
        fonts = sorted(set(page.evaluate(FONTS_JS)))
        balance = page.inner_text("#account-balance")
        balance_page(browser, args.bank, 390, 844, phone)
        browser.close()
    side_by_side(desktop, phone, shots / "front-end-dashboard.png")

    colours = [(name, value) for name, value in tokens if value.startswith("#")]
    print(f"Custom properties on :root: {len(tokens)}, of which colours: {len(colours)}")
    for i in range(0, len(colours), 3):
        row = colours[i : i + 3]
        print("  " + "".join(f"{name + ' ' + value:27}" for name, value in row).rstrip())
    print("Typefaces the page loaded:")
    for font in fonts:
        print(f"  {font}")
    print(f"#account-balance holds: {balance}")
    print("Saved front-end-dashboard.png (1440 x 900 beside 390 x 844)")


if __name__ == "__main__":
    main()
