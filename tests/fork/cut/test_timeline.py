import copy
import json
from pathlib import Path
import subprocess

import pytest

from schemas.artifacts import validate_artifact
from tools.fork.edit.timeline import FilmCut, build_edit
from tools.tool_registry import registry


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    takes, selections = [], []
    for shot in ("one", "two", "three"):
        path = f"{shot}.mp4"
        (tmp_path / path).touch()
        takes.append(dict(shot_id=shot, scene_id="scene", take_id=f"take-{shot}", task_id=shot,
                          path=path, reason="Director selection", revision="r1"))
        selections.append(dict(shot_id=shot, pacing="action", in_seconds=1, out_seconds=4))
    monkeypatch.setattr("tools.fork.edit.timeline.video_duration", lambda path: 12)
    return dict(project_dir=tmp_path, film_takes={"takes": takes}, selections=selections,
                proposal_packet={"approval": {"status": "approved"}, "production_plan":
                                 {"render_runtime": "remotion", "renderer_family": "cinematic-trailer"}})


def test_edit_passes_and_audio_handles(inputs):
    assembly = build_edit(**inputs, stage="assembly")
    inputs["selections"][1]["join"] = dict(type="J", duration_seconds=0.4)
    inputs["selections"][2]["join"] = dict(type="L", duration_seconds=0.6)
    rough = build_edit(**inputs, stage="rough", previous=assembly)
    fine = build_edit(**inputs, stage="fine", previous=rough)
    assert fine == build_edit(**inputs, stage="fine", previous=rough)
    validate_artifact("edit_decisions", fine)
    assert fine["metadata"]["parent_edit_version"] == rough["metadata"]["edit_version"]
    assert fine["metadata"]["edit_version"] != rough["metadata"]["edit_version"]
    assert fine["render_runtime"] == "remotion"
    assert fine["renderer_family"] == "cinematic-trailer"
    assert fine["metadata"]["runtime_seconds"] == 9
    rows = fine["metadata"]["timeline"]
    assert [(r["audio_start_seconds"], r["audio_end_seconds"]) for r in rows] == [
        (0, 2.6), (2.6, 6.6), (6.6, 9)]
    assert [(r["audio_in_seconds"], r["audio_out_seconds"]) for r in rows] == [
        (1, 3.6), (0.6, 4.6), (1.6, 4)]
    assert [r["cut_id"] for r in rows] == [c["id"] for c in fine["cuts"]]
    assert fine["metadata"]["pacing_warnings"] == []


def test_match_and_group_warnings(inputs):
    first, second, third = inputs["selections"]
    first.update(in_seconds=0, out_seconds=10, pacing="suspense", change_points_seconds=[5])
    second.update(in_seconds=1, out_seconds=10, pacing="dialogue", join=dict(type="match", reason="red scarf"))
    third.update(in_seconds=0, out_seconds=11, pacing="suspense", hold_reason="intended silence")
    edit = build_edit(**inputs, stage="assembly")
    assert edit["cuts"][1]["reason"] == "red scarf"
    warnings = edit["metadata"]["pacing_warnings"]
    assert [(w["pacing"], w["average_seconds"], w["start_seconds"], w["end_seconds"])
            for w in warnings if "pacing" in w] == [
        ("dialogue", 9, 10, 19), ("suspense", 11, 19, 30)]
    assert [w for w in warnings if w["kind"] == "unexplained_hold"] == [
        dict(kind="unexplained_hold", cut_id="two", start_seconds=10, end_seconds=19)]


@pytest.mark.parametrize("mutation", [
    lambda i: i["selections"].pop(),
    lambda i: i["selections"][1].update(cut_id="one"),
    lambda i: i["selections"][0].update(in_seconds=-1),
    lambda i: i["selections"][0].update(out_seconds=13),
    lambda i: i["selections"][0].update(out_seconds=float("nan")),
    lambda i: i["selections"][1].update(join=dict(type="J", duration_seconds=2)),
    lambda i: i["selections"][1].update(join=dict(type="L", duration_seconds=3)),
    lambda i: i["selections"][1].update(join=dict(type="match", reason=" ")),
    lambda i: i["proposal_packet"]["approval"].update(status="pending"),
    lambda i: i["selections"][1].update(change_points_seconds=[3, 2]),
    lambda i: i["film_takes"]["takes"][0].update(path="../outside.mov"),
])
def test_rejects_invalid_requests(inputs, mutation):
    mutation(inputs)
    assert not FilmCut().execute(dict(**inputs, stage="assembly")).success


