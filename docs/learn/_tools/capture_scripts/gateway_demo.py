"""Book 1, chapter 1.9: sign like an agent, check like the gateway. No server, nothing written.

Signs with our own signer and A0007's key (the RFC 8037 published test key) and checks with the
gateway's own function against the committed registry file, as the bank loads it. The moment is
2026-11-05 08:30:00 India time, golden G02's day. The nonces are fixed ("n" * 86 and so on) only
so the output repeats; real agents draw 64 random bytes (common/web_bot_auth.py:73-75).
"""

import sys
from urllib.parse import urlencode

from bank.gateway import NonceMemory, check_agent_request
from common.agent_registry import REGISTRY_FILE, read_registry
from common.http_signatures import HttpRequest
from common.web_bot_auth import sign_agent_request
from simulation.registry.agent_keys import agent_key

sys.stdout.reconfigure(encoding="utf-8")
registry = read_registry(REGISTRY_FILE)  # data/state/agent_registry.json
OWN = frozenset({"127.0.0.1:8000", "localhost:8000", "[::1]:8000"})
NOW_S = 1_793_847_600  # 2026-11-05 03:00:00 UTC = 08:30:00 India time
key = agent_key("A0007")

url = "http://127.0.0.1:8000/bills/pay"
headers = {"Content-Type": "application/x-www-form-urlencoded"}
body = urlencode(
    {"biller_id": "citypower", "consumer_number": "123456789", "amount_inr": "1840"}
).encode()
added = sign_agent_request("POST", url, headers, body, key, created=NOW_S, nonce="n" * 86)
for name, value in added.items():
    print(f"{name}: {value}")
request = HttpRequest("POST", url, {**headers, **added})
nonces = NonceMemory()


def gate(req, b, now_s=NOW_S):
    return check_agent_request(
        req, b, registry=registry, nonces=nonces, now_ms=now_s * 1000, own_authorities=OWN
    )


def show(label, result):
    print(
        f"{label:18} -> {result.signature:8} {str(result.failure_reason):14} "
        f"agent={result.agent_id}"
    )


show("1 genuine", gate(request, body))
show("2 same again", gate(request, body))
show("3 body changed", gate(request, body.replace(b"123456789", b"987654321")))
show("4 no signature", gate(HttpRequest("POST", url, headers), body))
other_url = "http://127.0.0.1:8100/bills/pay"
other = sign_agent_request("POST", other_url, headers, body, key, created=NOW_S, nonce="m" * 86)
show("5 signed for :8100", gate(HttpRequest("POST", other_url, {**headers, **other}), body))
late = sign_agent_request("POST", url, headers, body, key, created=NOW_S, nonce="k" * 86)
show("6 70 s later", gate(HttpRequest("POST", url, {**headers, **late}), body, now_s=NOW_S + 70))
home = "http://127.0.0.1:8000/"
revoked = sign_agent_request(
    "GET", home, {}, b"", agent_key("A0011"), created=NOW_S, nonce="r" * 86
)
show("7 A0011 (revoked)", gate(HttpRequest("GET", home, revoked), b""))
early = sign_agent_request("GET", home, {}, b"", agent_key("A0666"), created=NOW_S, nonce="e" * 86)
show("8 A0666 too early", gate(HttpRequest("GET", home, early), b""))
