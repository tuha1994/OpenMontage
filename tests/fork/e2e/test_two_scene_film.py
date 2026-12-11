"""Exercise the approved two-scene slice with real routing, render and board state."""
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import jsonschema
import pytest
from requests import Response

from backlot.state import load_board_state
from lib import pipeline_loader
from lib.checkpoint import init_project, read_checkpoint
from tools import tool_registry
from tools.fork._common.board import board_artifacts
from tools.fork._common.checkpoints import check_manifest, write_film_checkpoint
from tools.fork._common.cost import FilmTasks, OutcomeUnknown, Route
from tools.fork._common.download import download
from tools.fork._common.polling import poll_task
from tools.fork._common.progress import FilmProgress
from tools.fork._common.testing import FakeTransport
from tools.video.video_compose import VideoCompose
from tools.video.video_selector import VideoSelector

FIXTURES = Path(__file__).parent / "fixtures"
PIPELINE = "film-proof"
ROUTE = Route("fixture_video", "fixture", "fixture_host", "local", "fixture")


@pytest.fixture
def registry(monkeypatch):
    result = tool_registry.ToolRegistry()
    monkeypatch.syspath_prepend(str(FIXTURES))
    monkeypatch.setattr(result, "_load_dotenv", lambda: None)
    result.discover("film_test_providers")
    result.register(VideoSelector())
    result.register(VideoCompose())
    monkeypatch.setattr(result, "ensure_discovered", lambda: None)
    monkeypatch.setattr(tool_registry, "registry", result)
    monkeypatch.setattr(pipeline_loader, "PIPELINE_DEFS_DIR", FIXTURES)
    pipeline_loader._load_pipeline_cached.cache_clear()
    yield result
    pipeline_loader._load_pipeline_cached.cache_clear()


def test_manifest_resolves_resources(registry):
    manifest = pipeline_loader.load_pipeline(PIPELINE)
    check_manifest(manifest, skills_dir=FIXTURES, registry=registry, schema_dir=FIXTURES)
    assert registry.get("fixture_video").get_info()["name"] == "fixture_video"
    for key, bad in (("skill", "missing"), ("required_artifacts_in", ["absent"]),
                     ("tools_available", ["absent"]), ("produces", ["missing"])):
        altered = {**manifest, "stages": [{**manifest["stages"][0], key: bad}]}
        with pytest.raises((ValueError, FileNotFoundError)):
            check_manifest(altered, skills_dir=FIXTURES, registry=registry, schema_dir=FIXTURES)


def clip(project, take, colour, frequency):
    path = project / "assets" / f"{take}.mp4"
    path.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"color=c={colour}:s=160x90:r=30:d=1", "-f", "lavfi", "-i",
                    f"sine=frequency={frequency}:duration=1", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)], check=True)
    return path


