"""Build deterministic, model-bounded coverage from a director's shot breakdown."""
import math
from decimal import Decimal
from pathlib import Path
import json

from jsonschema import Draft202012Validator, ValidationError

from tools.base_tool import BaseTool, ToolResult


ASPECTS = ("subject", "subject_motion", "scene", "spatial_framing", "camera")
# Most demanding first. A transition has its own handoff between adjacent frames.
DIFFICULTY = {
    "transition": "T", "crowd_vfx": "D5", "ensemble_action": "D4",
    "complex_camera": "D3", "simple_motion": "D2", "static_dialogue": "D1",
}
SCHEMA = json.loads((Path(__file__).resolve().parents[3] / "schemas/artifacts/film_shot_list.schema.json").read_text("utf-8"))


def index_by(records, field):
    if not isinstance(records, list):
        raise ValueError(f"Expected list for {field}")
    indexed = {}
    for item in records:
        key = item[field]
        if not isinstance(key, str) or not key.strip() or key in indexed:
            raise ValueError(f"Missing or duplicate {field}")
        indexed[key] = item
    return indexed


def millis(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Expected finite seconds")
    scaled = Decimal(str(value)) * 1000
    if scaled < 0 or scaled != int(scaled):
        raise ValueError("Times must be nonnegative with millisecond precision")
    return int(scaled)


def split_at_cue_edges(total, maximum, spans):
    offset = 0
    while offset < total:
        end = min(offset + maximum, total)
        while any(left < end < right for _, left, right in spans):
            end = min(left for _, left, right in spans if left < end < right)
        if end <= offset:
            raise ValueError("Overlapping dialogue exceeds model limit; revise the coverage or dialogue")
        yield offset, end
        offset = end


def timed_parts(beats, total, maximum, spans):
    """Keep beats and dialogue whole; only cut when the model ceiling requires it."""
    if not isinstance(beats, list) or not beats:
        raise ValueError("A timed take needs at least one beat")
    boundaries = [0]
    for beat in beats:
        start = millis(beat["start_seconds"])
        end = millis(beat["end_seconds"])
        if start != boundaries[-1] or end <= start:
            raise ValueError("Beats must cover the take continuously from zero")
        boundaries.append(end)
    if boundaries[-1] != total:
        raise ValueError("Final beat must end at the planned take duration")
    legal = [edge for edge in boundaries if not any(left < edge < right for _, left, right in spans)]
    offset = 0
    for index, edge in enumerate(legal[1:], start=1):
        if edge - offset > maximum:
            previous = legal[index - 1]
            if previous == offset or edge - previous > maximum:
                raise ValueError("A beat or dialogue exceeds the model limit; replan the take")
            yield offset, previous
            offset = previous
    yield offset, total


def build_shot_list(screenplay, character_bible, breakdown, max_duration_seconds, generation_profile=None):
    maximum = millis(max_duration_seconds)
    if not maximum:
        raise ValueError("Model duration limit must be positive")
    if generation_profile is not None:
        Draft202012Validator(SCHEMA["$defs"]["profile"]).validate(generation_profile)
        allowed = generation_profile["allowed_durations_seconds"]
        if any(type(value) is not int for value in allowed) or max(allowed) * 1000 != maximum:
            raise ValueError("Verified profile durations must be integers and match the model ceiling")
    scenes = index_by(screenplay["scenes"], "scene_id")
    characters = index_by(character_bible["characters"], "character_id")
    index_by(breakdown, "shot_id")
    shots = []
    included = set()
    assigned_cues = set()
    for draft in breakdown:
        scene = scenes[draft["scene_id"]]
        cues = index_by(scene["dialogue"], "dialogue_id")
        features = draft["features"]
        if not isinstance(features, list) or not features or any(key not in DIFFICULTY for key in features):
            raise ValueError("Unknown or missing shot feature")
        difficulty = next(rank for feature, rank in DIFFICULTY.items() if feature in features)
        cast = draft["character_ids"]
        if not isinstance(cast, list) or len(set(cast)) != len(cast):
            raise ValueError("Expected unique character IDs")
        refs = draft.get("reference_paths", [])
        if not isinstance(refs, list):
            raise ValueError("Expected a list of reference paths")
        refs = refs.copy()
        for character_id in cast:
            person = characters[character_id]
            if person["approved"] is not True or not person["references"]:
                raise ValueError(f"Missing approved identity references for {character_id}")
            refs.extend(ref["path"] for ref in person["references"])
        total = millis(draft["duration_seconds"])
        if not total:
            raise ValueError("Shot duration must be positive")
        spans = []
        for cue_id, placement in index_by(draft.get("dialogue", []), "dialogue_id").items():
            if cue_id in assigned_cues:
                raise ValueError(f"Duplicate owning shot for {cue_id}")
            assigned_cues.add(cue_id)
            cue = cues[cue_id]
            if cue["delivery"] == "on_screen" and cue["character_id"] not in cast:
                raise ValueError(f"On-screen speaker missing from cast for {cue_id}")
            start, end = millis(placement["start_seconds"]), millis(placement["end_seconds"])
            if not 0 <= start < end <= total:
                raise ValueError(f"Dialogue window outside shot for {cue_id}")
            spans.append((cue_id, start, end))
        aspects = {key: draft["aspects"][key] for key in ASPECTS}
        if "beats" in draft:
            if generation_profile is None:
                raise ValueError("Timed beats require a verified generation_profile")
            parts = timed_parts(draft["beats"], total, maximum, spans)
        else:
            parts = split_at_cue_edges(total, maximum, spans)
        for part, (offset, end) in enumerate(parts, 1):
            shot_id = draft["shot_id"] if part == 1 else f"{draft['shot_id']}.p{part}"
            if shot_id in included:
                raise ValueError(f"Split shot ID collision: {shot_id}")
            included.add(shot_id)
            windows = []
            for cue_id, left, right in spans:
                a, b = max(left, offset), min(right, end)
                if a < b:
                    windows.append({"dialogue_id": cue_id, "start_seconds": (a-offset)/1000,
                                    "end_seconds": (b-offset)/1000, "cue_start_seconds": (a-left)/1000,
                                    "cue_end_seconds": (b-left)/1000})
            shots.append({"scene_id": scene["scene_id"], "shot_id": shot_id,
                          "source_shot_id": draft["shot_id"], "duration_seconds": (end-offset)/1000,
                          "character_ids": cast, "dialogue_ids": [w["dialogue_id"] for w in windows],
                          "dialogue_windows": windows, "difficulty": difficulty,
                          "axis": draft["axis"], "aspects": aspects,
                          "identity_versions": {key: characters[key]["identity_version"] for key in cast},
                          "location_id": draft["location_id"], "look_id": draft["look_id"],
                          "storyboard": {"prompt": ". ".join(aspects.values()), "reference_paths": list(dict.fromkeys(refs))}})
            if generation_profile is not None:
                shots[-1]["generation_profile"] = generation_profile
            if "beats" in draft:
                shots[-1]["beats"] = [
                    {**beat, "start_seconds": (millis(beat["start_seconds"]) - offset) / 1000,
                     "end_seconds": (millis(beat["end_seconds"]) - offset) / 1000}
                    for beat in draft["beats"] if offset <= millis(beat["start_seconds"]) < end
                ]
    if {shot["scene_id"] for shot in shots} != set(scenes):
        raise ValueError("Missing coverage for a scene in the selected sequence")
    expected_cues = [cue["dialogue_id"] for scene in scenes.values() for cue in scene["dialogue"]]
    if len(expected_cues) != len(assigned_cues) or set(expected_cues) != assigned_cues:
        raise ValueError("Each screenplay cue needs one owning shot in the sequence")
    artifact = {"version": "1.0", "model_max_duration_seconds": max_duration_seconds, "shots": shots}
    Draft202012Validator(SCHEMA).validate(artifact)
    return artifact


class FilmShotList(BaseTool):
    name = "film_shot_list"
    capability = "shot_planning"
    capabilities = ["shot_planning"]
    input_schema = {"type": "object", "required": ["screenplay", "character_bible", "breakdown", "max_duration_seconds"],
                    "properties": {"screenplay": {"type": "object"}, "character_bible": {"type": "object"},
                                   "breakdown": {"type": "array"}, "max_duration_seconds": {"type": "number", "exclusiveMinimum": 0},
                                   "generation_profile": SCHEMA["$defs"]["profile"]}}
    output_schema = SCHEMA

    def execute(self, inputs):
        try:
            artifact = build_shot_list(**{name: inputs[name] for name in self.input_schema["required"]},
                                       generation_profile=inputs.get("generation_profile"))
            return ToolResult(success=True, data=artifact)
        except (KeyError, TypeError, ValueError, ValidationError) as exc:
            return ToolResult(success=False, error=f"Invalid shot breakdown: {exc}")
