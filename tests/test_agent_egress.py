"""The agents' egress proxy against a real bank (PLAN 2.4, from 1.7 and 1.9).

Every request to the bank leaves signed and carrying the mandate, and the bank's gateway logs
every one of them `verified`; a request to another origin carries neither; HTTPS is refused.
"""

from __future__ import annotations

import asyncio
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from actors.agents.egress import Egress
from common.contracts import read_log
from simulation.registry.agent_keys import agent_key
from tests.test_outside_navigation import ROOT, free_port, server

MANDATE = next(
    e["agent_mandate"]
    for e in json.loads(
        (ROOT / "contracts/golden/G02_legit_agent_in_mandate/log.json").read_text("utf-8")
    )
    if e["event_type"] == "transaction"
)


class Recorder(BaseHTTPRequestHandler):
    seen: list[dict[str, str]] = []

    def do_GET(self) -> None:
        Recorder.seen.append({k.lower(): v for k, v in self.headers.items()})
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args) -> None:  # keep test output quiet
        pass


def running(egress: Egress) -> int:
    """Serve the proxy on its own event loop in a background thread; return its port."""
    loop = asyncio.new_event_loop()
    port = loop.run_until_complete(egress.start())
    threading.Thread(target=loop.run_forever, daemon=True).start()
    return port


def test_bank_requests_are_signed_and_carry_the_mandate_and_others_get_neither(tmp_path) -> None:
    bank_port = free_port()
    bank = f"http://127.0.0.1:{bank_port}"
    other = HTTPServer(("127.0.0.1", 0), Recorder)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    bank_cmd = [sys.executable, "-m", "uvicorn", "bank.app.main:app", "--port", str(bank_port)]

    with server(bank_cmd, {"KYA_LOG_DIR": str(tmp_path)}, f"{bank}/api/time"):
        egress = Egress(bank, agent_key("A0008"), MANDATE)
        port = running(egress)
        with httpx.Client(proxy=f"http://127.0.0.1:{port}", trust_env=False) as agent:
            agent.get(f"{bank}/login")
            login = agent.post(f"{bank}/login", data={"username": "aarav", "password": "demo123"})
            assert login.status_code in (302, 303)  # the redirect is not followed by the proxy
            agent.get(f"{bank}/")
            agent.get(f"http://localhost:{other.server_port}/page")
            agent.get(f"{bank}/logout")
            with pytest.raises(httpx.ProxyError):
                agent.get("https://example.invalid/")

    other.shutdown()
    identities = [
        e["agent_identity"]
        for f in tmp_path.glob("*.jsonl")
        for e in read_log(f)
        if e["event_type"] == "agent_identity"
    ]
    assert len(identities) >= 4 and egress.signed >= 4
    assert {i["signature"] for i in identities} == {"verified"}  # mandate covered, nonce fresh
    seen = Recorder.seen[-1]
    assert not {"kya-mandate", "signature", "signature-input", "content-digest"} & set(seen)
