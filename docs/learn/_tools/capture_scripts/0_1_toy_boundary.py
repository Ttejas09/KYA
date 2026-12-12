# Toy example (not our code): read a file's imports without running it, then check one rule.
# Our real test is tests/test_import_boundaries.py; this toy keeps only the idea.
import ast

files = {  # two made-up files, held as text: nothing is imported or run
    "engine/example.py": "import json\nfrom common import contracts\nfrom bank.app import routes\n",
    "bank/example.py": "from common.identifiers import normalise_payee_id\n",
}
allowed = {"engine": {"common"}, "bank": {"common"}}  # area -> the areas it may import
areas = {"engine", "bank", "common"}

for path, source in files.items():
    area = path.split("/")[0]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            top = node.module.split(".")[0]
        elif isinstance(node, ast.Import):
            top = node.names[0].name.split(".")[0]
        else:
            continue
        if top in areas and top != area and top not in allowed[area]:
            print(f"{path}:{node.lineno} imports '{top}'  <- forbidden")
print("checked", len(files), "files")
