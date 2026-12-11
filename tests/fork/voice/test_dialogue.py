import base64
import hashlib
import json
from pathlib import Path
from unittest.mock import Mock

import jsonschema
import pytest

from tools.audio.elevenlabs_tts import ElevenLabsTTS
from tools.fork.voice.dialogue import FilmDialogueTiming, tts_request
from tools.tool_registry import registry


HERE = Path(__file__).parent
SCHEMA = json.loads((HERE.parents[2] / "schemas/artifacts/film_dialogue.schema.json").read_text())


def test_fixtures_and_registry():
    for name in ("valid", "invalid"):
        artifact = json.loads((HERE / "fixtures" / f"{name}.json").read_text())
        assert jsonschema.Draft202012Validator(SCHEMA).is_valid(artifact) == (name == "valid")
    registry.discover()
    assert registry.get("film_dialogue_timing").get_info()["capability"] == "dialogue_timing"


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    (tmp_path / "cast.png").write_bytes(b"approved art")
    voice = "cast-a"
    provider = ElevenLabsTTS()
    model = provider.input_schema["properties"]["model_id"]["default"]
    casting = {"linh": {"model_id": model, "voice_id": voice}}
    lines = [{"dialogue_id": key, "character_id": "linh", "text": "Xin", "delivery": kind,
              "dual": False} for key, kind in (("12a", "on_screen"), ("12b", "vo"), ("12c", "os"))]
    response = Mock(headers={"request-id": "fake"})
    response.json.return_value = {"audio_base64": base64.b64encode(bytes(48000)).decode(),
                                  "alignment": {"characters": list("Xin"),
                                                "character_start_times_seconds": [0, .1, .2],
                                                "character_end_times_seconds": [.1, .2, .45]}}
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test")
    submit = Mock(return_value=response)
    monkeypatch.setattr("requests.post", submit)
    recordings = {}
    for line in lines:
        req = tts_request(line, casting, tmp_path / (line["dialogue_id"] + ".wav"))
        result = provider.execute(req)
        assert result.success, result.error
        assert submit.call_args.args[0].endswith("/with-timestamps")
        recordings[line["dialogue_id"]] = result.data
    shot = {"scene_id": "12", "shot_id": "s1", "character_ids": ["linh"],
            "duration_seconds": 1, "identity_versions": {"linh": "v1"}, "dialogue_ids": ["12a", "12b", "12c"],
            "dialogue_windows": [{"dialogue_id": "12a", "start_seconds": .25, "end_seconds": .7}]}
    empty = {**shot, "shot_id": "s2", "dialogue_ids": [], "dialogue_windows": []}
    ref = {"path": "cast.png", "sha256": hashlib.sha256(b"approved art").hexdigest()}
    return {"project_dir": tmp_path, "casting": casting, "recordings": recordings,
            "screenplay": {"scenes": [{"scene_id": "12", "dialogue": lines}]},
            "board": {"model_max_duration_seconds": 5, "shots": [shot, empty]},
            "bible": {"characters": [{"character_id": "linh", "identity_version": "v1",
                                      "approved": True, "references": [ref]}]}}


def test_mock_recordings_lock_timing_and_route_visual_speech(inputs):
    result = FilmDialogueTiming().execute(inputs)
    assert result.success, result.error
    jsonschema.validate(result.data, SCHEMA)
    first, narration, offscreen = result.data["cues"]
    assert first["m2v"] == {"reference_image_paths": ["cast.png"], "reference_audio_paths": ["12a.wav"]}
    assert first["identity_version"] == "v1"
    assert first["words"] == [{"word": "Xin", "start": 0, "end": .45}]
    assert [c["start_seconds"] for c in (first, narration, offscreen)] == [.25, 1.25, 2.25]
    assert "m2v" not in narration and "m2v" not in offscreen
    assert result.data["shots"][1]["start_seconds"] == 3.25
    assert result.data["duration_seconds"] == 4.25
    assert FilmDialogueTiming().execute(inputs).data == result.data


def test_dual_dialogue_overlaps(inputs):
    inputs["screenplay"]["scenes"][0]["dialogue"][1]["dual"] = True
    result = FilmDialogueTiming().execute(inputs)
    assert result.success, result.error
    assert [cue["start_seconds"] for cue in result.data["cues"]] == [.25, .25, 1.25]


@pytest.mark.parametrize("invalid", ["costume", "changed_text", "cast", "timestamps", "capacity",
                                     "wrong_scene", "duplicate", "missing", "path", "approval", "version"])
def test_invalid_handoff_stops_before_lock(inputs, invalid):
    if invalid == "costume":
        (inputs["project_dir"] / "cast.png").write_bytes(b"changed art")
    elif invalid == "changed_text":
        inputs["screenplay"]["scenes"][0]["dialogue"][0]["text"] = "New line"
    elif invalid == "cast":
        inputs["casting"]["linh"]["voice_id"] = "other"
    elif invalid == "timestamps":
        inputs["recordings"]["12b"]["word_timestamps"] = []
    elif invalid == "capacity":
        inputs["board"]["model_max_duration_seconds"] = 2
    elif invalid == "wrong_scene":
        inputs["board"]["shots"][0]["scene_id"] = "3"
    elif invalid == "duplicate":
        inputs["board"]["shots"][1]["dialogue_ids"] = ["12a"]
    elif invalid == "missing":
        inputs["board"]["shots"][0]["dialogue_ids"].pop()
    elif invalid == "path":
        inputs["recordings"]["12a"]["output"] = __file__
    elif invalid == "version":
        inputs["bible"]["characters"][0]["identity_version"] = "v2"
    else:
        inputs["bible"]["characters"][0]["approved"] = False
    assert not FilmDialogueTiming().execute(inputs).success
