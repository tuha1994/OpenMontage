"""Exercise every production checkpoint with offline assets and the real local renderer."""
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from lib.checkpoint import CheckpointValidationError, get_pipeline_stages, init_project, read_checkpoint
from tests.contracts.test_phase0_contracts import sample_artifact
from tools import tool_registry
from tools.fork._common.board import board_artifacts
from tools.fork._common.checkpoints import write_film_checkpoint
from tools.fork._common.cost import FilmTasks, Route
from tools.fork._common.progress import FilmProgress
from tools.fork.edit.timeline import build_edit
from tools.fork.finish.master import compose_master, deliver, record_review
from tools.fork.previs.planner import plan
from tools.fork.shoot.takes import dailies
from tools.fork.sound.mix import approve_mix, build_mix
from tools.video.video_selector import VideoSelector


FORK = Path(__file__).resolve().parents[1]


def fixture(branch, name):
    return json.loads((FORK / branch / "fixtures" / name).read_text(encoding="utf8"))


def approval(category, selected):
    return dict(decision_id=category, stage="proposal", category=category, subject=category,
                selected=selected, reason="Fixture choice", user_approved=True,
                options_considered=[dict(option_id=selected, label=selected, score=1, reason="Fixture")])


def test_offline_release_from_production_manifest(tmp_path, monkeypatch):
    project = init_project("release", title="Station", pipeline_type="ai-film", pipeline_dir=tmp_path)
    completed = []

    def save(stage, artifacts):
        write_film_checkpoint(tmp_path, project.name, stage, "completed", artifacts, human_approved=True)
        stored = read_checkpoint(tmp_path, project.name, stage)
        assert stored["artifacts"] == artifacts
        completed.append(stage)
        return stored["artifacts"]

    save("research", {"research_brief": sample_artifact("research_brief")})
    pitch = fixture("story", "film_pitch.valid.json")
    pitch.update(duration_seconds=4, delivery_spec="1920x1080 30fps, AAC-LC stereo 48 kHz")
    decisions = dict(version="1.0", project_id=project.name, decisions=[
        approval("render_runtime_selection", pitch["render_runtime"]),
        approval("renderer_family_selection", "cinematic-trailer")])
    packet = sample_artifact("proposal_packet")
    packet["production_plan"].update(pipeline="ai-film", render_runtime=pitch["render_runtime"],
                                     renderer_family="cinematic-trailer")
    pitch_inputs = dict(film_pitch=pitch, proposal_packet=packet, decision_log=decisions)
    with pytest.raises(CheckpointValidationError, match="GATE VIOLATION"):
        write_film_checkpoint(tmp_path, project.name, "proposal", "completed", pitch_inputs)
    other_pitch = dict(pitch, render_runtime="remotion")
    with pytest.raises(ValueError, match="must agree"):
        write_film_checkpoint(tmp_path, project.name, "proposal", "completed",
                              dict(pitch_inputs, film_pitch=other_pitch), human_approved=True)
    approved = save("proposal", pitch_inputs)
    save("story", {"film_beats": fixture("story", "film_beats.valid.json")})
    script = fixture("story", "film_screenplay.valid.json")
    save("screenplay", {"film_screenplay": script})
    save("bible", {f"film_{kind}_bible": fixture("bible", f"{kind}.valid.json")
                   for kind in ("character", "world", "look")})
    board = fixture("board", "valid.json")
    shot, = board["shots"]
    line, = script["scenes"][0]["dialogue"]
    shot["dialogue_ids"] = [line["dialogue_id"]]
    shot["dialogue_windows"][0]["dialogue_id"] = line["dialogue_id"]
    save("shotlist", {"film_shot_list": board})
    timing = fixture("voice", "valid.json")
    timing["shots"][0].update(shot_id=shot["shot_id"], planned_duration_seconds=5, duration_seconds=5)
    timing["duration_seconds"] = 5
    cue = timing["cues"][0]
    cue.update(shot_id=shot["shot_id"], dialogue_id=line["dialogue_id"], text=line["text"])
    camera = plan(board, timing, 24)
    scene_plan = dict(version="1.0", scenes=[dict(id=shot["scene_id"], type="generated",
                      description=shot["aspects"]["scene"], start_seconds=0, end_seconds=5)],
                      metadata={"camera_plan": camera})
    save("previs", {"scene_plan": scene_plan})
    save("voice", {"film_dialogue": timing, "scene_plan": scene_plan})
    frames = fixture("frames", "valid.json")
    frames["shots"][0]["shot_id"] = shot["shot_id"]
    for index, key in enumerate(("first", "last")):
        image = project / (key + ".png")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        f"color=c={'red' if index else 'blue'}:s=160x90", "-frames:v", "1",
                        str(image)], check=True)
        frames["shots"][0][key] = {"path": image.name, "sha256": hashlib.sha256(image.read_bytes()).hexdigest()}
    save("keyframes", {"film_keyframes": frames})

    registry = tool_registry.ToolRegistry()
    monkeypatch.syspath_prepend(str(FORK / "e2e/fixtures"))
    monkeypatch.setattr(registry, "_load_dotenv", lambda: None)
    registry.discover("film_test_providers")
    registry.register(VideoSelector())
    monkeypatch.setattr(registry, "ensure_discovered", lambda: None)
    monkeypatch.setattr(tool_registry, "registry", registry)
    progress = FilmProgress(project)
    progress.update_shot("station", shot["scene_id"], shot["shot_id"], {"frames": frames, "dialogue": timing})
    tasks = FilmTasks(progress, budget_usd=1)
    route = Route("fixture_video", "fixture", "fixture_host", "local", "fixture")
    task = tasks.submit(shot_id=shot["shot_id"], take_id="take-a", route=route,
                        selector=registry.get("video_selector"), registry=registry,
                        inputs={"operation": "text_to_video", "prompt": shot["aspects"]["scene"]})
    video = project / "take.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=30:d=5",
                    "-c:v", "libx264", str(video)], check=True)
    tasks.finish("take-a", task, video, .02)
    manifest = dict(version="1.0", assets=[dict(id="take-a", scene_id=shot["scene_id"],
                    path=video.name, type="video", source_tool=route.tool)])
    save("shoot", {"asset_manifest": manifest})
    progress.approve_take("take-a", "Fixture performance selected")
    projection = board_artifacts(progress, "Station", [dict(shot_id=shot["shot_id"], text=line["text"],
                                 description=shot["aspects"]["scene"], duration_seconds=5)], render_runtime="ffmpeg")
    del projection["edit_decisions"]
    projection["decision_log"]["decisions"] = decisions["decisions"] + projection["decision_log"]["decisions"]
    daily = save("dailies", dict(projection, film_takes=dailies(progress)))

    edit = None
    for stage in ("assembly", "rough", "fine"):
        edit = build_edit(project, daily["film_takes"], [dict(shot_id=shot["shot_id"], pacing="dialogue",
                          in_seconds=0, out_seconds=4)], stage, previous=edit, film_pitch=pitch,
                          decision_log=daily["decision_log"])
    edit = save("cut", {"edit_decisions": edit})["edit_decisions"]
    audio = project / cue["audio_path"]
    audio.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=550:duration=1",
                    str(audio)], check=True)
    plan_doc = approve_mix(project, build_mix(project, edit, timing, [], "mix.m4a"), "Fixture", "Test mix")
    save("sound", {"film_sound_plan": plan_doc})
    sound_path = project / "film_sound_plan.json"
    sound_path.write_text(json.dumps(plan_doc), encoding="utf8")
    lock = edit["metadata"]["edit_version"]
    recipe = approval("approval_policy", lock)
    recipe.update(decision_id="finish-recipe", stage="finish", subject="Native finish and approved mix")
    save("finish", {"decision_log": dict(decisions, decisions=[recipe])})
    version_dir = project / "master-v1"
    report = compose_master(edit, sound_path, pitch["render_runtime"], lock,
                            {"asset_manifest": daily["asset_manifest"], "proposal_packet": approved["proposal_packet"]},
                            version_dir, project_root=project)
    master, = report["outputs"]
    assert (master["resolution"], master["fps"], master["duration_seconds"]) == ("1920x1080", 30, 4)
    assert -17 <= report["metadata"]["integrated_lufs"] <= -15
    assert report["metadata"]["true_peak_dbtp"] <= -1
    save("compose", {"render_report": report})
    review = record_review(version_dir, reviewer="Fixture", note="Synthetic review", status="pass", checks={
        "visual_spotcheck": {"frames_sampled": 4}, "audio_spotcheck": {"mix_intelligible": True},
        "subtitle_check": {"subtitles_expected": False}, "promise_preservation": {"render_runtime_used": "ffmpeg",
        "runtime_swap_detected": False, "delivery_promise_honored": True}})
    save("qc", {"final_review": review})
    package = project / "export"
    hashes = deliver(version_dir, package)
    assert hashes["master.mp4"] == report["metadata"]["master_sha256"]
    save("deliver", {"publish_log": dict(version="1.0", entries=[dict(platform="local", status="exported",
         timestamp="2026-01-01T00:00:00Z", export_path="export/master.mp4")])})
    assert completed == get_pipeline_stages("ai-film")