def test_requires_parent_and_rejects_changed_take(inputs):
    assembly = build_edit(**inputs, stage="assembly")
    for stage, prior in [("fine", assembly), ("rough", None)]:
        assert not FilmCut().execute(dict(**inputs, stage=stage, previous=prior)).success
    modified = copy.deepcopy(assembly)
    modified["cuts"][0]["out_seconds"] += 1
    with pytest.raises(ValueError, match="version"):
        build_edit(**inputs, stage="rough", previous=modified)
    inputs["film_takes"]["takes"][0]["revision"] = "r2"
    with pytest.raises(ValueError, match="new assembly"):
        build_edit(**inputs, stage="rough", previous=assembly)


def test_film_pitch_lock(inputs):
    inputs.pop("proposal_packet")
    pitch = Path(__file__).parents[1] / "story/fixtures/film_pitch.valid.json"
    inputs["film_pitch"] = json.loads(pitch.read_text("utf8"))
    runtime = inputs["film_pitch"]["render_runtime"]
    decision = dict(decision_id="pitch-runtime", stage="pitch", category="render_runtime_selection",
                    subject="renderer", options_considered=[dict(option_id=runtime, label=runtime,
                        score=1, reason="local")], selected=runtime, reason="approved", user_approved=True)
    inputs["decision_log"] = dict(version="1.0", project_id="demo", decisions=[decision])
    with pytest.raises(ValueError, match="renderer family"):
        build_edit(**inputs, stage="assembly")
    family = "cinematic-trailer"
    family_decision = dict(decision, category="renderer_family_selection", decision_id="pitch-family",
                           selected=family, options_considered=[dict(option_id=family, label=family,
                           score=1, reason="genre")])
    inputs["decision_log"]["decisions"].append(family_decision)
    edit = build_edit(**inputs, stage="assembly")
    assert edit["render_runtime"] == runtime and edit["renderer_family"] == family
    decision["user_approved"] = False
    with pytest.raises(ValueError, match="human-approved"):
        build_edit(**inputs, stage="assembly")


def test_synthetic_ffmpeg_take_and_trim(tmp_path):
    registry.discover()
    tool = registry.get("film_cut")
    assert tool.get_info()["name"] == "film_cut"
    source = tmp_path / "testsrc.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=64x48:rate=10:duration=2", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=2", "-c:v", "mpeg4", "-c:a", "aac",
                    str(source)], check=True, timeout=30)
    args = dict(project_dir=tmp_path, film_takes={"takes": [dict(
        scene_id="s", shot_id="shot", take_id="t", task_id="task", path=source.name,
        reason="approved", revision="r1")]}, proposal_packet={"approval": {"status": "approved"},
        "production_plan": {"render_runtime": "ffmpeg", "renderer_family": "cinematic-trailer"}}, stage="assembly",
        selections=[dict(shot_id="shot", pacing="action", in_seconds=0.5, out_seconds=1.5)])
    result = tool.execute(args)
    assert result.success, result.error
    cut, = result.data["cuts"]
    trimmed = tmp_path / "trim.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", str(cut["in_seconds"]),
                    "-i", str(tmp_path / cut["source"]), "-t", str(cut["out_seconds"] - cut["in_seconds"]),
                    "-c:v", "mpeg4", "-c:a", "aac", str(trimmed)], check=True, timeout=30)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
                            "-of", "json", str(trimmed)], capture_output=True, check=True, timeout=30)
    streams = json.loads(probe.stdout)["streams"]
    assert {s["codec_type"] for s in streams} == {"video", "audio"}
    assert all(abs(float(s["duration"]) - result.data["metadata"]["runtime_seconds"]) < 0.025 for s in streams)
