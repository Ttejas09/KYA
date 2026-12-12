# Toy example (not our code): find relative links in a Markdown page and report the broken ones.
# The books' own script. It reads nothing from disk: the "files" are a set of names.
import re

files = {"assumptions.md", "exposure-values.md", "fraud-prevalence.md"}
page = """A7 is justified in [exposure](exposure-values.md).
A8 is justified in [prevalence](fraud-prevalence.md).
A note points at [an old page](old-notes.md), renamed since.
The brief is [online](https://example.org/brief)."""

for target in re.findall(r"\]\(([^)]+)\)", page):
    if target.startswith("http"):
        continue  # outside links are not checked
    print(f"{target:<22}", "ok" if target in files else "BROKEN: no such file")
