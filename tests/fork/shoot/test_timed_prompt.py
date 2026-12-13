import hashlib
import json
from unittest.mock import Mock

import pytest

from tools.base_tool import ToolResult, ToolStatus
from tools.fork._common.cost import FilmTasks, Route
from tools.fork._common.progress import FilmProgress
from tools.fork.shoot.prompt import plan_take_prompt
from tools.fork.shoot.takes import submit_take


ROUTE = Route("dreamina_video", "dreamina", "dreamina", "cli", "approved")


def profile(maximum=15):
    return {"model": ROUTE.model, "backend": "cli", "mode": "first_last_frame",
            "allowed_durations_seconds": list(range(4, maximum + 1))}


def shot(length=12):
    return {"scene_id": "12", "shot_id": "A", "difficulty": "D2", "duration_seconds": length,
            "storyboard": {"prompt": "Linh waits at the station"}, "axis": "east",
            "dialogue_ids": [], "generation_profile": profile(),
            "beats": [
                {"start_seconds": 0, "end_seconds": 2, "action": "She stops", "camera": "Hold wide"},
                {"start_seconds": 2, "end_seconds": length, "action": "She turns", "camera": "Cut to close-up"},
            ]}


def test_model_duration_and_locked_dialogue():
    scene = shot(20)
    with pytest.raises(ValueError, match="exceeds"):
        plan_take_prompt(ROUTE, scene, 20, [], profile(), "first_last_frame")
    scene["dialogue_ids"] = ["line"]
    cue = dict(dialogue_id="line", scene_id="12", character_id="linh", start_seconds=2.5,
               duration_seconds=1.25, delivery="on_screen", text="Đi thôi.")
    prompt, seconds = plan_take_prompt(ROUTE, scene, 20, [cue], dict(profile(30), mode="m2v"), "m2v")
    assert seconds == 20
    assert "2.5–3.75s | linh (on-screen lip sync): Đi thôi." in prompt
    with pytest.raises(ValueError, match="timing"):
        plan_take_prompt(ROUTE, scene, 21, [cue], profile(30), "first_last_frame")
    with pytest.raises(ValueError, match="generation mode"):
        plan_take_prompt(ROUTE, scene, 20, [cue], profile(30), "m2v")


def test_gap_and_padding():
    scene = shot(3)
    prompt, seconds = plan_take_prompt(ROUTE, scene, 3, [], profile(), "first_last_frame")
    assert seconds == 4 and "3–4s | Hold" in prompt
    scene["beats"][1]["start_seconds"] = 2.2
    with pytest.raises(ValueError, match="gaps"):
        plan_take_prompt(ROUTE, scene, 3, [], profile(), "first_last_frame")


def test_multibeat_submit_reserves_one_take_and_replays(tmp_path):
    progress = FilmProgress(tmp_path)
    progress.update_shot("sequence", "12", "A", {"board": "approved"})
    tasks = FilmTasks(progress, budget_usd=1)
    registry, selector = Mock(), Mock()
    provider = registry.get.return_value
    provider.provider = provider.hosting_provider = "dreamina"
    provider.get_status.return_value = ToolStatus.AVAILABLE
    provider.estimate_cost.return_value = 0.05
    selector.execute.return_value = ToolResult(True, data={"task_id": "job-12"})
    media = tmp_path / "frame.png"
    media.write_bytes(b"fixture")
    ref = {"path": media.name, "sha256": hashlib.sha256(media.read_bytes()).hexdigest()}
    settings = dict(canvas_project_id="project", credit_ceiling=2, quoted_cost_usd=0.05, budget_usd=1)
    req = dict(route=ROUTE, selector=selector, registry=registry, shot=shot(),
               frames=dict(shot_id="A", scene_id="12", first=ref, last=ref),
               dialogue={"shots": [dict(shot_id="A", scene_id="12", duration_seconds=12)], "cues": []},
               take_id="take-A", approved_model=ROUTE.model, settings=settings)
    with pytest.raises(ValueError, match="quote"):
        submit_take(tasks, **req)
    assert not (tmp_path / "cost_log.json").exists()
    settings["quoted_duration_seconds"] = 12
    assert submit_take(tasks, **req) == submit_take(tasks, **req) == "job-12"
    selector.execute.assert_called_once()
    inputs = selector.execute.call_args.args[0]
    assert inputs["duration"] == 12 and inputs["request_id"] == "take-A"
    assert "0–2s | She stops | Camera: Hold wide" in inputs["prompt"]
    assert "2–12s | She turns | Camera: Cut to close-up" in inputs["prompt"]
    assert len(json.loads((tmp_path / "cost_log.json").read_text())["entries"]) == 1


def test_legacy_route_requires_profile_for_new_takes_and_recovers_known_id(tmp_path):
    progress = FilmProgress(tmp_path)
    progress.update_shot("sequence", "12", "A", {})
    frame = tmp_path / "frame"
    frame.write_bytes(b"still")
    ref = {"path": frame.name, "sha256": hashlib.sha256(frame.read_bytes()).hexdigest()}
    scene = shot()
    del scene["beats"], scene["generation_profile"]
    req = dict(route=ROUTE, selector=Mock(), registry=Mock(), shot=scene,
               frames=dict(shot_id="A", scene_id="12", first=ref, last=ref),
               dialogue={"shots": [dict(shot_id="A", scene_id="12", duration_seconds=12)], "cues": []},
               take_id="take-A", approved_model=ROUTE.model,
               settings=dict(canvas_project_id="project", credit_ceiling=2, quoted_cost_usd=.05, budget_usd=1))
    tasks = FilmTasks(progress, budget_usd=1)
    with pytest.raises(ValueError, match="generation profile"):
        submit_take(tasks, **req)
    assert not (tmp_path / "cost_log.json").exists()
    provider = req["registry"].get.return_value
    provider.provider = provider.hosting_provider = "dreamina"
    provider.get_status.return_value = ToolStatus.AVAILABLE
    provider.estimate_cost.return_value = .05
    req["selector"].execute.return_value = ToolResult(True, data={"task_id": "legacy-job"})
    req["settings"]["generation_profile"] = profile()
    assert submit_take(tasks, **req) == "legacy-job"
    del req["settings"]["generation_profile"]
    assert submit_take(tasks, **req) == "legacy-job"
    req["selector"].execute.assert_called_once()
