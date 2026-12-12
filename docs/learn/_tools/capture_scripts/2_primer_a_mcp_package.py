"""The MCP package our accessibility-tree agents use, as installed in the project's environment.

The books' own script, read-only (Book 2, primer "MCP"). It prints the installed package's own
name, version and one-line summary from its metadata, and the browser tools our loop offers the
model (TOOLS in actors/agents/accessibility.py). No agent, model or browser runs.
"""

import sys
from importlib.metadata import metadata

sys.stdout.reconfigure(encoding="utf-8")
about = metadata("mcp")
print(f"{about['Name']} {about['Version']}: {about['Summary']}")

# accessibility.py imports the MCP SDK and the ollama client at the top; reading TOOLS needs both.
from actors.agents.accessibility import TOOLS  # noqa: E402

print(f"{len(TOOLS)} tools offered to the model:")
for name in sorted(TOOLS):
    print(f"  {name}")
