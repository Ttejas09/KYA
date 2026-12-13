# Toy example (not our code): a three-field event schema, checked with the jsonschema library.
# The books' own script. Our real schemas are contracts/event.base.schema.json and friends.
from jsonschema import Draft202012Validator

schema = {
    "type": "object",
    "required": ["session_id", "timestamp_ms", "event_type"],
    "additionalProperties": False,  # a field the contract doesn't name is an error
    "properties": {
        "session_id": {"type": "string"},
        "timestamp_ms": {"type": "integer", "minimum": 0},
        "event_type": {"enum": ["page_view", "click", "transaction"]},
    },
}
check = Draft202012Validator(schema)

good = {"session_id": "G-0001", "timestamp_ms": 1793626500000, "event_type": "page_view"}
bad = {"session_id": "G-0001", "timestamp_ms": -5, "event_type": "swipe", "key": "a"}

for name, event in [("good", good), ("bad", bad)]:
    problems = sorted(error.message for error in check.iter_errors(event))
    print(f"{name}: {len(problems)} problems")
    for problem in problems:
        print("  -", problem)
