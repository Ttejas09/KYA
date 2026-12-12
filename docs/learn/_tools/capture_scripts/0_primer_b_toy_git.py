# Toy example (not our code): a throwaway repository with a main line, one step branch and a
# merge, then the history git draws for it. The books' own script: it works only in a temporary
# folder that it deletes, ignores your own git settings, and fixes every date and author, so it
# prints the same commit ids on every run.
import os
import subprocess
import tempfile
from pathlib import Path


def git(*args):
    return subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True).stdout


with tempfile.TemporaryDirectory() as repo:
    empty = Path(repo, "no-settings")
    empty.write_text("")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1"}
    env |= {"GIT_AUTHOR_NAME": "Learner", "GIT_AUTHOR_EMAIL": "learner@localhost"}
    env |= {"GIT_COMMITTER_NAME": "Learner", "GIT_COMMITTER_EMAIL": "learner@localhost"}

    def commit(file, message, when):
        Path(repo, file).write_text(message + "\n")
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"2026-12-09T{when}+05:30"
        git("add", file)
        git("commit", "-q", "-m", message)

    git("init", "-q", "-b", "main")
    commit("pyproject.toml", "Step 0.1: project settings", "13:00")
    git("switch", "-q", "-c", "step-0.2-events")  # a branch for one step
    commit("schema.json", "Step 0.2: event schema", "14:00")
    commit("test_schema.py", "Step 0.2: its tests", "14:10")
    git("switch", "-q", "main")  # back on main, which moved on meanwhile
    commit("README.md", "Docs on main", "14:20")
    env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = "2026-12-09T14:30+05:30"
    git("merge", "-q", "--no-ff", "-m", "Merge step-0.2-events", "step-0.2-events")
    print(git("log", "--graph", "--oneline", "--no-decorate").decode().rstrip())
