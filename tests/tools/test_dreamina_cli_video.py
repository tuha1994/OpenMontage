"""Offline contract tests for the official Dreamina Canvas CLI adapter."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools.base_tool import ToolStatus
from tools.video.dreamina_cli_video import DreaminaCLIVideo


PROJECT = "12345678-1234-4234-8234-123456789abc"


class FakeCLI:
    def __init__(self, *, wait_timeout=False):
        self.calls = []
        self.wait_timeout = wait_timeout

    def __call__(self, command, **kwargs):
        assert isinstance(command, list)
        assert kwargs["check"] is False
        assert kwargs["capture_output"] is True
        assert kwargs.get("shell") is not True
        self.calls.append((command, kwargs))
        words = command[1:]
        key = tuple(words[:2])
        data = {}
        if key == ("auth", "status"):
            data = {"loggedIn": True}
        elif key == ("auth", "account"):
            data = {"availableCredits": "500"}
        elif key == ("resource", "upload"):
            data = {"resourceId": words[words.index("--resource-id") + 1]} if "--resource-id" in words else {}
        elif key == ("resource", "get"):
            data = {"status": "success"}
        elif key == ("node", "create"):
            data = {"node": {"nodeId": words[words.index("--node-id") + 1]}} if "--dry-run" not in words else {}
        elif key == ("node", "show"):
            node_id = words[words.index("--node-id") + 1]
            data = {"nodes": [{"nodeId": node_id, "node": {"nodeId": node_id}}]}
        elif key == ("node", "quote"):
            data = {"totalMaxCredits": 40, "confirmable": True, "items": [{"maxCredits": 40}]}
        elif key == ("node", "confirm"):
            data = {"creditConfirmationToken": "secret-token"}
        elif key == ("node", "run"):
            data = {"items": [{"submitId": words[words.index("--submit-id") + 1]}]}
        elif key == ("operation", "status"):
            data = {"state": "running", "submissionOutcome": "accepted"}
        elif key == ("operation", "wait"):
            if self.wait_timeout:
                return SimpleNamespace(returncode=20, stdout="", stderr="")
            data = {"state": "succeeded", "resources": [{"state": "succeeded", "resourceId": "result-resource"}]}
        elif key == ("resource", "download"):
            path = Path(words[words.index("--output") + 1])
            path.write_bytes(b"mock-video")
            data = {"path": str(path), "resourceId": "result-resource"}
        else:
            raise AssertionError(f"Unexpected CLI command {words[:3]}")
        return SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "data": data}), stderr="")


@pytest.fixture
def cli(monkeypatch):
    fake = FakeCLI()
    monkeypatch.setattr(DreaminaCLIVideo, "_binary", staticmethod(lambda: "dreamina-canvas"))
    monkeypatch.setattr(subprocess, "run", fake)
    return fake


def inputs(tmp_path):
    return {
        "project_id": PROJECT, "prompt": "Cảnh biển Việt Nam", "model": "seedance_2.0",
        "operation": "text_to_video", "aspect_ratio": "16:9", "resolution": "720p",
        "duration": "5", "output_path": str(tmp_path / "đường dẫn có dấu cách" / "clip.mp4"),
    }


def commands(cli, name):
    return [call for call, _ in cli.calls if tuple(call[1:3]) == name]


def test_text_video_requires_second_call_for_credit_approval(tmp_path, cli):
    tool = DreaminaCLIVideo()
    params = {**inputs(tmp_path), "approved_credits": 100}
    quote = tool.execute(params)
    assert quote.data["approval_required"] is True
    assert quote.data["approval"]["credits"] == 40
    assert quote.data["approval"]["items"] == [{"maxCredits": 40}]
    assert quote.data["available_credits"] == 500
    assert not commands(cli, ("node", "confirm"))
    job_path = Path(params["output_path"]).with_suffix(".dreamina-job.json")
    assert job_path.exists()
    assert "Cảnh biển" not in job_path.read_text(encoding="utf-8")
    result = tool.execute(params)
    assert result.success and Path(params["output_path"]).read_bytes() == b"mock-video"
    assert result.artifacts == [params["output_path"]]
    assert len(commands(cli, ("node", "run"))) == 1
    assert commands(cli, ("node", "run"))[0].count("--credit-token") == 1
    assert "secret-token" not in job_path.read_text(encoding="utf-8")
    wait = [(c, k) for c, k in cli.calls if c[1:3] == ["operation", "wait"]][0]
    assert wait[1]["timeout"] == 690


def test_image_video_uploads_local_unicode_path_and_resumes(tmp_path, cli):
    tool = DreaminaCLIVideo()
    image = tmp_path / "ảnh thử có dấu cách.png"
    image.write_bytes(b"mock-image")
    params = {**inputs(tmp_path), "operation": "image_to_video", "reference_image_path": str(image)}
    quoted = tool.execute(params)
    assert quoted.data["approval_required"]
    upload = commands(cli, ("resource", "upload"))
    assert len(upload) == 2
    assert all(str(image) in call for call in upload)
    created = commands(cli, ("node", "create"))
    assert all("first_last_frame" in call for call in created)
    assert any("--ref" in call and any(x.startswith("res:") for x in call) for call in created)
    finished = tool.execute({**params, "approved_credits": 40})
    assert finished.success
    assert len(commands(cli, ("resource", "upload"))) == 2


def test_wait_timeout_keeps_original_submit_id(tmp_path, cli):
    tool = DreaminaCLIVideo()
    params = inputs(tmp_path)
    tool.execute(params)
    cli.wait_timeout = True
    first = tool.execute({**params, "approved_credits": 40})
    assert not first.success
    assert "saved submit ID" in first.error
    original_id = first.data["resume_job"]["submit_id"]
    assert first.data["resume_job"]["phase"] == "submitted"
    assert len(commands(cli, ("node", "run"))) == 1
    cli.wait_timeout = False
    resumed = tool.execute({"output_path": params["output_path"], "project_id": PROJECT})
    assert resumed.success
    assert resumed.data["resume_job"]["submit_id"] == original_id
    assert len(commands(cli, ("node", "run"))) == 1


def test_uncertain_run_never_resubmits(tmp_path, cli):
    tool = DreaminaCLIVideo()
    params = inputs(tmp_path)
    tool.execute(params)
    original = cli.__call__

    def lost_response(command, **kwargs):
        if command[1:3] == ["node", "run"]:
            raise subprocess.TimeoutExpired(command, 90)
        return original(command, **kwargs)

    class InterruptedCLI:
        def __call__(self, command, **kwargs):
            return lost_response(command, **kwargs)

    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(subprocess, "run", InterruptedCLI())
        interrupted = tool.execute({**params, "approved_credits": 40})
    finally:
        monkeypatch.undo()
    assert not interrupted.success
    assert "secret-token" not in (interrupted.error or "")
    assert interrupted.data["resume_job"]["phase"] == "submitting"
    resumed = tool.execute(params)
    assert resumed.success
    assert len(commands(cli, ("node", "run"))) == 0
    assert len(commands(cli, ("operation", "status"))) == 1


def test_missing_cli_is_unavailable(monkeypatch, tmp_path):
    monkeypatch.setattr(DreaminaCLIVideo, "_binary", staticmethod(lambda: None))
    tool = DreaminaCLIVideo()
    assert tool.get_status() == ToolStatus.UNAVAILABLE
    result = tool.execute(inputs(tmp_path))
    assert not result.success
    assert not Path(inputs(tmp_path)["output_path"]).with_suffix(".dreamina-job.json").exists()


def test_low_approval_never_confirms_or_runs(tmp_path, cli):
    tool = DreaminaCLIVideo()
    params = inputs(tmp_path)
    tool.execute(params)
    result = tool.execute({**params, "approved_credits": 39})
    assert result.data["approval_required"]
    assert not commands(cli, ("node", "confirm"))
    assert not commands(cli, ("node", "run"))


def test_uncertain_draft_save_is_inspected_before_quote(tmp_path, cli):
    tool = DreaminaCLIVideo()
    params = inputs(tmp_path)
    checkpoint = Path(params["output_path"]).with_suffix(".dreamina-job.json")
    original = cli.__call__

    def lost_save(command, **kwargs):
        if command[1:4] == ["node", "create", "video"] and "--dry-run" not in command:
            raise subprocess.TimeoutExpired(command, 90)
        return original(command, **kwargs)

    class InterruptedCLI:
        def __call__(self, command, **kwargs):
            return lost_save(command, **kwargs)

    patch = pytest.MonkeyPatch()
    try:
        patch.setattr(subprocess, "run", InterruptedCLI())
        first = tool.execute(params)
    finally:
        patch.undo()
    assert not first.success
    assert json.loads(checkpoint.read_text(encoding="utf-8"))["phase"] == "creating"
    resumed = tool.execute(params)
    assert resumed.data["approval_required"]
    assert len(commands(cli, ("node", "create"))) == 1  # only the initial dry-run
    assert len(commands(cli, ("node", "show"))) == 1


def test_uncertain_reference_upload_is_inspected_before_draft(tmp_path, cli):
    tool = DreaminaCLIVideo()
    image = tmp_path / "ảnh có dấu cách.png"
    image.write_bytes(b"mock")
    params = {**inputs(tmp_path), "operation": "image_to_video", "reference_image_path": str(image)}
    original = cli.__call__

    def lost_upload(command, **kwargs):
        if command[1:3] == ["resource", "upload"] and "--dry-run" not in command:
            raise subprocess.TimeoutExpired(command, 90)
        return original(command, **kwargs)

    class InterruptedCLI:
        def __call__(self, command, **kwargs):
            return lost_upload(command, **kwargs)

    patch = pytest.MonkeyPatch()
    try:
        patch.setattr(subprocess, "run", InterruptedCLI())
        first = tool.execute(params)
    finally:
        patch.undo()
    assert not first.success
    assert first.data["resume_job"]["phase"] == "uploading"
    resumed = tool.execute(params)
    assert resumed.data["approval_required"]
    assert len(commands(cli, ("resource", "upload"))) == 1  # only the dry-run
    assert len(commands(cli, ("resource", "get"))) == 1


def test_registry_and_video_selector_discover_provider():
    from tools.tool_registry import registry
    from tools.video.video_selector import VideoSelector

    registry.discover()
    assert registry.get("dreamina_cli_video").provider == "dreamina"
    assert "dreamina_cli_video" in VideoSelector().fallback_tools


@pytest.mark.parametrize("extra", [
    {"reference_image_paths": ["first.png", "second.png"]},
    {"reference_video_path": "reference.mp4"},
    {"reference_audio_path": "reference.wav"},
    {"reference_image_url": "https://example.com/image.png"},
    {"references": ["res:example"]},
])
def test_unimplemented_references_fail_before_cli_side_effects(monkeypatch, tmp_path, extra):
    monkeypatch.setattr(DreaminaCLIVideo, "_binary", staticmethod(lambda: "dreamina-canvas"))
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("CLI called"))
    params = {**inputs(tmp_path), **extra}
    result = DreaminaCLIVideo().execute(params)
    assert not result.success and "m2v references are not implemented" in result.error
    assert not Path(params["output_path"]).with_suffix(".dreamina-job.json").exists()


def test_not_logged_in_is_unavailable(monkeypatch):
    monkeypatch.setattr(DreaminaCLIVideo, "_binary", staticmethod(lambda: "dreamina-canvas"))
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "data": {"loggedIn": False}}), stderr=""))
    assert DreaminaCLIVideo().get_status() == ToolStatus.UNAVAILABLE
