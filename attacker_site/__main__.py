"""Start the attacker site: python kya.py attacker-site [--port 8100] [--public-url URL].

The run orchestrator (PLAN 2.1) talks to the site's control door with a token. Set it in the
environment as KYA_SITE_CONTROL_TOKEN before starting both; if it isn't set, a fresh token is
made up and printed here, for trying the site by hand.

The site must be on a different host name from the bank, not just another port, because
browsers send a host's cookies to every port on it. With the bank at http://127.0.0.1:8000,
the default public address http://localhost:8100 is a different host.
"""

from __future__ import annotations

import argparse
import os
import secrets

import uvicorn

from attacker_site.site import create_site


def main() -> int:
    parser = argparse.ArgumentParser(prog="python kya.py attacker-site")
    parser.add_argument("--host", default="127.0.0.1", help="bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8100, help="bind port (default: 8100)")
    parser.add_argument(
        "--public-url",
        help="the site's origin as browsers reach it (default: http://localhost:<port>)",
    )
    args = parser.parse_args()
    public_url = args.public_url or f"http://localhost:{args.port}"

    token = os.environ.get("KYA_SITE_CONTROL_TOKEN")
    if not token:
        token = secrets.token_urlsafe(24)
        print(f"KYA_SITE_CONTROL_TOKEN was not set; this run's control token is: {token}")
    print(f"Attacker site at {public_url} (bound to {args.host}:{args.port})")
    uvicorn.run(create_site(public_url, token), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
