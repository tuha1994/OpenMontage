import json
import subprocess
from pathlib import Path

import pytest
from jsonschema import ValidationError

from tools.fork.sound.cues import prepare_requests
from tools.fork.sound.mix import approve_mix, build_mix, collect_cues, digest, ffmpeg, measure, schema
from tools.tool_registry import registry


def edit():
    return {"version": "1.0", "render_runtime": "ffmpeg", "cuts": [{"id": "c1"}, {"id": "c2"}],
            "metadata": {"edit_version": "cut-03", "stage": "fine", "runtime_seconds": 5, "timeline": [
                dict(cut_id="c1", scene_id="A", shot_id="sh1", start_seconds=0, end_seconds=2.5,
                     audio_start_seconds=0, audio_end_seconds=2, audio_in_seconds=0.5, audio_out_seconds=2.5),
                dict(cut_id="c2", scene_id="A", shot_id="sh2", start_seconds=2.5, end_seconds=5,
                     audio_start_seconds=2, audio_end_seconds=5, audio_in_seconds=0, audio_out_seconds=3)]}}


def dialogue():
    return dict(shots=[dict(shot_id=shot, scene_id="A") for shot in ("sh1", "sh2")], cues=[
        dict(dialogue_id="hello", scene_id="A", shot_id="sh1", start_seconds=0, duration_seconds=2,
             audio_path="voice.wav"),
        dict(dialogue_id="reply", scene_id="A", shot_id="sh2", start_seconds=0.3, duration_seconds=1,
             audio_path="voice.wav")])


def selection():
    return dict(id="music", scope_id="sequence-A", kind="score", path="score.wav",
                start_seconds=0, duration_seconds=5, source_in_seconds=0, gain_db=-6)


def test_registry_and_fixtures():
    registry.discover()
    assert registry.get("film_sound_mix").get_info()["name"] == "film_sound_mix"
    fixture = Path(__file__).parent / "fixtures"
    validator = schema("film_sound_plan")
    validator.validate(json.loads((fixture / "valid.json").read_text("utf-8")))
    with pytest.raises(ValidationError):
        validator.validate(json.loads((fixture / "invalid.json").read_text("utf-8")))


def test_legacy_filter_graph_option(monkeypatch, tmp_path):
    from tools.fork.sound import mix

    calls = []
    def legacy_ffmpeg(args):
        calls.append(args)
        if "-/filter_complex" in args:
            raise ValueError("FFmpeg failed: Unrecognized option '/filter_complex'.")

    monkeypatch.setattr(mix, "ffmpeg", legacy_ffmpeg)
    mix.render_filter_graph([], tmp_path / "graph", "[mix]", tmp_path / "mix.wav")
    assert calls[1] == ["-filter_complex_script" if arg == "-/filter_complex" else arg for arg in calls[0]]


def test_edit_handles_and_cue_boundaries():
    cues = collect_cues(edit(), dialogue(), [selection()])
    assert [(c["start_seconds"], c["source_in_seconds"], c["duration_seconds"]) for c in cues[:2]] == [
        (0, .5, 1.5), (2.3, 0, 1)]
    with pytest.raises(ValueError, match="extends beyond"):
        collect_cues(edit(), dialogue(), [dict(selection(), duration_seconds=5.1)])
    wrong_edit = edit()
    wrong_edit["metadata"]["stage"] = "rough"
    with pytest.raises(ValueError, match="fine edit"):
        collect_cues(wrong_edit, dialogue(), [])


def test_offline_elevenlabs_requests(tmp_path, monkeypatch):
    import requests
    from tools.audio.music_gen import MusicGen
    from tools.fork.elevenlabs.elevenlabs_sfx import ElevenLabsSFX

    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-elevenlabs-key")
    monkeypatch.setenv("ELEVENLABS_SFX_MODEL", "fixture-model")
    def mock_post(url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Type"] = "audio/mpeg"
        response._content = b"mock MP3"
        response._content_consumed = True
        if url.endswith("/music"):
            assert kwargs["json"]["force_instrumental"] is True
        else:
            assert kwargs["json"]["text"] == "door closes"
        return response

    monkeypatch.setattr(requests, "post", mock_post)
    monkeypatch.setattr(requests, "request", lambda method, url, **kwargs: mock_post(url, **kwargs))
    score = dict(selection(), prompt="instrumental pulse", path="cue.mp3")
    sfx = dict(score, id="fx", scope_id="c1", kind="sfx", prompt="door closes", path="door.mp3",
               duration_seconds=1, quoted_cost_usd=.1)
    with pytest.raises(ValueError, match="budget"):
        prepare_requests(tmp_path, [score, sfx], runtime_seconds=5, budget_usd=.1)
    batch = prepare_requests(tmp_path, [score, sfx], runtime_seconds=5, budget_usd=.5)
    for item, provider in zip(batch, [MusicGen(), ElevenLabsSFX()]):
        assert item["tool"] == provider.name
        assert provider.execute(item["inputs"]).success
        assert Path(item["inputs"]["output_path"]).read_bytes() == b"mock MP3"


def test_ffmpeg_release_mix(tmp_path):
    for asset, frequency in [("voice", 880), ("score", 190), ("effect", 440)]:
        ffmpeg(["-v", "error", "-f", "lavfi", "-i", f"sine=frequency={frequency}:duration=5",
                str(tmp_path / f"{asset}.wav")])
    effect = dict(selection(), kind="sfx", id="door", scope_id="c2", path="effect.wav",
                  start_seconds=3.5, duration_seconds=0.8)
    plan = build_mix(tmp_path, edit(), dialogue(), [selection(), effect], "mix.m4a")
    assert plan["edit_version"] == "cut-03"
    assert plan["status"] == "draft"
    mix = tmp_path / "mix.m4a"
    assert plan["mix"]["sha256"] == digest(mix)
    # Read the score tone during dialogue and again after the compressor releases.
    import numpy as np
    pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(mix), "-ac", "1",
                                   "-ar", "48000", "-f", "f32le", "-"])
    samples = np.frombuffer(pcm, dtype="<f4")
    def score_level(start):
        window = samples[int(start * 48000):int(start * 48000) + 24000]
        return abs(np.fft.rfft(window)[95])  # 190 Hz in a 0.5 s window
    assert score_level(.7) < .8 * score_level(4.5)
    assert -17 <= float(measure(mix)["input_i"]) <= -15
    assert float(measure(mix)["input_tp"]) <= -1
    stream = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                                                "-of", "json", str(mix)]))["streams"][0]
    assert (stream["codec_name"], stream["profile"], stream["sample_rate"], stream["channels"]) == (
        "aac", "LC", "48000", 2)
    assert float(stream["duration"]) == pytest.approx(5, abs=.025)
    assert approve_mix(tmp_path, plan, "Director", "Listened against fine cut")["status"] == "approved"
    with pytest.raises(ValueError, match="new .m4a"):
        build_mix(tmp_path, edit(), dialogue(), [], "mix.m4a")
    mix.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        approve_mix(tmp_path, plan, "Director", "Approved")


def test_escape_and_short_asset(tmp_path):
    with pytest.raises(ValueError):
        build_mix(tmp_path, edit(), dialogue(), [], "../mix.m4a")
    ffmpeg(["-v", "error", "-f", "lavfi", "-i", "sine=duration=0.3", str(tmp_path / "voice.wav")])
    with pytest.raises(ValueError, match="shorter"):
        build_mix(tmp_path, edit(), dialogue(), [], "mix.m4a")
    assert not (tmp_path / "mix.m4a").exists()
