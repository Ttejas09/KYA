# Toy example (not our code): a closed schema for one keystroke, checked with jsonschema.
# Our real keystroke schema is in contracts/event.extended.schema.json; this keeps only the idea.
from jsonschema import Draft202012Validator

keystroke = {
    "type": "object",
    "additionalProperties": False,  # closed: any field not listed below is an error
    "required": ["dwell_ms"],
    "properties": {
        "dwell_ms": {"type": "number", "minimum": 0},
        "flight_ms": {"type": ["number", "null"], "minimum": 0},
    },
}
check = Draft202012Validator(keystroke)

for event in ({"dwell_ms": 92, "flight_ms": 140}, {"dwell_ms": 92, "key": "a"}, {"flight_ms": 1}):
    problems = [error.message for error in check.iter_errors(event)]
    print(event, "->", problems or "valid")
