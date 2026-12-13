import hashlib
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError

from tools.fork.continuity.identity import SCHEMAS, check_cast, shot_continuity


def fixture(kind, state="valid"):
    path = Path(__file__).parent / "fixtures" / f"{kind}.{state}.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("kind", ["character", "world", "look"])
def test_artifact_fixtures(kind):
    schema = json.loads((SCHEMAS / f"film_{kind}_bible.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    validator.validate(fixture(kind))
    with pytest.raises(ValidationError):
        validator.validate(fixture(kind, "invalid"))


def test_draft_cast_covers_silent_and_speaking_roles():
    cast = fixture("character")
    cast["characters"][0].update(approved=False, references=[])
    scene = {"scene_id": "12", "character_ids": ["linh"], "dialogue": []}
    assert "linh" in check_cast({"scenes": [scene]}, cast)
    scene["dialogue"].append({"character_id": "guest"})
    with pytest.raises(ValueError, match="guest"):
        check_cast({"scenes": [scene]}, cast)
    cast["characters"].append(cast["characters"][0])
    with pytest.raises(ValueError, match="Duplicate"):
        check_cast({"scenes": [scene]}, cast)


def test_reference_set_requires_approval_and_immutable_content(tmp_path):
    cast = fixture("character")
    character = cast["characters"][0]
    ref = character["references"][0]
    source = tmp_path / ref["path"]
    source.parent.mkdir()
    source.write_bytes(b"approved-reference")
    ref["sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    shot = dict(character_ids=["linh"], identity_versions={"linh": "v1"},
                location_id="kitchen", look_id="dawn")

    def resolve():
        return shot_continuity(shot, cast, fixture("world"), fixture("look"), tmp_path)

    result = resolve()
    assert result["references"] == {"linh": ["refs/linh.png"]}
    assert result["look"]["look_id"] == "dawn"
    source.write_bytes(b"other-take")
    with pytest.raises(ValueError, match="Reference changed"):
        resolve()
    character["approved"] = False
    with pytest.raises(ValueError, match="Unapproved"):
        resolve()
    character.update(approved=True, identity_version="v2")
    with pytest.raises(ValueError, match="stale"):
        resolve()
    shot["identity_versions"]["linh"] = "v2"
    ref["path"] = "../other-project.png"
    with pytest.raises(ValueError):
        resolve()
    character["references"] = []
    with pytest.raises(ValidationError):
        resolve()
