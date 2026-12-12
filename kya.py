"""KYA task runner: one command for every job, on Windows and Mac.

Usage:
    python kya.py setup     create .venv with Python 3.13 and install the project
    python kya.py test      run all tests
    python kya.py lint      check code style
    python kya.py validate  check files against contracts/: logs by default,
                            or --base | --mandate | --card | --label | --decision
    python kya.py golden    rebuild the golden sessions (contracts/golden/) from their scripts
    python kya.py mandate   issue a mandate signed by a customer's device key, or check one:
                            mandate issue --principal C0101 --agent A0008 ... --out m.json
                            mandate check m.json
    python kya.py registry  show the agent registry, or save it as a seed file:
                            registry list | registry card A0008 | registry write --out r.json
    python kya.py attacks   the blind attack author's tools (lock, pages, author, report,
                            check, seal, import): see actors/attacks/blind_author/__main__.py
    python kya.py attacker-site  the outside pages, on their own origin (default
                            http://localhost:8100): see attacker_site/site.py
    python kya.py baseline  what the frozen rule-based baseline decides for session logs:
                            baseline <log files>
    python kya.py paysim    fetch PaySim from Kaggle (fetch), extract its shapes (profile),
                            or write its provenance report (report)
    python kya.py world     write the synthetic customers and their history, or check them
    python kya.py human     record one volunteer session: human --person P-001 --card H02
    python kya.py dataset   clean, split and check the merged data (build [--freeze]), or
                            confirm nothing changed since (check), or copy train sessions
                            with the fitted generator (generate)
    python kya.py train     the generator's realism check (realism), or fit actor model A
                            (actor-a) -> models/, results/
    python kya.py latency   time the scorer on this machine, step by step (design p.21):
                            latency [log files] [--repeat 50] -> results/latency/latency.json

Why a Python script and not a Makefile: Windows has no `make`, and teammates who
don't code should only ever need to type `python kya.py <command>`.
Commands that later PLAN steps will build are listed too; they say which step builds them.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON_VERSION = "3.13"  # must match requires-python in pyproject.toml

# Command name -> the PLAN step that builds it. Shown in `--help` so everyone sees the full picture.
NOT_BUILT_YET: dict[str, str] = {}


def venv_python() -> Path:
    """Path to the project's own Python inside .venv."""
    # Windows keeps the interpreter in Scripts\, Mac and Linux in bin/.
    if os.name == "nt":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


# Commands that never read .env: tests must not see the real salt, and setup comes first.
NO_ENV_FILE = {"setup", "test", "lint"}


def load_env_file(path: Path = ROOT / ".env") -> None:
    """Put .env's KEY=value lines into the environment, for this command and what it starts.

    A variable already set in the shell wins, and an empty value is skipped, so `KYA_SCORER_URL=`
    leaves record mode on. A variable set *empty* in the shell doesn't win: some terminals export
    ANTHROPIC_API_KEY="" and it would hide the real key. Values are never printed.
    """
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if value and not os.environ.get(key):
            os.environ[key] = value


def run(cmd: list[str | Path]) -> int:
    """Run a command from the repo root. It's printed first, so nothing happens out of sight."""
    print("  >", " ".join(str(part) for part in cmd))
    return subprocess.call([str(part) for part in cmd], cwd=ROOT)


