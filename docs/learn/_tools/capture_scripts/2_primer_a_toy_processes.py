# Toy example (not our code): one program starts others, waits for each, and reads its result.
# The books' own script (Book 2, primer "Processes and orchestration"). Nothing is written.
import json
import subprocess
import sys

# Each child is a whole new Python process. It does its job and prints its result as JSON.
GOOD_CHILD = 'import json; print(json.dumps({"completed": True, "visits": 3}))'
STUCK_CHILD = "import time; time.sleep(30)"  # never finishes in time


def run_child(code: str, timeout_s: float) -> tuple[int | None, dict]:
    """Start a child, wait for it at most timeout_s, and read what it printed."""
    child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    try:
        printed, _ = child.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        child.kill()  # stop it, or it would keep running after we have moved on
        child.wait()
        return None, {}
    return child.returncode, json.loads(printed)


for label, code in (("good child", GOOD_CHILD), ("stuck child", STUCK_CHILD)):
    exit_code, result = run_child(code, timeout_s=2.0)
    print(f"{label:12} exit code {exit_code}  result {result}")
