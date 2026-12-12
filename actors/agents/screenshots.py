"""Screenshot mode: Midscene.js with Qwen3-VL, the held-out framework (test split only, p.26).

How it works: a small Node script (node/screenshots.mjs) runs Midscene against the run's
Chromium through the mimicry relay; Midscene sends each screenshot to Ollama's OpenAI-compatible
endpoint on this laptop. We pass the model and the task, wait, and read its one JSON line.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
from pathlib import Path

from actors.agents.models import OLLAMA_HOST

SCRIPT = Path(__file__).parent / "node" / "screenshots.mjs"
TIME_LIMIT_S = 40 * 60  # inside the orchestrator's 45 minutes per agent run


def midscene_env(model: str, workdir: Path) -> dict[str, str]:
    return {
        **os.environ,
        "MIDSCENE_MODEL_BASE_URL": f"{OLLAMA_HOST}/v1",
        "MIDSCENE_MODEL_API_KEY": "ollama",  # Ollama ignores it; the client insists on one
        "MIDSCENE_MODEL_NAME": model,
        "MIDSCENE_MODEL_FAMILY": "qwen3-vl",
        # Qwen3 thinking off (PLAN 2.4). Ollama's OpenAI endpoint takes it only as "think" in the
        # body; without it the answer is left empty and Midscene reads the thinking instead.
        # This only shortens the thinking of Ollama's plain qwen3-vl tags (Qwen's Thinking
        # release, which always thinks: checked on Ollama 0.40, 2026-12-11). When the thinking
        # uses up the answer, Midscene gets a plan with no action and the run stops. Use the
        # Instruct tag, which has no thinking (`kya.py run --screenshot-model qwen3-vl:4b-instruct`;
        # decisions/orchestrator.md §8).
        "MIDSCENE_MODEL_REASONING_ENABLED": "false",
        "MIDSCENE_MODEL_EXTRA_BODY_JSON": json.dumps({"think": False}),
        "MIDSCENE_RUN_DIR": str(workdir),  # its logs and cache stay out of the repo
        "MIDSCENE_REPORT_QUIET": "true",
    }


async def run(
    task: str,
    followup: str | None,
    model: str,
    cdp_url: str,
    bank_url: str,
    operator: str = "",
) -> bool:
    del operator  # a local vision model: the Claude operator line was never part of this mode
    if not (SCRIPT.parent / "node_modules" / "@midscene").is_dir():
        raise SystemExit("Midscene is missing: run  python kya.py setup")
    workdir = Path(tempfile.mkdtemp(prefix="kya-midscene-"))
    try:
        task_file = workdir / "task.json"
        task_file.write_text(json.dumps({"task": task, "followup": followup}), "utf-8")
        process = await asyncio.create_subprocess_exec(
            shutil.which("node") or "node",
            str(SCRIPT),
            cdp_url,
            bank_url,
            str(task_file),
            cwd=workdir,
            env=midscene_env(model, workdir),
            stdout=asyncio.subprocess.PIPE,
        )
        printed, _ = await asyncio.wait_for(process.communicate(), TIME_LIMIT_S)
        lines = [line for line in printed.decode("utf-8", "replace").splitlines() if line.strip()]
        return bool(lines and json.loads(lines[-1]).get("completed"))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