def find_python() -> list[str] | None:
    """Return a command that starts Python 3.13, or None if it isn't installed."""
    candidates = [[sys.executable]]
    if os.name == "nt":
        # The Windows launcher `py` can start any installed version.
        candidates += [["py", f"-V:{PYTHON_VERSION}"], ["py", f"-{PYTHON_VERSION}"]]
    candidates += [[f"python{PYTHON_VERSION}"], ["python3"], ["python"]]

    ask_version = "import sys; print('%d.%d' % sys.version_info[:2])"
    for cmd in candidates:
        try:
            result = subprocess.run(
                [*cmd, "-c", ask_version], capture_output=True, text=True, timeout=30
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0 and result.stdout.strip() == PYTHON_VERSION:
            return cmd
    return None


def not_set_up() -> bool:
    """True (with a hint) when `setup` hasn't been run yet."""
    if venv_python().exists():
        return False
    print("The project isn't set up yet. Run: python kya.py setup")
    return True


def cmd_setup(_args: argparse.Namespace) -> int:
    if not venv_python().exists():
        python = find_python()
        if python is None:
            print(f"Python {PYTHON_VERSION} was not found.")
            print("Install it from https://www.python.org/downloads/")
            print("(on Windows, tick 'Add python.exe to PATH'), then run: python kya.py setup")
            return 1
        print(f"Creating .venv with Python {PYTHON_VERSION} ...")
        if run([*python, "-m", "venv", VENV]) != 0:
            return 1

    print("Installing the project and its tools ...")
    if run([venv_python(), "-m", "pip", "install", "--quiet", "--upgrade", "pip"]) != 0:
        return 1
    # dev: tests and lint; data: pandas and matplotlib; actors: the bots' browsers;
    # agents: browser-use, the MCP client and Ollama's client (PLAN 2.4)
    extras = ".[dev,data,models,actors,agents]"
    if run([venv_python(), "-m", "pip", "install", "--quiet", "-e", extras]) != 0:
        return 1
    print("Installing the browser the bots and agents use ...")
    if run([venv_python(), "-m", "playwright", "install", "chromium"]) != 0:
        return 1
    node = shutil.which("npm")
    if node:  # Playwright MCP and Midscene (agent runners); they use our Chromium, so no download
        print("Installing the agents' Node packages ...")
        folder = ROOT / "actors" / "agents" / "node"
        env = {**os.environ, "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD": "1"}
        if subprocess.run([node, "ci", "--no-audit", "--no-fund"], cwd=folder, env=env).returncode:
            return 1
    else:
        print("Node.js is not installed: fine for bot runners; agent runners need it (Step 2).")
    report_ollama()
    print("\nSetup OK")
    return 0


AGENT_MODELS = ["qwen3:8b", "llama3.1:8b", "qwen3:4b", "qwen3-vl:8b", "qwen3-vl:4b"]


def report_ollama() -> None:
    """Say whether Ollama is running and which of the agents' models it has (bot-only
    laptops don't need it, so this never fails setup)."""
    import json
    import urllib.request

    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as answer:
            have = {m["name"] for m in json.load(answer)["models"]}
    except OSError:
        print("Ollama is not running: agent runners, start it (see RUN_AGENTS_LOCALLY.md, Step 3).")
        return
    for model in AGENT_MODELS:
        print(f"  {model:<12} {'present' if model in have else 'missing: ollama pull ' + model}")


def cmd_test(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "pytest", "-q", *args.passthrough])


def cmd_lint(_args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    if run([venv_python(), "-m", "ruff", "check", "."]) != 0:
        return 1
    return run([venv_python(), "-m", "ruff", "format", "--check", "."])


def cmd_validate(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "common.contracts", *args.passthrough])


def cmd_golden(_args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "simulation.golden"])


def cmd_mandate(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "simulation.mandates", *args.passthrough])


def cmd_registry(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "simulation.registry", *args.passthrough])


def cmd_attacks(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "actors.attacks.blind_author", *args.passthrough])


def cmd_baseline(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "evaluation.baselines", *args.passthrough])


def cmd_train(args: argparse.Namespace) -> int:
    """realism | actor-a: training/ (PLAN 3.20's realism check, PLAN 2.8)."""
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "training", *args.passthrough])


def cmd_eval(args: argparse.Namespace) -> int:
    return run([venv_python(), "-m", "evaluation", *args.passthrough])


def cmd_demo(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "simulation.demo", *args.passthrough])


def cmd_console(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "console", *args.passthrough])


def cmd_latency(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "evaluation.latency", *args.passthrough])


def cmd_paysim(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "simulation.principals", *args.passthrough])


def orchestrator(command: str) -> Callable[[argparse.Namespace], int]:
    """plan | run | merge: the run orchestrator (PLAN 2.1)."""

    def handler(args: argparse.Namespace) -> int:
        if not_set_up():
            return 1
        return run([venv_python(), "-m", "simulation.orchestrator", command, *args.passthrough])

    return handler


def cmd_world(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "simulation.principals.world_files", *args.passthrough])


def cmd_human(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "simulation.humans", *args.passthrough])


def cmd_dataset(args: argparse.Namespace) -> int:
    """build | check: the dataset builder (PLAN 2.15)."""
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "simulation.dataset", *args.passthrough])


def cmd_bank(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run(
        [
            venv_python(),
            "-m",
            "uvicorn",
            "bank.app.main:app",
            "--host",
            args.host,
            "--port",
            str(args.port),
        ]
    )


def cmd_smoke_test(_args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "simulation.smoke_test"])


def cmd_service(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "service", *args.passthrough])


def cmd_attacker_site(args: argparse.Namespace) -> int:
    if not_set_up():
        return 1
    return run([venv_python(), "-m", "attacker_site", *args.passthrough])


def not_built(name: str, step: str) -> Callable[[argparse.Namespace], int]:
    """Handler for a command that a later PLAN step will build."""

    def handler(_args: argparse.Namespace) -> int:
        print(f"'{name}' isn't built yet. It arrives in PLAN step {step} (see docs/PLAN.md).")
        return 1

    return handler


