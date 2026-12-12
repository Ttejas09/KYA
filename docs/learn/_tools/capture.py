"""Record the terminal output the books show: only safe, read-only commands, at the pinned commit.

    .venv\\Scripts\\python.exe docs\\learn\\_tools\\capture.py --list
    .venv\\Scripts\\python.exe docs\\learn\\_tools\\capture.py gateway-tests gateway-demo

Each capture is defined in captures.toml and written to docs/learn/_captures/<name>.txt with a
header: the command as the book shows it, the commit, the date and the exit code. build.py
refuses a capture whose commit isn't the pin.

Every command runs in a private copy of the pinned commit, never in the working tree, so the
lead can keep working on main while the books are written. The copy is made with git archive
from an allowlist of paths (PINNED_PATHS) that never names the blind attack folders, the
attacker site or the run folders, so their files are never read or copied. Its .venv is a
junction to the project's own environment. Override the copy's folder with KYA_BOOKS_TREE.

What may run (the books' safe list; everything else is refused before it starts):
  - kya.py test | validate | baseline | registry list | registry check | mandate check |
    mandate issue (with --out in a temporary folder) | world check;
  - our own read-only scripts in capture_scripts/;
  - a private bank for one script: on a port checked free, logging to a new temporary folder,
    in record mode, with the bank's public development salt (never the real one in .env).
    It is stopped by the process id we started, with its children.
Never: plan, run, merge, attacks, human, smoke-test, golden, world write, registry write,
paysim, dataset, train, latency, service, attacker-site, or any agent.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
LEARN = TOOLS.parent
REPO = LEARN.parent.parent
CAPTURES = LEARN / "_captures"
SCRIPTS = TOOLS / "capture_scripts"
VENV_PYTHON = REPO / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

INDIA = dt.timezone(dt.timedelta(hours=5, minutes=30), "IST")  # the books use India time
ALLOWED = {
    ("test",),
    ("validate",),
    ("baseline",),
    ("registry", "list"),
    ("registry", "check"),
    ("mandate", "check"),
    ("mandate", "issue"),
    ("world", "check"),
}
# What the private copy holds: everything a safe command needs, nothing blind. Paths are named,
# never excluded, so a folder this list doesn't name can't slip in.
PINNED_PATHS = [
    "AGENTS.md", "CLAUDE.md", "README.md", ".gitattributes", ".env.example",
    "pyproject.toml", "conftest.py", "kya.py",
    "common", "contracts", "bank", "engine", "service", "jobs", "simulation",
    "evaluation", "training", "tests", "models", "results", "console", "docs",
    "actors/AGENTS.md", "actors/__init__.py", "actors/agents", "actors/bots", "actors/humans",
    "data/DATASET_CARD.md", "data/README.md", "data/splits", "data/state/agent_registry.json",
]  # fmt: skip
NEVER_COPIED = ["actors/attacks", "attacker_site", "data/runs", "data/plans", ".claude", ".env"]

# The bank, in record mode, with nothing from .env that matters: kya.py fills only unset names.
BANK_ENV = {
    "KYA_HASH_SALT": "",  # empty -> the bank's public development salt (bank/app/logger.py:24)
    "KYA_SCORER_URL": "",  # empty -> record mode: every payment allowed, no scorer
    "KYA_BANK_SEED": "",  # empty -> the demo seed, bank/app/seed.json
    "KYA_BANK_CONTROL_TOKEN": "",  # empty -> the control door stays shut
}


def git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(REPO), *args], capture_output=True, text=True, check=True
    ).stdout


def pin() -> str:
    return (TOOLS / "pin.txt").read_text(encoding="utf-8").strip()


def pin_tree() -> Path:
    """The private copy of the pinned commit, made once."""
    folder = Path(
        os.environ.get("KYA_BOOKS_TREE") or Path(tempfile.gettempdir()) / f"kya-books-{pin()[:7]}"
    )
    marker = folder / ".kya-books-pin"
    if marker.exists() and marker.read_text(encoding="utf-8").strip() == pin():
        return folder
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO), "archive", "--format=tar", pin(), "--", *PINNED_PATHS],
        capture_output=True,
        check=True,
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(folder)], input=archive, check=True)
    for path in NEVER_COPIED:  # the allowlist must have kept these out
        if (folder / path).exists():
            shutil.rmtree(folder, ignore_errors=True)
            raise SystemExit(f"the private copy holds {path}: refusing to use it")
    venv = folder / ".venv"
    if os.name == "nt":
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(venv), str(REPO / ".venv")],
            capture_output=True,
            check=True,
        )
    else:
        venv.symlink_to(REPO / ".venv")
    marker.write_text(pin() + "\n", encoding="utf-8")
    return folder


def allowed_kya(argv: list[str]) -> bool:
    words = tuple(argv[:2])
    if not any(words[: len(rule)] == rule for rule in ALLOWED):
        return False
    if words == ("mandate", "issue"):
        out = argv[argv.index("--out") + 1] if "--out" in argv else ""
        return out.startswith("{tmp}")
    return True


def redact(text: str, tmp: str, tree: Path) -> str:
    text = text.replace(tmp, "<temporary folder>")
    for spelling in {str(tree), str(tree.resolve())}:
        text = text.replace(spelling, "<repo>")
    return re.sub(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s]+", "<home>", text, flags=re.I)


BANK_LOCK = CAPTURES / ".bank-start.lock"


def take_bank_lock() -> None:
    """Writers record in parallel: only one bank starts at a time, so two can't pick one port.
    A lock older than 3 minutes is from a capture that died, and is taken over."""
    CAPTURES.mkdir(exist_ok=True)
    for _ in range(600):
        try:
            BANK_LOCK.mkdir()
            return
        except FileExistsError:
            with contextlib.suppress(FileNotFoundError):
                if time.time() - BANK_LOCK.stat().st_mtime > 180:
                    BANK_LOCK.rmdir()
                    continue
            time.sleep(0.5)
    raise SystemExit("another capture held the bank lock for 5 minutes")


def free_port() -> int:
    for port in range(8600, 8700):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise SystemExit("no free port between 8600 and 8699")


def start_bank(port: int, log_dir: str, tree: Path) -> subprocess.Popen[bytes]:
    env = {**os.environ, **BANK_ENV, "KYA_LOG_DIR": log_dir, "PYTHONPATH": str(tree)}
    process = subprocess.Popen(
        [str(VENV_PYTHON), "kya.py", "bank", "--port", str(port)],
        cwd=tree,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )
    import httpx

    for _ in range(120):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/time", timeout=1).status_code == 200:
                return process
        except httpx.HTTPError:
            pass
        if process.poll() is not None:
            raise SystemExit(f"the bank stopped at start-up (exit {process.returncode})")
        time.sleep(0.5)
    stop(process)
    raise SystemExit("the bank didn't answer within 60 s")


def stop(process: subprocess.Popen[bytes]) -> None:
    """Stop exactly the process we started, with its children (uvicorn under kya.py)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        process.terminate()
    process.wait(timeout=30)


