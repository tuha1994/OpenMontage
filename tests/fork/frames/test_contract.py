import json
from pathlib import Path

from jsonschema import validate, ValidationError
import pytest


def test_artifact_and_registry():
    from tools.tool_registry import registry
    registry.discover()
    tool = registry.get("film_keyframes")
    assert tool.get_info()["name"] == tool.name
    here = Path(__file__).resolve().parent
    schema = json.loads((here.parents[2]/"schemas/artifacts/film_keyframes.schema.json").read_text())
    validate(json.loads((here/"fixtures/valid.json").read_text()), schema)
    with pytest.raises(ValidationError):
        validate(json.loads((here/"fixtures/invalid.json").read_text()), schema)
