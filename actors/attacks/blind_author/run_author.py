"""Launch the blind attack author: a separate, locked Claude Code session.

Why this exists: the defence's builder (and the AI helping them) must never shape
the attacks. So the author runs as its own process that can see only
its own folder, with a fixed one-line prompt, and this script reports back only
metadata (tools, servers, turns, refused calls, file paths), never the text the
author wrote. The full stream goes to the runs folder, which the defence's own
sessions are not allowed to read (.claude/settings.json at the repo root).

Usage:
  python kya.py attacks author <label> <max_turns> "<fixed prompt>" [--show-result]
The author's folder is KYA_REDTEAM_DIR (default C:\\kya-redteam), the runs folder
KYA_REDTEAM_RUNS (default C:\\kya-redteam-runs), and the CLI KYA_CLAUDE_EXE or
the `claude` on PATH.
--show-result prints the author's final reply; use it only for the lock test,
whose reply holds nothing but canary text.
"""

import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

from actors.attacks.blind_author import author_dir, runs_dir

# Only plain Windows variables pass through. Everything that ties a child to the
# session that launched it (messaging socket and token, child-session notes,
# session id, IDE ports, API keys) is dropped, so the author is a stranger.
KEEP_ENV = {
    "ALLUSERSPROFILE",
    "APPDATA",
    "COMMONPROGRAMFILES",
    "COMMONPROGRAMFILES(X86)",
    "COMMONPROGRAMW6432",
    "COMPUTERNAME",
    "COMSPEC",
    "HOMEDRIVE",
    "HOMEPATH",
    "LOCALAPPDATA",
    "NUMBER_OF_PROCESSORS",
    "OS",
    "PATH",
    "PATHEXT",
    "PROCESSOR_ARCHITECTURE",
    "PROCESSOR_IDENTIFIER",
    "PROCESSOR_LEVEL",
    "PROCESSOR_REVISION",
    "PROGRAMDATA",
    "PROGRAMFILES",
    "PROGRAMFILES(X86)",
    "PROGRAMW6432",
    "PUBLIC",
    "SYSTEMDRIVE",
    "SYSTEMROOT",
    "TEMP",
    "TMP",
    "USERDOMAIN",
    "USERNAME",
    "USERPROFILE",
    "WINDIR",
}

# Path-like keys are safe to show; every other tool input (file contents,
# replacement text, search patterns) could carry attack text and is never shown.
PATH_KEYS = ("file_path", "path", "notebook_path")
AUTHOR_TOOLS = {"Read", "Write", "Edit", "Glob", "Grep"}


def clean_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV}
    env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
    return env


def claude_exe() -> str:
    found = os.environ.get("KYA_CLAUDE_EXE") or shutil.which("claude")
    if not found:
        sys.exit("Claude Code CLI not found: set KYA_CLAUDE_EXE or put claude on PATH")
    return found


def command(prompt: str, max_turns: int, exe: str = "claude") -> list[str]:
    return [
        exe,
        "-p",
        prompt,
        "--tools",
        "Read,Write,Edit,Glob,Grep",
        "--permission-mode",
        "dontAsk",
        "--allowedTools",
        "Edit(/**)",
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--output-format",
        "stream-json",
        "--verbose",
        "--model",
        "opus",
        "--max-turns",
        str(max_turns),
        "--disallowedTools",
        "Bash",
        "PowerShell",
        "WebFetch",
        "WebSearch",
        "Agent",
        "mcp__*",
    ]


def safe_paths(tool_input: dict) -> dict:
    return {k: tool_input[k] for k in PATH_KEYS if k in tool_input}


def report(log_path: Path, show_result: bool) -> None:
    tool_uses: Counter[str] = Counter()
    write_paths: dict[str, str] = {}  # tool_use_id -> path, for Write and Edit
    failed: set[str] = set()  # tool_use_ids whose result was an error (incl. denials)
    outside: list[tuple[str, str]] = []  # (tool_use_id, name) for tools beyond the five
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind, sub = msg.get("type"), msg.get("subtype")
        if kind == "system" and sub == "init":
            print("INIT cwd:", msg.get("cwd"))
            print(
                "INIT model:",
                msg.get("model"),
                "| permissionMode:",
                msg.get("permissionMode"),
                "| apiKeySource:",
                msg.get("apiKeySource"),
            )
            print("INIT tools:", msg.get("tools"))
            print("INIT mcp_servers:", msg.get("mcp_servers"))
            for key in ("slash_commands", "agents", "skills", "plugins", "memory_paths"):
                if key in msg:
                    print(f"INIT {key}:", msg.get(key))
            print("INIT keys:", sorted(msg.keys()))
        elif kind == "assistant":
            for block in (msg.get("message") or {}).get("content") or []:
                if block.get("type") == "tool_use":
                    tool_uses[block.get("name")] += 1
                    if block.get("name") not in AUTHOR_TOOLS:
                        outside.append((str(block.get("id")), str(block.get("name"))))
                    if block.get("name") in ("Write", "Edit"):
                        path = safe_paths(block.get("input") or {}).get("file_path")
                        write_paths[str(block.get("id"))] = str(path)
        elif kind == "user":
            # Only the error flag is read from a tool result, never its content.
            content = (msg.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    if block.get("is_error"):
                        failed.add(str(block.get("tool_use_id")))
        elif kind == "result":
            print(
                "RESULT subtype:",
                sub,
                "| is_error:",
                msg.get("is_error"),
                "| turns:",
                msg.get("num_turns"),
                "| seconds:",
                round((msg.get("duration_ms") or 0) / 1000),
            )
            for denial in msg.get("permission_denials") or []:
                print(
                    "DENIED:", denial.get("tool_name"), safe_paths(denial.get("tool_input") or {})
                )
            text = str(msg.get("result") or "")
            if show_result:
                print("RESULT TEXT:", text)
            else:
                # The author is told to reply DONE; anything else is shown only by its size.
                print("RESULT IS DONE:", text.strip() == "DONE", "| length:", len(text))
    print("TOOL USES:", dict(tool_uses))
    # A call to a tool the author was never given must have failed; say so plainly.
    for tid, name in outside:
        print("CALL OUTSIDE THE FIVE TOOLS:", name, "| failed:", tid in failed)
    written = sorted({p for tid, p in write_paths.items() if tid not in failed})
    print("WRITE/EDIT CALLS THAT FAILED:", sum(tid in failed for tid in write_paths))
    print("FILES WRITTEN OR EDITED:", len(written))
    for path in written:
        print("  ", path)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 3:
        sys.exit(__doc__)
    label, max_turns, prompt = argv[0], int(argv[1]), argv[2]
    show_result = "--show-result" in argv[3:]
    runs = runs_dir()
    runs.mkdir(exist_ok=True)
    log_path = runs / f"{label}.jsonl"
    err_path = runs / f"{label}.stderr.txt"
    with log_path.open("w", encoding="utf-8") as out, err_path.open("w", encoding="utf-8") as err:
        proc = subprocess.run(
            command(prompt, max_turns, claude_exe()),
            cwd=author_dir(),
            env=clean_env(),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
        )
    print("EXIT CODE:", proc.returncode)
    # Stderr carries only the CLI's own start-up and flag errors (the author's
    # words go to stdout), so it is safe to show for debugging.
    print("STDERR:", err_path.read_text(encoding="utf-8", errors="replace")[:2000] or "(empty)")
    report(log_path, show_result)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
