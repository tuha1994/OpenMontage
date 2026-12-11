import json
from pathlib import Path

import jsonschema
import pytest

from tools.fork.screenplay.fountain_parser import changed_scene_ids, fountain_lint, parse_fountain, to_fountain
from tools.tool_registry import ToolRegistry

FIXTURES = Path(__file__).parent / "fixtures"
SCHEMAS = Path(__file__).resolve().parents[3] / "schemas" / "artifacts"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["film_pitch", "film_beats", "film_screenplay"])
def test_artifacts(name):
    schema = read_json(SCHEMAS / f"{name}.schema.json")
    jsonschema.validate(read_json(FIXTURES / f"{name}.valid.json"), schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(read_json(FIXTURES / f"{name}.invalid.json"), schema)


def test_roundtrip_and_scene_diff():
    source = (FIXTURES / "station.fountain").read_text(encoding="utf-8")
    film = parse_fountain(source)
    jsonschema.validate(film, read_json(SCHEMAS / "film_screenplay.schema.json"))
    assert parse_fountain(to_fountain(film)) == film
    first, second = film["scenes"]
    assert first["character_ids"] == ["linh", "bao", "caller"]
    assert [d["delivery"] for d in first["dialogue"]] == ["on_screen", "vo"]
    assert first["dialogue"][1]["dual"]
    assert second["dialogue"][0]["delivery"] == "os"
    edited = parse_fountain(source.replace("Ai đó?", "Có ai đó không?"))
    assert changed_scene_ids(film, edited) == ["12"]
    assert first["dialogue"][0]["dialogue_id"] == edited["scenes"][0]["dialogue"][0]["dialogue_id"]
    assert changed_scene_ids(film, {"scenes": [first]}) == ["14"]


@pytest.mark.parametrize(("source", "error"), [
    (".NỘI. GA - ĐÊM", "number"),
    (".NỘI. GA #1#\n= Hook\n.NGOẠI. GA #1#", "Duplicate scene"),
    (".NỘI. GA #1#", "synopsis"),
    (".NỘI. GA #1#\n= Hook\n[[scene: 2]]", "Unknown linked scene"),
    (".NỘI. GA #1#\n= Hook\nCẬN CẢNH: bàn tay", "camera"),
    (".NỘI. GA #1#\n= Hook\n@LINH", "Missing dialogue"),
])
def test_lint(source, error):
    assert error in fountain_lint(source)[0]


def test_registry_tool_reports_delta():
    registry = ToolRegistry()
    registry.discover("tools.fork.screenplay")
    tool = registry.get("fountain_to_screenplay")
    assert tool.get_info()["name"] == "fountain_to_screenplay"
    source = (FIXTURES / "station.fountain").read_text(encoding="utf-8")
    result = tool.execute({"fountain": source, "previous_fountain": source.replace("Em thấy rồi.", "Đi thôi.")})
    assert result.success and result.data["changed_scene_ids"] == ["14"]
    assert result.data["changed_dialogue_ids"] == ["14-bao-1"]
    assert not tool.execute({"fountain": "bad source"}).success


def test_acting_directions_excluded_from_spoken_track():
    film = parse_fountain(".INT. STATION #4#\n= Who is calling?\n@LINH\nHello?\n(pauses)\nWho's there?")
    cue = film["scenes"][0]["dialogue"][0]
    assert cue["text"].splitlines() == ["Hello?", "Who's there?"]
    assert cue["inline_directions"] == [{"before_line": 1, "direction": "pauses"}]
    jsonschema.validate(film, read_json(SCHEMAS / "film_screenplay.schema.json"))
    assert parse_fountain(to_fountain(film)) == film