def run_capture(name: str, spec: dict[str, object], tree: Path) -> Path:
    tmp = tempfile.mkdtemp(prefix="kya-books-run-")
    bank = None
    try:
        if "kya" in spec:
            argv = [str(a) for a in spec["kya"]]  # type: ignore[union-attr]
            if not allowed_kya(argv):
                raise SystemExit(f"{name}: kya.py {' '.join(argv[:2])} is not on the safe list")
            argv = [a.replace("{tmp}", tmp) for a in argv]
            command = [str(VENV_PYTHON), "kya.py", *argv]
        elif "script" in spec:
            script = (SCRIPTS / str(spec["script"])).resolve()
            if script.parent != SCRIPTS.resolve() or not script.exists():
                raise SystemExit(f"{name}: scripts must live in capture_scripts/")
            command = [str(VENV_PYTHON), str(script), *[str(a) for a in spec.get("args", [])]]  # type: ignore[union-attr]
            if spec.get("bank"):
                take_bank_lock()
                try:
                    port = free_port()
                    logs = str(Path(tmp) / "bank-logs")
                    bank = start_bank(port, logs, tree)
                finally:
                    BANK_LOCK.rmdir()
                command += ["--bank", f"http://127.0.0.1:{port}", "--log-dir", logs]
            if spec.get("shots"):
                # screenshots go into a book's own folder, never anywhere else
                shots = (LEARN / str(spec["shots"])).resolve()
                if not shots.is_relative_to(LEARN.resolve()) or shots.parent.name not in {
                    "book-0",
                    "book-1",
                    "book-2",
                }:
                    raise SystemExit(f"{name}: shots must be book-N/<folder>")
                shots.mkdir(parents=True, exist_ok=True)
                command += ["--shots", str(shots)]
        else:
            raise SystemExit(f"{name}: needs 'kya' or 'script'")
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(tree), "NO_COLOR": "1"}
        done = subprocess.run(
            command, cwd=tree, env=env, capture_output=True, text=True, encoding="utf-8"
        )
        output = redact((done.stdout or "") + (done.stderr or ""), tmp, tree)
    finally:
        if bank is not None:
            stop(bank)
        shutil.rmtree(tmp, ignore_errors=True)
    head = [
        f"# shown: {spec['shown']}",
        f"# commit: {pin()}",
        "# clean: yes (a private copy of the pinned commit, made with git archive)",
        f"# date: {dt.datetime.now(INDIA).isoformat(timespec='seconds')}",
        f"# exit: {done.returncode}",
        "# ---",
    ]
    CAPTURES.mkdir(exist_ok=True)
    out = CAPTURES / f"{name}.txt"
    out.write_text(
        "\n".join(head) + "\n" + output.rstrip("\n") + "\n", encoding="utf-8", newline="\n"
    )
    return out


def load_specs() -> dict[str, dict[str, object]]:
    """captures.toml, then captures/<chapter>.toml: one file per chapter, so writers working
    in parallel never edit the same file. A name may be defined once."""
    specs: dict[str, dict[str, object]] = {}
    files = [TOOLS / "captures.toml", *sorted((TOOLS / "captures").glob("*.toml"))]
    for path in files:
        if not path.exists():
            continue
        for name, spec in tomllib.loads(path.read_text(encoding="utf-8")).items():
            if name in specs:
                raise SystemExit(f"capture {name!r} is defined twice (again in {path.name})")
            specs[name] = spec
    return specs


def main() -> int:
    parser = argparse.ArgumentParser(description="Record safe command output for the books.")
    parser.add_argument("names", nargs="*")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    specs = load_specs()
    if args.list or not args.names:
        for name, spec in specs.items():
            print(f"{name:28} {spec['shown']}")
        return 0
    for name in args.names:
        if name not in specs:
            raise SystemExit(f"unknown capture {name!r} (see --list)")
    tree = pin_tree()
    print(f"running in a private copy of {pin()[:7]}")
    for name in args.names:
        out = run_capture(name, specs[name], tree)
        exit_line = next(
            line
            for line in out.read_text(encoding="utf-8").splitlines()
            if line.startswith("# exit")
        )
        print(f"{name}: {out.relative_to(LEARN)} ({exit_line[2:]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
