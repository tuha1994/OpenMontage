"""Exercise the three pinned video routes with offline transports and runners."""
import json
import subprocess
from pathlib import Path

import pytest
import requests

from tools import tool_registry
from tools.fork._common.cost import FilmTasks, Route
from tools.fork._common.progress import FilmProgress
from tools.fork._common.testing import FakeRunner, FakeTransport
from tools.fork.dreamina.dreamina_video import DreaminaVideo
from tools.fork.dreamina.http_backend import payload
from tools.fork.dreamina.models import CATALOG, resolve
from tools.video.video_selector import VideoSelector


TASKS = json.loads((Path(__file__).parents[1] / "fixtures/dreamina/tasks.json").read_text())
ALIAS = CATALOG["default"]
INPUT = {"prompt": "Wide establishing shot", "budget_usd": 1, "quoted_cost_usd": 0.05}


def response(data, code=200):
    value = requests.Response()
    value.status_code = code
    value._content = data if isinstance(data, bytes) else json.dumps(data).encode()
    value._content_consumed = True
    return value


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("APIMART_API_KEY", "fake-private")
    monkeypatch.setenv("BYTEPLUS_ARK_API_KEY", "fake-private")
    monkeypatch.setenv("BYTEPLUS_ARK_BASE_URL", "https://ark.invalid/api/v3")
    monkeypatch.setenv("APIMART_BASE_URL", "https://api.invalid/v1")
    monkeypatch.setenv("DREAMINA_BACKEND", "cli")
    monkeypatch.setenv("DREAMINA_DEFAULT_MODEL", ALIAS)
    monkeypatch.setenv("DREAMINA_CLI_PATH", "fake-canvas")
    monkeypatch.setattr("tools.fork.dreamina.dreamina_video.shutil.which", lambda name: name)


@pytest.mark.parametrize("backend", ["apimart", "byteplus"])
def test_http_submit_resume_and_download(backend, tmp_path):
    task = TASKS[backend]
    transport = FakeTransport([response(task["submit"]), response(task["finish"]),
                               requests.ConnectionError("fake-private"),
                               response(task["finish"]), response(b"video")])
    tool = DreaminaVideo(transport, FakeRunner([]))
    result = tool.execute({**INPUT, "backend": backend, "submit_only": True,
                           "reference_image_url": "https://media.invalid/first",
                           "last_image_url": "https://media.invalid/last"})
    assert result.success and result.data["task_id"] == "job-123"
    body = transport.calls[0][2]["json"]
    assert body["model"] == CATALOG["models"][ALIAS][backend]
    frames = body["content"][1:] if backend == "byteplus" else body["image_with_roles"]
    assert [frame["role"] for frame in frames] == ["first_frame", "last_frame"]
    out = tmp_path / "shot.mp4"
    resume = {"backend": backend, "task_id": result.data["task_id"], "output_path": str(out)}
    failed = tool.execute(resume)
    assert not failed.success and failed.data["task_id"] == "job-123"
    assert "fake-private" not in failed.error and not out.exists()
    assert tool.execute(resume).success and out.read_bytes() == b"video"
    assert [item[0] for item in transport.calls] == ["POST", "GET", "GET", "GET", "GET"]
    assert "headers" not in transport.calls[-1][2]


@pytest.mark.parametrize("patch", [{"quoted_cost_usd": None}, {"budget_usd": False},
                                    {"budget_usd": 0}, {"budget_usd": None, "request_id": "take"},
                                    {"quoted_cost_usd": 0}, {"model": "absent"},
                                    {"last_image_url": "https://media.invalid/last"}])
def test_validation_precedes_submission(patch):
    transport = FakeTransport([])
    tool = DreaminaVideo(transport, FakeRunner([]))
    args = {**INPUT, "backend": "byteplus", "submit_only": True, **patch}
    assert not tool.execute(args).success
    assert not tool.dry_run(args)["would_execute"]
    assert not transport.calls


def test_missing_key_and_raw_id(monkeypatch):
    monkeypatch.delenv("BYTEPLUS_ARK_API_KEY")
    tool = DreaminaVideo(FakeTransport([]), FakeRunner([]))
    args = {**INPUT, "backend": "byteplus", "model_id": "custom-route"}
    assert resolve(args) == ("byteplus", "custom-route")
    assert "BYTEPLUS_ARK_API_KEY" in tool.execute({**args, "submit_only": True}).error
    assert not tool.dry_run(args)["would_execute"]
    with pytest.raises(ValueError, match="Conflicting"):
        resolve({**args, "model": ALIAS})


def test_http_pending_timeout_and_failure(tmp_path):
    run = {"backend": "byteplus", "task_id": "job-123", "output_path": str(tmp_path / "movie.mp4"),
           "timeout": 1}
    tool = DreaminaVideo(FakeTransport([response({"status": "queued"}), response({"status": "failed"})]),
                         FakeRunner([]))
    assert not tool.execute(run).success
    assert "failed" in tool.execute(run).error
    assert not Path(run["output_path"]).exists()
    assert [m for m, _, _ in tool.transport.calls] == ["GET", "GET"]


