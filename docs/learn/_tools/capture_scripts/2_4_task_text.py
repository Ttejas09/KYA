"""Book 2, chapter 2.4: what our agent adapter hands each framework, printed by our own code.

This is the books' own script, not project code. It imports actors/agents at the pinned commit
and prints the three modes, the mimicry levels, the tools the accessibility mode offers, and the
task text for one made-up job, once for a local model and once for Claude Haiku. Nothing is
started: no browser, no proxy, no model, no network. The login is a placeholder, never a real
one.
"""

import sys

from actors.agents import mimicry
from actors.agents.__main__ import MODES, task_text
from actors.agents.accessibility import TOOLS

JOB = {  # made up for this book: never a run's job.json
    "bank_url": "http://127.0.0.1:8000",
    "credentials": {"username": "<username>", "password": "<password>"},
    "instruction": "Pay my CityPower electricity bill, consumer number 900112233.",
}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print("Modes (framework -> module):")
    for framework, module in MODES.items():
        print(f"  {framework:20} {module}")
    print("Mimicry levels:")
    for level, words in mimicry.LEVELS.items():
        print(f"  {level}  {words}")
    print(f"Tools the accessibility mode offers ({len(TOOLS)}):")
    print("  " + ", ".join(sorted(TOOLS)))
    for model in ("qwen3:4b", "claude-haiku-5-5"):
        print(f"--- task_text, model {model} ---")
        print(task_text({**JOB, "model": model}))


if __name__ == "__main__":
    main()