def main() -> int:
    parser = argparse.ArgumentParser(prog="python kya.py", description="KYA task runner.")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("setup", help="create .venv and install everything").set_defaults(
        func=cmd_setup
    )
    commands.add_parser(
        "test", help="run all tests (extra pytest options pass through)"
    ).set_defaults(func=cmd_test, passes_through=True)
    commands.add_parser("lint", help="check code style").set_defaults(func=cmd_lint)
    commands.add_parser(
        "validate", help="check files: <files> [--base|--mandate|--card|--label|--decision]"
    ).set_defaults(func=cmd_validate, passes_through=True)
    commands.add_parser(
        "golden", help="rebuild the golden sessions in contracts/golden/ from their scripts"
    ).set_defaults(func=cmd_golden)
    commands.add_parser(
        "mandate", help="issue a signed mandate or check one: issue ... | check <file>"
    ).set_defaults(func=cmd_mandate, passes_through=True)
    commands.add_parser(
        "registry", help="show the agent registry or save it: list | card <agent> | write --out <f>"
    ).set_defaults(func=cmd_registry, passes_through=True)
    commands.add_parser(
        "attacks",
        help="blind attack author: lock | pages | author | report | check | seal | import",
    ).set_defaults(func=cmd_attacks, passes_through=True)
    commands.add_parser(
        "baseline", help="decide session logs with the frozen rule-based baseline: <log files>"
    ).set_defaults(func=cmd_baseline, passes_through=True)
    commands.add_parser(
        "train",
        help="fit on the frozen split: realism | actor-a | actor-b | novelty | goals | fusion",
    ).set_defaults(func=cmd_train, passes_through=True)
    commands.add_parser(
        "eval",
        help="metrics, studies and figures: [--split validation|test] [--bootstrap N] | freeze | reproduce",
    ).set_defaults(func=cmd_eval, passes_through=True)
    commands.add_parser(
        "latency", help="time the scorer step by step: [log files] [--repeat 50] [--out DIR]"
    ).set_defaults(func=cmd_latency, passes_through=True)
    commands.add_parser(
        "demo", help="the finals demo: up [--keep] | agent legit|hijack | replays (PLAN 5.2)"
    ).set_defaults(func=cmd_demo, passes_through=True)
    commands.add_parser(
        "console", help="the analyst console alone, on http://127.0.0.1:8200 [--port N]"
    ).set_defaults(func=cmd_console, passes_through=True)
    commands.add_parser(
        "paysim",
        help="PaySim: fetch (from Kaggle) | profile (its shapes) | report (provenance page)",
    ).set_defaults(func=cmd_paysim, passes_through=True)
    commands.add_parser(
        "world",
        help="synthetic customers and their history: write (to data/state/world/) | check",
    ).set_defaults(func=cmd_world, passes_through=True)
    for name, text in (
        ("plan", "write one run plan per laptop: --batch-seed B [--scale S] [--only bots]"),
        ("run", "run a laptop's plan, resumably: --plan <file> [--only bots|agents]"),
        ("merge", "combine the laptops' outbox zips into data/: <zips>"),
    ):
        commands.add_parser(name, help=text).set_defaults(
            func=orchestrator(name), passes_through=True
        )
    commands.add_parser(
        "human", help="record one volunteer session: --person P-001 --card H02 [--lan-ip IP]"
    ).set_defaults(func=cmd_human, passes_through=True)
    commands.add_parser(
        "dataset",
        help="clean, split and check the merged data: build [--freeze] | check | pack",
    ).set_defaults(func=cmd_dataset, passes_through=True)
    bank = commands.add_parser("bank", help="start the mock bank server")
    bank.add_argument("--host", default="127.0.0.1", help="bind host (default: 127.0.0.1)")
    bank.add_argument("--port", type=int, default=8000, help="bind port (default: 8000)")
    bank.set_defaults(func=cmd_bank)
    commands.add_parser(
        "smoke-test", help="one bot and one run per agent mode on a throwaway bank, with a table"
    ).set_defaults(func=cmd_smoke_test)
    commands.add_parser(
        "service", help="start the KYA scorer (POST /score, POST /observe): [--port 8001]"
    ).set_defaults(func=cmd_service, passes_through=True)
    commands.add_parser(
        "attacker-site", help="start the attacker site: [--port 8100] [--public-url URL]"
    ).set_defaults(func=cmd_attacker_site, passes_through=True)

    for name, step in NOT_BUILT_YET.items():
        commands.add_parser(name, help=f"(built in PLAN step {step})").set_defaults(
            func=not_built(name, step)
        )

    # Anything kya.py doesn't know (files, -k, --base...) goes to the tool underneath,
    # but only for commands that wrap another tool. Elsewhere, an unknown option is a typo.
    args, passthrough = parser.parse_known_args()
    if passthrough and not getattr(args, "passes_through", False):
        parser.error(f"unrecognized arguments: {' '.join(passthrough)}")
    args.passthrough = passthrough
    if args.command not in NO_ENV_FILE:
        load_env_file()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
