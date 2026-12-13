import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError

from tools.fork.shotlist.planner import SCHEMA, build_shot_list
from tools.tool_registry import registry


def fixture(name):
    return json.loads((Path(__file__).parent / "fixtures" / f"{name}.json").read_text("utf-8"))


def test_registry_and_schema():
    registry.discover()
    tool = registry.get("film_shot_list")
    assert tool.get_info()["name"] == "film_shot_list"
    result = tool.execute(fixture("request"))
    assert result.success, result.error
    assert result.data == fixture("valid")
    Draft202012Validator.check_schema(SCHEMA)
    validator = Draft202012Validator(SCHEMA)
    validator.validate(result.data)
    with pytest.raises(ValidationError):
        validator.validate(fixture("invalid"))


@pytest.mark.parametrize("feature,rank", [
    ("static_dialogue", "D1"), ("simple_motion", "D2"), ("complex_camera", "D3"),
    ("ensemble_action", "D4"), ("crowd_vfx", "D5"), ("transition", "T"),
])
def test_classification(feature, rank):
    request = fixture("request")
    request["breakdown"][0]["features"] = ["static_dialogue", feature]
    assert build_shot_list(**request)["shots"][0]["difficulty"] == rank


def test_splits_respect_whole_cues_and_ceiling():
    request = fixture("request")
    draft = request["breakdown"][0]
    draft.update(duration_seconds=12.5)
    draft["dialogue"][0].update(start_seconds=4, end_seconds=7.5)
    shots = build_shot_list(**request)["shots"]
    assert [s["shot_id"] for s in shots] == ["12-A", "12-A.p2", "12-A.p3"]
    assert [s["duration_seconds"] for s in shots] == [4, 5, 3.5]
    assert [s["dialogue_ids"] for s in shots] == [[], ["12-L1"], []]
    assert shots[1]["dialogue_windows"][0]["start_seconds"] == 0
    assert shots[1]["dialogue_windows"][0]["end_seconds"] == 3.5


@pytest.mark.parametrize("fault", ["unknown_character", "unapproved", "overlong", "missing_cue",
                                   "duplicate_shot", "id_collision", "missing_speaker", "zero_limit"])
def test_invalid_breakdown_rejected(fault):
    request = fixture("request")
    draft = request["breakdown"][0]
    if fault == "unknown_character":
        draft["character_ids"] = ["unknown"]
    elif fault == "unapproved":
        request["character_bible"]["characters"][0]["approved"] = False
    elif fault == "overlong":
        request["max_duration_seconds"] = 1
    elif fault == "missing_cue":
        draft["dialogue"] = []
    elif fault == "duplicate_shot":
        request["breakdown"].append(draft.copy())
    elif fault == "id_collision":
        draft["duration_seconds"] = 9
        request["breakdown"].append(dict(draft, shot_id="12-A.p2", dialogue=[]))
    elif fault == "missing_speaker":
        draft["character_ids"] = []
    elif fault == "zero_limit":
        request["max_duration_seconds"] = 0
    registry.discover()
    assert not registry.get("film_shot_list").execute(request).success


def test_narration_without_visible_speaker():
    request = fixture("request")
    request["screenplay"]["scenes"][0]["dialogue"][0]["delivery"] = "vo"
    request["breakdown"][0]["character_ids"] = []
    shot = build_shot_list(**request)["shots"][0]
    assert shot["character_ids"] == []
    assert shot["dialogue_ids"] == ["12-L1"]


def timed_request(edges, allowed):
    request = fixture("request")
    draft = request["breakdown"][0]
    request.update(max_duration_seconds=max(allowed), generation_profile={
        "model": "fixture", "backend": "cli", "mode": "m2v", "allowed_durations_seconds": allowed})
    draft.update(duration_seconds=edges[-1], beats=[
        {"start_seconds": left, "end_seconds": right, "action": f"Action {index}", "camera": "Hold"}
        for index, (left, right) in enumerate(zip(edges, edges[1:]))])
    return request


def test_timed_tool_preserves_four_beats_in_one_take():
    registry.discover()
    request = timed_request([0, 4, 6, 10, 12], [4, 8, 12, 15])
    result = registry.get("film_shot_list").execute(request)
    assert result.success, result.error
    shot, = result.data["shots"]
    assert shot["duration_seconds"] == 12
    assert shot["beats"] == request["breakdown"][0]["beats"]
    assert shot["generation_profile"] == request["generation_profile"]


def test_split_on_beat_that_keeps_full_cue_and_localizes_part():
    request = timed_request([0, 4, 9, 12, 16, 20], [4, 12, 15])
    request["breakdown"][0]["dialogue"][0].update(start_seconds=10, end_seconds=14)
    shots = build_shot_list(**request)["shots"]
    assert [shot["duration_seconds"] for shot in shots] == [9, 11]
    assert [b["end_seconds"] for b in shots[1]["beats"]] == [3, 7, 11]
    assert shots[1]["dialogue_windows"][0]["start_seconds"] == 1
    request.update(max_duration_seconds=30)
    request["generation_profile"]["allowed_durations_seconds"].append(30)
    assert len(build_shot_list(**request)["shots"]) == 1


@pytest.mark.parametrize("fault", ["gap", "overlap", "short", "long_beat", "stranded_cue",
                                   "no_profile", "cap", "bad_profile", "empty_beats"])
def test_malformed_or_unsplittable_timed_draft(fault):
    request = timed_request([0, 8, 16], [4, 8, 15])
    draft = request["breakdown"][0]
    if fault == "gap":
        draft["beats"][1]["start_seconds"] = 9
    elif fault == "overlap":
        draft["beats"][1]["start_seconds"] = 7
    elif fault == "short":
        draft["beats"][1]["end_seconds"] = 15
    elif fault == "long_beat":
        draft["beats"] = [dict(draft["beats"][0], end_seconds=16)]
    elif fault == "stranded_cue":
        draft["dialogue"][0].update(start_seconds=7, end_seconds=9)
    elif fault == "no_profile":
        del request["generation_profile"]
    elif fault == "cap":
        request["max_duration_seconds"] = 30
    elif fault == "bad_profile":
        request["generation_profile"]["allowed_durations_seconds"].append(0)
    elif fault == "empty_beats":
        draft["beats"] = []
    with pytest.raises((ValueError, ValidationError)):
        build_shot_list(**request)
