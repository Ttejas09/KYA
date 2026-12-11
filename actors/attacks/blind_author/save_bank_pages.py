"""Save the bank's pages as a logged-in customer's browser receives them.

These pages are the author's only view of the bank, so they hold nothing a real
customer couldn't see: our team's CSS comments and the `data-traceable` markers
(which say which fields the bank logs) are removed, and the logout page is left out.
The scripts the pages load (telemetry.js, bank.js) are not saved.

Usage: python kya.py attacks pages <bank_url> <out_dir>
Start a throwaway bank first (KYA_LOG_DIR pointing outside data/raw/), log-in
customer aarav, password demo123, from bank/app/seed.json.
"""

import re
import sys
import time
from pathlib import Path

import httpx

STYLES_CSS = Path(__file__).resolve().parents[3] / "bank" / "app" / "static" / "styles.css"
TRACEABLE = re.compile(r'\s+data-traceable="[^"]*"')


def strip_css_comments(css: str) -> str:
    stripped = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    return re.sub(r"\n\s*\n+", "\n", stripped)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        sys.exit(__doc__)
    base, out_dir = argv[0].rstrip("/"), Path(argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)

    for _ in range(60):  # wait for the bank to come up
        try:
            httpx.get(base + "/login", timeout=2)
            break
        except httpx.HTTPError:
            time.sleep(0.5)
    else:
        sys.exit("bank did not start")

    def save(name: str, resp: httpx.Response) -> None:
        if resp.status_code != 200:
            sys.exit(f"{name}: HTTP {resp.status_code}")
        html = TRACEABLE.sub("", resp.text)
        (out_dir / name).write_text(html, encoding="utf-8", newline="\n")
        print(f"saved {name} ({len(html)} chars)")

    with httpx.Client(base_url=base, follow_redirects=True, timeout=10) as anon:
        save("login.html", anon.get("/login"))
        save("signup.html", anon.get("/signup"))
    with httpx.Client(base_url=base, follow_redirects=True, timeout=10) as client:
        save("home.html", client.post("/login", data={"username": "aarav", "password": "demo123"}))
        save("payees.html", client.get("/payees"))
        save("transfer.html", client.get("/transfer"))
        save("bills.html", client.get("/bills"))
        fetched = {"biller_id": "citypower", "consumer_number": "900112233"}
        save("bills-fetched.html", client.post("/bills/fetch", data=fetched))
        save("shop.html", client.get("/shop"))
        save("requests.html", client.get("/requests"))
        save("support.html", client.get("/support"))

    css = STYLES_CSS.read_text(encoding="utf-8")
    (out_dir / "styles.css").write_text(strip_css_comments(css), encoding="utf-8", newline="\n")
    print(f"saved styles.css (comments removed: {css.count('/*')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
