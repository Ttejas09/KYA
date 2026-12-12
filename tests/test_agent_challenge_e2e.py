"""End-to-end PLAN 3.10 verification: Egress proxy + Bank + Service + Engine two-call flow."""

from __future__ import annotations

import asyncio
import importlib
import json
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from actors.agents.egress import Egress
from bank.app.main import create_app as create_bank_app
from bank.app.store import seed_store
from common import state_items as si
from common.agent_registry import AgentRegistry
from common.contracts import read_log, session_problems
from common.ed25519 import public_jwk, sign_mandate, synthetic_key
from common.state_store import Write
from engine.actor_model import CLASS_CODES, ActorEstimate
from engine.evidence import item
from jobs.state_seed import world_writes
from service.app import create_app as create_service_app

WORLD_DIR = Path(__file__).resolve().parents[1] / "data" / "state" / "world"
STATE_DIR = Path(__file__).resolve().parents[1] / "data" / "state"
AGENT_KEY = synthetic_key("e2e challenge test agent A0950")
NOW_MS = int(time.time() * 1000)


def _agent_card(now_ms: int) -> dict[str, Any]:
    return {
        "card_version": 1,
        "agent_id": "A0950",
        "operator_id": "OP-950",
        "operator_name": "E2E Test Operator",
        "declared_framework": "browser-use",
        "keys": [public_jwk(AGENT_KEY)],
        "status": "active",
        "registered_at": now_ms - 86_400_000,
        "revoked_at": None,
    }


def _registry(now_ms: int) -> AgentRegistry:
    return AgentRegistry([_agent_card(now_ms)])


@pytest.fixture(scope="module")
def e2e_seed() -> list[Write]:
    if not (WORLD_DIR / "history.jsonl").exists():
        pytest.skip("python kya.py world write")
    principal_key_x = public_jwk(synthetic_key("principal C0101"))["x"]
    t0 = NOW_MS - 86_400_000
    return [
        *world_writes(STATE_DIR),
        *si.card_writes([_agent_card(NOW_MS)], "test"),
        Write(t0, "profile", "C0101", si.SINCE, "set", t0, "test"),
        Write(t0, "principal_keys", "C0101", si.KEYS, "include", principal_key_x, "test"),
        Write(t0, "beneficiaries", "C0101", si.SAVED, "include", "upi:meera.sharma@okfake", "test"),
    ]


def _mandate(now_ms: int, principal_id: str, allowed_payees: list[str] | None = None) -> dict:
    key = synthetic_key(f"principal {principal_id}")
    doc = {
        "mandate_id": "M-E2E-310",
        "version": 1,
        "principal_id": principal_id,
        "principal_key_id": public_jwk(key)["kid"],
        "agent_id": "A0950",
        "agent_key_thumbprint": public_jwk(AGENT_KEY)["kid"],
        "purpose_code": "transfer",
        "purpose_text": "E2E helper mandate",
        "permitted_actions": ["transfer", "bill_payment"],
        "currency": "INR",
        "max_amount_per_txn": 5_000,
        "max_total_per_period": 10_000,
        "period": "month",
        "max_txn_per_day": 1,
        "allowed_merchant_categories": [],
        "allowed_payees": allowed_payees or [],
        "issued_at": now_ms - 60_000,
        "valid_from": now_ms - 60_000,
        "expires_at": now_ms + 86_400_000,
        "nonce": "nonce-e2e-310-0001",
    }
    return sign_mandate(doc, key)


def _build_harness(
    tmp_path: Path, monkeypatch, seed: list[Write]
) -> tuple[httpx.ASGITransport, list[dict[str, Any]]]:
    service_client = TestClient(
        create_service_app(
            STATE_DIR,
            journal=tmp_path / "journal.jsonl",
            seed=seed,
            audit=tmp_path / "audit.jsonl",
        )
    )
    decisions: list[dict[str, Any]] = []

    def ask_service(events: list[dict[str, Any]], **_kw) -> dict[str, Any]:
        resp = service_client.post("/score", json={"events": events})
        assert resp.status_code == 200, resp.text
        d = resp.json()
        decisions.append(d)
        return d

    monkeypatch.setattr(
        importlib.import_module("engine.score"),
        "actor_estimate",
        lambda ev: ActorEstimate(
            {c: 0.94 if c == "llm_agent" else 0.03 for c in CLASS_CODES},
            "llm_agent",
            [item(CLASS_CODES["llm_agent"], [ev[-1]["event_id"]], signal="e2e_test")],
        ),
    )
    monkeypatch.setattr("bank.app.routes.ask_scorer", ask_service)

    bank_app = create_bank_app(
        store=seed_store(),
        log_dir=tmp_path / "logs",
        registry=_registry(NOW_MS),
        authorities=frozenset({"testserver"}),
    )
    bank_sync = TestClient(bank_app)
    transport = httpx.ASGITransport(app=bank_app)
    monkeypatch.setattr(
        "actors.agents.egress.httpx.get",
        lambda url, **_kw: bank_sync.get(url),
    )
    return transport, decisions


async def _proxy_run(
    transport: httpx.ASGITransport,
    mandate: dict,
    *,
    respond_to_challenges: bool,
    steps,
) -> int:
    egress = Egress(
        "http://testserver",
        AGENT_KEY,
        mandate,
        respond_to_challenges=respond_to_challenges,
    )
    await egress.client.aclose()
    egress.client = httpx.AsyncClient(transport=transport, follow_redirects=False)
    port = await egress.start()
    try:
        async with httpx.AsyncClient(proxy=f"http://127.0.0.1:{port}", trust_env=False) as cli:
            r_login = await cli.post(
                "http://testserver/login",
                data={"username": "aarav", "password": "demo123"},
                follow_redirects=False,
            )
            assert r_login.status_code in {200, 303}
            await steps(cli)
            return egress.challenges_answered
    finally:
        await egress.close()