def test_two_scene_round_trip(tmp_path, registry):
    project = init_project("two-scenes", title="Two scenes", pipeline_type=PIPELINE, pipeline_dir=tmp_path)

    def checkpoint(stage, artifacts, **kw):
        return write_film_checkpoint(tmp_path, project.name, stage, "completed", artifacts,
                                     pipeline_type=PIPELINE, schema_dir=FIXTURES, **kw)

    script = {"scenes": [{"id": "A", "text": "First line"}, {"id": "B", "text": "Second line"}]}
    with pytest.raises(ValueError, match="Missing required"):
        checkpoint("screenplay", {}, human_approved=True)
    with pytest.raises(jsonschema.ValidationError):
        checkpoint("screenplay", {"film_screenplay": 42}, human_approved=True)
    assert read_checkpoint(tmp_path, project.name, "screenplay") is None
    checkpoint("screenplay", {"film_screenplay": script}, human_approved=True)
    assert read_checkpoint(tmp_path, project.name, "screenplay")["artifacts"]["film_screenplay"] == script

    progress = FilmProgress(project)
    tasks = FilmTasks(progress, budget_usd=1)
    provider = registry.get(ROUTE.tool)

    def submit(shot, take, route=ROUTE):
        return tasks.submit(shot_id=shot, take_id=take, route=route,
                            selector=registry.get("video_selector"), registry=registry,
                            inputs={"operation": "text_to_video", "prompt": shot})

    timeline = []
    for scene in script["scenes"]:
        sid = scene["id"]
        progress.update_shot("sequence-1", sid, sid+"1", {"line": scene["text"]})
        timeline.append(dict(shot_id=sid+"1", text=scene["text"], description=sid, duration_seconds=1))
    for field in ("backend", "model", "tool", "host"):
        with pytest.raises(ValueError, match="unavailable"):
            submit("A1", "A-t1", replace(ROUTE, **{field: "missing"}))
    assert provider.calls == []
    task_id = submit("A1", "A-t1")
    progress = FilmProgress(project)
    tasks = FilmTasks(progress, budget_usd=1)
    assert submit("A1", "A-t1") == task_id
    assert provider.calls == ["A-t1"]
    probes = []

    def probe(existing_task):
        probes.append(existing_task)
        return len(probes) == 2, "fixture://download-A-t1"

    url = poll_task(task_id, probe, sleep=lambda delay: None)
    assert probes == [task_id, task_id]
    response = Response()
    response.status_code = 200
    response._content = clip(project, "synthetic-source", "red", 330).read_bytes()
    response._content_consumed = True
    output = download(FakeTransport([response]), url, project / "assets" / "A-t1.mp4")
    tasks.finish("A-t1", task_id, output, 0.02)
    tasks.finish("A-t1", task_id, output, 0.02)
    progress.approve_take("A-t1", "Dialogue timing approved")
    for take in ("B-t1", "B-t2"):
        task_id = submit("B1", take)
        tasks.finish(take, task_id, clip(project, take, "blue", 550), 0.02)
    progress.approve_take("B-t1", "First performance matches the cut")
    checkpoint("dailies", board_artifacts(progress, "Two scenes", timeline, render_runtime="ffmpeg"))

    script["scenes"][0]["text"] = timeline[0]["text"] = "First line revised"
    checkpoint("screenplay", {"film_screenplay": script}, human_approved=True)
    progress.update_shot("sequence-1", "A", "A1", {"line": timeline[0]["text"]})
    assert [(r["shot_id"], r["take_id"]) for r in progress.selected_takes()] == [("B1", "B-t1")]
    with pytest.raises(ValueError, match="needs an approved take"):
        board_artifacts(progress, "Two scenes", timeline, render_runtime="ffmpeg")
    task_id = submit("A1", "A-t2")
    tasks.finish("A-t2", task_id, clip(project, "A-t2", "green", 440), 0.02)
    progress.approve_take("A-t2", "Revised line approved")
    artifacts = board_artifacts(progress, "Two scenes", timeline, render_runtime="ffmpeg")
    artifacts["edit_decisions"]["metadata"] = {"compose_target": {"width": 160, "height": 90}}
    checkpoint("dailies", artifacts)
    master = project / "renders" / "master.mp4"
    result = registry.get("video_compose").execute({"operation": "compose",
                         "edit_decisions": artifacts["edit_decisions"], "output_path": str(master)})
    assert result.success, result.error
    probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                                                "-of", "json", str(master)]))
    assert {s["codec_type"] for s in probe["streams"]} == {"audio", "video"}
    duration = float(probe["format"]["duration"])
    assert duration == pytest.approx(2, abs=0.15)
    checkpoint("compose", {"render_report": {"version": "1.0", "outputs": [
        dict(path="renders/master.mp4", format="mp4", resolution="160x90", duration_seconds=duration)]}})
    state = load_board_state(project)
    assert [(r["id"], r["visual"]["id"]) for r in state["storyboard"]["scenes"]] == [
        ("A", "A-t2"), ("B", "B-t1")]
    assert any(row["selected"] == "B-t1" and row["user_approved"]
               for row in state["artifacts"]["decision_log"]["decisions"])
    assert state["media"]["renders"]
    ledger = json.loads((project / "cost_log.json").read_text())
    assert len(ledger["entries"]) == len(provider.calls) == 4
    assert ledger["budget_spent_usd"] == pytest.approx(0.08)
    assert not registry.get("other_fixture_video").calls


def test_unknown_submit_never_retries_automatically(tmp_path, registry, monkeypatch):
    progress = FilmProgress(tmp_path)
    progress.update_shot("seq", "scene", "shot", {"script": "v1"})
    tasks = FilmTasks(progress, budget_usd=1)
    selector = registry.get("video_selector")
    calls = []

    def disconnect(inputs):
        calls.append(inputs["request_id"])
        raise TimeoutError("disconnected after acceptance")

    monkeypatch.setattr(selector, "execute", disconnect)
    args = dict(shot_id="shot", take_id="one", route=ROUTE, selector=selector, registry=registry,
                inputs={"operation": "text_to_video"})
    with pytest.raises(TimeoutError):
        tasks.submit(**args)
    with pytest.raises(OutcomeUnknown):
        tasks.submit(**args)
    tasks.attach_task("one", "recovered-by-provider")
    assert tasks.submit(**args) == "recovered-by-provider"
    assert calls == ["one"]
