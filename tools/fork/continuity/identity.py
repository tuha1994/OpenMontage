"""Validate film bibles and resolve approved identity references for a shot."""
from hashlib import file_digest
import json
from pathlib import Path

from jsonschema import Draft202012Validator


SCHEMAS = Path(__file__).resolve().parents[3] / "schemas" / "artifacts"


def _index(kind, artifact, collection, id_field):
    schema = json.loads((SCHEMAS / f"film_{kind}_bible.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(artifact)
    rows = artifact[collection]
    index = {row[id_field]: row for row in rows}
    if len(index) != len(rows):
        raise ValueError(f"Duplicate {id_field}")
    return index


def check_cast(screenplay, character_bible):
    """Check cast coverage before commissioning any identity images."""
    cast = _index("character", character_bible, "characters", "character_id")
    for scene in screenplay["scenes"]:
        used = set(scene["character_ids"]) | {cue["character_id"] for cue in scene["dialogue"]}
        missing = used.difference(cast)
        if missing:
            raise ValueError(f"Scene {scene['scene_id']} references unknown characters: {sorted(missing)}")
    return cast


def shot_continuity(shot, character_bible, world_bible, look_bible, project_root):
    """Resolve pinned identity versions and verify reference bytes before rendering."""
    cast = _index("character", character_bible, "characters", "character_id")
    locations = _index("world", world_bible, "locations", "location_id")
    looks = _index("look", look_bible, "looks", "look_id")
    root = Path(project_root).resolve()
    pins = shot["identity_versions"]
    if set(pins) != set(shot["character_ids"]):
        raise ValueError("Shot character IDs must match its pinned identity versions")
    refs = {}
    for character_id, version in pins.items():
        character = cast.get(character_id)
        if not character or not character["approved"] or character["identity_version"] != version:
            raise ValueError(f"Unapproved or stale identity for {character_id}")
        refs[character_id] = []
        for reference in character["references"]:
            relative = Path(reference["path"])
            if relative.is_absolute() or relative.drive:
                raise ValueError("Reference must use a project-relative path")
            path = (root / relative).resolve()
            path.relative_to(root)
            with path.open("rb") as stream:
                if file_digest(stream, "sha256").hexdigest() != reference["sha256"]:
                    raise ValueError(f"Reference changed for {character_id}")
            refs[character_id].append(reference["path"])
    return {"references": refs, "location": locations[shot["location_id"]], "look": looks[shot["look_id"]]}