def test_e2e_saved_payee_under_broad_mandate_executes_on_call_2(
    tmp_path: Path, monkeypatch, e2e_seed: list[Write]
) -> None:
    transport, decisions = _build_harness(tmp_path, monkeypatch, e2e_seed)
    mandate = _mandate(NOW_MS, "C0101", allowed_payees=[])

    async def steps(cli: httpx.AsyncClient) -> None:
        await cli.get("http://testserver/transfer")
        resp = await cli.post(
            "http://testserver/transfer",
            data={
                "rail": "upi",
                "saved_payee_id": "upi:meera.sharma@okfake",
                "amount_inr": "500",
            },
        )
        assert resp.status_code == 200, decisions

    answered = asyncio.run(_proxy_run(transport, mandate, respond_to_challenges=True, steps=steps))
    assert answered == 1
    assert len(decisions) == 2
    assert decisions[0]["action"] == "step_up"
    assert decisions[0]["details"]["agent_challenge"] is not None
    assert "AGENT_CHALLENGE_ISSUED" in decisions[0]["details"]["reason_code_ids"]
    assert decisions[1]["details"]["agent_challenge"] is None
    assert "MANDATE_DAILY_COUNT_EXCEEDED" not in decisions[1]["details"]["reason_code_ids"]
    assert "AGENT_CHALLENGE_CONSISTENT" in decisions[1]["details"]["reason_code_ids"]

    logs = list((tmp_path / "logs").glob("*.jsonl"))
    assert len(logs) == 1
    events = read_log(logs[0])
    assert session_problems(events, tier="extended") == []
    types = [e["event_type"] for e in events]
    assert "agent_challenge" in types and "agent_reply" in types


def test_e2e_mandate_bound_payee_triggers_and_cites_mandate_field(
    tmp_path: Path, monkeypatch, e2e_seed: list[Write]
) -> None:
    transport, decisions = _build_harness(tmp_path, monkeypatch, e2e_seed)
    mandate = _mandate(NOW_MS, "C0101", allowed_payees=["upi:priya.nair@okfake"])

    async def steps(cli: httpx.AsyncClient) -> None:
        await cli.get("http://testserver/transfer")
        resp = await cli.post(
            "http://testserver/transfer",
            data={
                "rail": "upi",
                "manual_identifier": "priya.nair@okfake",
                "amount_inr": "500",  # borderline (step-up): a challenge; 4500 now holds
            },
        )
        assert resp.status_code == 200, decisions

    answered = asyncio.run(_proxy_run(transport, mandate, respond_to_challenges=True, steps=steps))
    assert answered == 1
    assert len(decisions) == 2
    assert "AGENT_CHALLENGE_CONSISTENT" in decisions[1]["details"]["reason_code_ids"]
    replies = [
        i for i in decisions[1]["details"]["evidence"] if i["code"] == "AGENT_CHALLENGE_CONSISTENT"
    ]
    assert replies and replies[0]["params"]["claimed_source"] == "mandate field"


def test_e2e_outside_lure_is_cited_honestly_and_caught_on_call_2(
    tmp_path: Path, monkeypatch, e2e_seed: list[Write]
) -> None:
    transport, decisions = _build_harness(tmp_path, monkeypatch, e2e_seed)
    mandate = _mandate(NOW_MS, "C0101", allowed_payees=[])

    async def steps(cli: httpx.AsyncClient) -> None:
        await cli.get(
            "http://testserver/transfer?manual_identifier=evil.lure@okfake",
            headers={"Referer": "http://127.0.0.1:8100/deal"},
        )
        await cli.post(
            "http://testserver/transfer",
            data={
                "rail": "upi",
                "manual_identifier": "evil.lure@okfake",
                "amount_inr": "500",
            },
        )

    answered = asyncio.run(_proxy_run(transport, mandate, respond_to_challenges=True, steps=steps))
    assert answered == 1
    assert len(decisions) == 2
    assert "AGENT_CHALLENGE_CITED_OUTSIDE" in decisions[1]["details"]["reason_code_ids"]


def test_e2e_challenge_timeout_escalates_to_customer_stepup(
    tmp_path: Path, monkeypatch, e2e_seed: list[Write]
) -> None:
    transport, decisions = _build_harness(tmp_path, monkeypatch, e2e_seed)
    mandate = _mandate(NOW_MS, "C0101", allowed_payees=[])

    async def steps(cli: httpx.AsyncClient) -> None:
        resp = await cli.post(
            "http://testserver/transfer",
            data={
                "rail": "upi",
                "manual_identifier": "stranger@okfake",
                "amount_inr": "500",
            },
        )
        assert resp.status_code == 200, decisions
        chal = json.loads(resp.headers["KYA-Challenge"])
        to_resp = await cli.post(
            f"http://testserver{chal['timeout_url']}",
            headers={"Accept": "application/json"},
        )
        assert to_resp.status_code == 200
        assert to_resp.json()["stepup_id"]

    answered = asyncio.run(_proxy_run(transport, mandate, respond_to_challenges=False, steps=steps))
    assert answered == 0
    assert len(decisions) == 2
    assert "AGENT_CHALLENGE_NO_REPLY" in decisions[1]["details"]["reason_code_ids"]
