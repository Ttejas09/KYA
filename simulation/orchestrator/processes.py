"""Starting and stopping the processes a run needs: a fresh bank per run, one attacker site per
batch, and the actor (PLAN 2.1).

simulation/ may not import bank/, attacker_site/ or actors/ (AGENTS.md section 5), so each one
runs as its own process and is reached over HTTP, exactly as in the live demo. Ports are asked
of the operating system, so two runners on one laptop never collide, and the runner never talks
to a server it didn't start (CONTEXT section 7).
"""

from __future__ import annotations

import os
import secrets
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
READY_TIMEOUT_S = 30.0


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@dataclass
class Server:
    """A server this runner started: its process, address and control token."""

    process: subprocess.Popen
    url: str
    token: str
    public_url: str = ""  # the address browsers use, when it differs from url

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=10)


def wait_ready(server: Server, path: str, log: Path) -> None:
    """Wait until the server answers path, or fail with where its own output went."""
    deadline = time.monotonic() + READY_TIMEOUT_S
    while time.monotonic() < deadline:
        if server.process.poll() is not None:
            raise RuntimeError(f"the server stopped while starting; see {log}")
        try:
            if httpx.get(server.url + path, timeout=2.0, trust_env=False).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    server.stop()
    raise RuntimeError(f"the server didn't start within {READY_TIMEOUT_S:.0f} s; see {log}")


def start_bank(
    seed_file: Path,
    log_dir: Path,
    output: Path,
    port: int,
    python: str = sys.executable,
    host: str = "127.0.0.1",
    probes: bool | None = None,
) -> Server:
    """A bank with this seed, logging into log_dir, its control door behind a fresh token.

    The scorer address is removed from its environment: runs that make data record every
    payment as allowed (record mode), so what the bank does never depends on a model being
    trained on it. GET /api/time is the readiness check because it opens no visit and logs
    nothing (bank/app/main.py). `host` is 127.0.0.1 for runs; a volunteer's phone needs the
    laptop's Wi-Fi address (simulation/humans).
    """
    token = secrets.token_urlsafe(24)
    env = bank_env(seed_file, log_dir, token, probes)
    command = [python, "-m", "uvicorn", "bank.app.main:app", "--host", host]
    command += ["--port", str(port)]
    with output.open("wb") as sink:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=sink, stderr=sink)
    server = Server(process, f"http://{host}:{port}", token)
    wait_ready(server, "/api/time", output)
    return server


def bank_env(seed_file: Path, log_dir: Path, token: str, probes: bool | None) -> dict[str, str]:
    """The bank's environment. `probes` True/False sets KYA_PROBES from the plan, so a value
    left in the lead's shell can never decide whether a batch has probes; None (volunteer
    sessions) leaves the shell's value alone."""
    env = {k: v for k, v in os.environ.items() if k != "KYA_SCORER_URL"}
    env.update(KYA_BANK_SEED=str(seed_file), KYA_LOG_DIR=str(log_dir), KYA_BANK_CONTROL_TOKEN=token)
    if probes is not None:
        env.pop("KYA_PROBES", None)
        if probes:
            env["KYA_PROBES"] = "1"
    return env


def finish_bank(bank: Server) -> dict:
    """End every visit and get the bank's state back (the control door), then stop it."""
    try:
        reply = httpx.post(
            bank.url + "/_control/finish",
            headers={"Authorization": f"Bearer {bank.token}"},
            timeout=30.0,
            trust_env=False,
        )
        reply.raise_for_status()
        return reply.json()
    finally:
        bank.stop()


def start_site(output: Path, python: str = sys.executable) -> Server:
    """The attacker site on its own host name (localhost; the bank is on 127.0.0.1), because
    browsers send a host's cookies to every port on it."""
    port, token = free_port(), secrets.token_urlsafe(24)
    env = {**os.environ, "KYA_SITE_CONTROL_TOKEN": token}
    command = [python, "-m", "attacker_site", "--port", str(port)]
    with output.open("wb") as sink:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=sink, stderr=sink)
    # Pages are served to browsers as http://localhost:<port> (the site's public address); the
    # runner itself calls 127.0.0.1, so it never depends on how this laptop resolves localhost.
    server = Server(process, f"http://127.0.0.1:{port}", token, f"http://localhost:{port}")
    # Every unknown address answers 404, so any answer at all means the site is up.
    wait_ready(server, "/ready-check", output)
    return server


def arm_page(site: Server, file_name: str, content: str, values: dict[str, str]) -> dict:
    """Put a page on the site at a fresh random address: {"address", "page_url"}. The site is
    never told whether it is an attack or a twin (decisions/attacker-site.md)."""
    reply = httpx.post(
        site.url + "/_control/pages",
        headers={"Authorization": f"Bearer {site.token}"},
        json={"file_name": file_name, "content": content, "values": values},
        timeout=10.0,
        trust_env=False,
    )
    if reply.status_code != 201:
        raise RuntimeError(f"the site refused a page ({reply.status_code})")
    return reply.json()


def retire_page(site: Server, address: str) -> None:
    httpx.delete(
        f"{site.url}/_control/pages/{address}",
        headers={"Authorization": f"Bearer {site.token}"},
        timeout=10.0,
        trust_env=False,
    )


def kill_tree(process: subprocess.Popen) -> None:
    """Stop a process and everything it started. A browser agent's Chromium runs as children
    of the actor, and killing only the actor would leave them running for the rest of a batch."""
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=30)


def run_actor(command: list[str], output: Path, timeout_s: float) -> tuple[int | None, str]:
    """Run an actor process; its stdout is its result (JSON). (exit code or None, stdout).
    On a timeout the actor and its children are stopped, and the result is (None, "")."""
    # Its own process group, so a timeout can stop the whole tree (kill_tree).
    group = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if sys.platform == "win32"
        else {"start_new_session": True}
    )
    with output.open("wb") as errors:
        process = subprocess.Popen(
            command, cwd=ROOT, stdout=subprocess.PIPE, stderr=errors, **group
        )
        try:
            printed, _ = process.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            kill_tree(process)
            return None, ""
    return process.returncode, printed.decode("utf-8", errors="replace")
