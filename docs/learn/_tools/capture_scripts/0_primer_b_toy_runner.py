# Toy example (not our code): a two-command task runner, the idea behind kya.py. Each command
# prints what it is about to run, then runs it with the same Python that runs this file.
import argparse
import subprocess
import sys


def version(_args):
    print("  > python --version", flush=True)
    return subprocess.call([sys.executable, "--version"])


def hello(_args):
    print("  > (no tool: this one only prints)")
    return 0


parser = argparse.ArgumentParser(prog="python toy_runner.py", description="A toy task runner.")
commands = parser.add_subparsers(dest="command", required=True)
commands.add_parser("version", help="show which Python runs the tools").set_defaults(func=version)
commands.add_parser("hello", help="say hello").set_defaults(func=hello)
args = parser.parse_args()
sys.exit(args.func(args))
