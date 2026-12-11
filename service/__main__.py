"""Start the scorer: python kya.py service [--port 8001].

Then start the bank with KYA_SCORER_URL=http://127.0.0.1:8001, and every payment is decided by
KYA instead of being allowed (record mode). State comes from data/state/ (KYA_STATE_DIR).
"""

from __future__ import annotations

import argparse

import uvicorn

from service.app import create_app


def main() -> int:
    parser = argparse.ArgumentParser(prog="python kya.py service")
    parser.add_argument("--host", default="127.0.0.1", help="bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8001, help="bind port (default: 8001)")
    args = parser.parse_args()
    app = create_app()  # loads the state once, before the first request
    print(f"KYA scorer at http://{args.host}:{args.port} (POST /score, POST /observe)")
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
