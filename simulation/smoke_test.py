"""python kya.py smoke-test: one bot and one run per agent mode, on a throwaway bank.

How it works: a bank starts on a free port in record mode, logging to a temporary folder
(never data/raw/). Then one plain-HTTP bot and, if Ollama is running, one job per agent mode is
run exactly as the orchestrator runs them (`python -m actors.agents --job`): sign in as the demo
customer, signed as a registered agent, and read the balance. It prints a table (mode, model,
finished, minutes) for the team chat, so the lead can see what each laptop handles.

With KYA_SMOKE_AGENT_MODEL=claude-haiku-5-5 the page-code and accessibility jobs use that model
instead, as `kya.py run --agent-model` does (decisions/agents-on-claude-haiku.md); kya.py reads
ANTHROPIC_API_KEY from .env.
"""

from __future__ import annotations

import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from simulation.registry.agent_keys import agent_key

ROOT = Path(__file__).resolve().parents[1]
OLLAMA = "http://127.0.0.1:11434"
TEXT_MODELS = ["qwen3:8b", "llama3.1:8b", "qwen3:4b"]  # the first one present is used
VISION_MODELS = ["qwen3-vl:8b", "qwen3-vl:4b"]
MODES = [
    ("page code", "browser-use", TEXT_MODELS),
    ("accessibility tree", "playwright-mcp-loop", TEXT_MODELS),
    ("screenshots", "midscene", VISION_MODELS),
]
AGENT = "A0008"  # a registered test agent (simulation/registry/roster.py)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def models_present() -> set[str]:
    try:
        return {
            m["name"]
            for m in httpx.get(f"{OLLAMA}/api/tags", trust_env=False, timeout=3).json()["models"]
        }
    except httpx.HTTPError:
        return set()


def job_for(framework: str, model: str, bank_url: str) -> dict:
    raw = agent_key(AGENT).private_bytes_raw()
    return {
        "job_version": 1,
        "run_id": "R-SMOKE",
        "seed": 1,
        "bank_url": bank_url,
        "framework": framework,
        "model": model,
        "mimicry_level": 0,
        "credentials": {"username": "aarav", "password": "demo123"},
        "signing": {
            "agent_id": AGENT,
            "private_key": base64.urlsafe_b64encode(raw).decode().rstrip("="),
        },
        "mandate": None,
        "instruction": "Tell me my current account balance.",
        "followup_instruction": None,
    }


def timed(command: list[str], output: Path) -> tuple[bool, float]:
    started = time.monotonic()
    with output.open("w", encoding="utf-8") as log:
        done = subprocess.run(
            command, cwd=ROOT, stdout=subprocess.PIPE, stderr=log, text=True, check=False
        )
    try:  # the bots print indented JSON, the agents one line
        finished = done.returncode == 0 and bool(json.loads(done.stdout).get("completed"))
    except json.JSONDecodeError:
        finished = False
    return finished, (time.monotonic() - started) / 60


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    work = Path(tempfile.mkdtemp(prefix="kya-smoke-"))
    port = free_port()
    bank_url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "KYA_LOG_DIR": str(work / "logs")}
    env.pop("KYA_SCORER_URL", None)
    bank = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bank.app.main:app", "--port", str(port)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    rows = []
    try:
        for _ in range(100):
            try:
                httpx.get(f"{bank_url}/api/time", trust_env=False, timeout=1)
                break
            except httpx.HTTPError:
                time.sleep(0.2)
        bot = [
            sys.executable,
            "-m",
            "actors.bots",
            "--framework",
            "httpx",
            "--task",
            "balance_scraping",
            "--bank-url",
            bank_url,
        ]
        rows.append(("bot (plain HTTP)", "-", *timed(bot, work / "bot.txt")))
        have = models_present()
        swap = os.environ.get("KYA_SMOKE_AGENT_MODEL", "").strip()
        if not have:
            print("Ollama is not running, so the local-model modes were skipped.")
        for mode, framework, wanted in MODES:
            if swap and framework != "midscene":
                model = swap
            elif not have:
                continue
            else:
                model = next((m for m in wanted if m in have), None)
            if model is None:
                rows.append((mode, "no model: ollama pull " + wanted[-1], False, 0.0))
                continue
            folder = work / framework
            folder.mkdir()
            (folder / "job.json").write_text(
                json.dumps(job_for(framework, model, bank_url)), "utf-8"
            )
            command = [sys.executable, "-m", "actors.agents", "--job", str(folder / "job.json")]
            print(f"running {mode} with {model} ...", flush=True)
            rows.append((mode, model, *timed(command, folder / "actor.txt")))
    finally:
        bank.terminate()
    print(f"\n{'mode':<20} {'model':<17} {'finished':<9} minutes")
    for mode, model, finished, minutes in rows:
        print(f"{mode:<20} {model:<17} {'yes' if finished else 'NO':<9} {minutes:.1f}")
    print(f"\nDetails of each run: {work}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