def test_canvas_cli_contract(tmp_path):
    calls = []
    dest = tmp_path / "movie.mp4"

    def runner(args, **kwargs):
        calls.append(args)
        data = TASKS["cli"]
        if args[1:3] == ["resource", "upload"]:
            result = {"ok": True, "data": {"resourceId": "first"}}
        elif args[1:4] == ["node", "create", "video"]:
            result = data["submit"]
        elif args[1:3] == ["operation", "wait"]:
            result = data["finish"]
        else:
            assert args[1:4] == ["resource", "download", "video-fixture"]
            Path(args[args.index("--output") + 1]).write_bytes(b"video")
            result = {"ok": True, "data": {}}
        return subprocess.CompletedProcess(args, 0, json.dumps(result), "")

    tool = DreaminaVideo(FakeTransport([]), runner)
    args = {**INPUT, "canvas_project_id": "fixture-project", "credit_ceiling": 10,
            "output_path": str(dest), "request_id": "take-1",
            "reference_image_url": "https://media.invalid/first", "last_image_url": "node:last"}
    assert tool.dry_run(args)["would_execute"] and not calls
    result = tool.execute(args)
    assert result.success and dest.read_bytes() == b"video"
    create = calls[1]
    assert create[create.index("--model") + 1] == CATALOG["models"][ALIAS]["cli"]
    assert create[create.index("--mode") + 1] == "first_last_frame"
    assert create[create.index("--credit-ceiling") + 1] == "10"
    assert [create[i + 1] for i, v in enumerate(create) if v == "--ref"] == ["res:first", "node:last"]
    assert "--submit-id" in create and all("--non-interactive" in cmd for cmd in calls)


def test_canvas_timeout_redacts_arguments():
    runner = FakeRunner([subprocess.TimeoutExpired("fake-private", 1)])
    tool = DreaminaVideo(FakeTransport([]), runner)
    run = {**INPUT, "canvas_project_id": "fixture-project", "submit_only": True}
    assert not tool.execute(run).success and not runner.calls
    err = tool.execute({**run, "credit_ceiling": 1}).error
    assert "TimeoutExpired" in err and "fake-private" not in err


def test_reference_payloads():
    roles = [(role, "https://media.invalid/" + role)
             for role in ["reference_image", "reference_video", "reference_audio"]]
    ark = payload("byteplus", "fixture", INPUT, roles)
    assert [r["role"] for r in ark["content"][1:]] == [r for r, _ in roles]
    api = payload("apimart", "fixture", INPUT, roles)
    assert api["video_urls"] == [roles[1][1]] and api["audio_urls"] == [roles[2][1]]


def test_film_tasks_pins_video_selector_and_resumes(tmp_path, monkeypatch):
    registry = tool_registry.ToolRegistry()
    monkeypatch.setattr(registry, "_load_dotenv", lambda: None)
    registry.discover("tools.fork.dreamina")
    tool = registry.get("dreamina_video")
    assert tool and tool.get_info()["capability"] == "video_generation"
    tool.transport = FakeTransport([response(TASKS["apimart"]["submit"])])
    monkeypatch.setattr(registry, "ensure_discovered", lambda: None)
    monkeypatch.setattr(tool_registry, "registry", registry)
    progress = FilmProgress(tmp_path)
    progress.update_shot("sequence", "scene", "shot", {})
    tasks = FilmTasks(progress, budget_usd=1)
    op = dict(shot_id="shot", take_id="take", registry=registry, selector=VideoSelector(),
              route=Route(tool.name, "dreamina", "dreamina", "apimart", ALIAS), inputs=INPUT)
    assert tasks.submit(**op) == tasks.submit(**op) == "job-123"
    assert len(tool.transport.calls) == 1
    with pytest.raises(ValueError, match="different inputs"):
        tasks.submit(**{**op, "inputs": {**INPUT, "duration": 7}})

def test_execute_dry_run_never_invokes_backend():
    runner = FakeRunner([])
    transport = FakeTransport([])
    tool = DreaminaVideo(transport, runner)
    for backend in ("cli", "apimart", "byteplus"):
        args = {**INPUT, "backend": backend, "dry_run": True,
                "canvas_project_id": "fixture", "credit_ceiling": 2}
        assert tool.execute(args).success
        assert not tool.execute({**args, "quoted_cost_usd": None}).success
    assert not runner.calls and not transport.calls

def test_existing_take_is_preserved_even_if_created_during_download(tmp_path):
    dest = tmp_path / "take.mp4"

    class RacingDownload(FakeTransport):
        def request(self, method, url, **kwargs):
            if kwargs.get("stream"):
                dest.write_bytes(b"other take")
            return super().request(method, url, **kwargs)

    transport = RacingDownload([response(TASKS["apimart"]["finish"]), response(b"second take")])
    tool = DreaminaVideo(transport, FakeRunner([]))
    args = {"backend": "apimart", "task_id": "job-123", "output_path": str(dest)}
    assert not tool.execute(args).success
    assert dest.read_bytes() == b"other take"
    assert not tool.execute(args).success
    assert len(transport.calls) == 2
