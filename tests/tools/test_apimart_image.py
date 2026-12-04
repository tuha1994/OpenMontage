"""Offline contract checks for APIMart submission and task recovery."""

import json

import pytest

from tools.base_tool import ToolStatus
from tools.graphics import apimart_image as module
from tools.graphics.apimart_image import APIMartImage


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("APIMART_API_KEY", "test-key")
    return APIMartImage()


def test_missing_key_is_unavailable_and_does_not_submit(monkeypatch):
    monkeypatch.delenv("APIMART_API_KEY", raising=False)
    tool = APIMartImage()
    assert tool.get_status() == ToolStatus.UNAVAILABLE
    assert not tool.execute({"prompt": "cat"}).success


def test_unknown_price_is_not_reported_as_free(enabled):
    assert enabled.dry_run({"prompt": "cat"})["cost_status"] == "quote_required"


def test_submit_persist_poll_download(monkeypatch, enabled, tmp_path):
    calls = []
    responses = [
        {"code": 200, "data": [{"task_id": "task_123", "status": "submitted"}]},
        {"code": 200, "data": {"status": "processing"}},
        {"code": 200, "data": {"status": "completed", "cost": 0.12,
                              "result": {"images": [{"url": ["https://example.com/image.png"]}]}}},
    ]

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if method == "GET":
            assert (tmp_path / "out.apimart-job.json").exists()
        return responses.pop(0)

    def fake_download(url, path):
        assert url == "https://example.com/image.png"
        path.write_bytes(b"image")
        return str(path)

    monkeypatch.setattr(module, "request_json", fake_request)
    monkeypatch.setattr(module, "download", fake_download)
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    output = tmp_path / "out.png"
    result = enabled.execute({"prompt": "cat", "size": "16:9", "resolution": "2k",
                              "output_path": str(output)})
    assert result.success and output.read_bytes() == b"image"
    assert result.cost_usd == 0.12
    assert result.data["task_id"] == "task_123"
    assert json.loads((tmp_path / "out.apimart-job.json").read_text())["task_id"] == "task_123"
    assert calls[0][2]["json"]["official_fallback"] is False
    assert [call[0] for call in calls] == ["POST", "GET", "GET"]


def test_timeout_then_resume_never_submits_twice(monkeypatch, enabled, tmp_path):
    calls = []
    responses = [
        {"code": 200, "data": [{"task_id": "task_123"}]},
        {"code": 200, "data": {"status": "processing"}},
        {"code": 200, "data": {"status": "completed",
                              "result": {"images": [{"url": ["https://example.com/image.png"]}]}}},
    ]

    def fake_request(method, url, **kwargs):
        calls.append(method)
        return responses.pop(0)

    monkeypatch.setattr(module, "request_json", fake_request)
    monkeypatch.setattr(module, "download", lambda url, path: path.write_bytes(b"image"))
    output = str(tmp_path / "out.png")
    first = enabled.execute({"prompt": "cat", "output_path": output, "poll_timeout": 0})
    assert not first.success and first.data["resume_job"]["task_id"] == "task_123"
    second = enabled.execute({"resume_job": first.data["resume_job"], "output_path": output})
    assert second.success
    assert calls == ["POST", "GET", "GET"]


def test_pending_task_remains_resumable(monkeypatch, enabled):
    monkeypatch.setattr(module, "request_json", lambda *args, **kwargs: {
        "code": 200, "data": {"status": "pending"}
    })
    job = {"provider": "apimart", "model": "gpt-image-2", "task_id": "task_123"}
    result = enabled.execute({"resume_job": job, "poll_timeout": 0})
    assert not result.success and result.data["resume_job"] == job
    assert "pending" in result.error


@pytest.mark.parametrize("status", ["failed", "cancelled", "unexpected"])
def test_task_errors_keep_resume_id(monkeypatch, enabled, status):
    monkeypatch.setattr(module, "request_json", lambda *args, **kwargs: {
        "code": 200, "data": {"status": status, "error": {"message": "problem"}}
    })
    result = enabled.execute({"resume_job": {"provider": "apimart", "model": "gpt-image-2",
                                                  "task_id": "task_123"}})
    assert not result.success and result.data["resume_job"]["task_id"] == "task_123"


def test_invalid_input_does_not_submit(monkeypatch, enabled):
    monkeypatch.setattr(module, "request_json", lambda *args, **kwargs: pytest.fail("submitted"))
    assert not enabled.execute({"prompt": "cat", "n": 2}).success
    assert not enabled.execute({"prompt": "cat", "resolution": "8k"}).success
    assert not enabled.execute({"prompt": "cat", "image_urls": ["x"] * 16}).success


@pytest.mark.parametrize("code", [400, 401, 402, 429, 500, 503])
def test_submission_error_codes_are_reported(monkeypatch, enabled, code):
    monkeypatch.setattr(module, "request_json", lambda *args, **kwargs: {
        "code": code, "error": {"message": "provider rejected request"}
    })
    result = enabled.execute({"prompt": "cat"})
    assert not result.success and "provider rejected request" in result.error
    assert result.data == {}


def test_expired_url_is_not_downloaded(monkeypatch, enabled):
    monkeypatch.setattr(module, "request_json", lambda *args, **kwargs: {
        "code": 200, "data": {"status": "completed", "result": {"images": [
            {"url": ["https://example.com/image.png"], "expires_at": 1}
        ]}}
    })
    monkeypatch.setattr(module, "download", lambda *args: pytest.fail("downloaded expired URL"))
    result = enabled.execute({"resume_job": {"provider": "apimart", "model": "gpt-image-2",
                                                  "task_id": "task_123"}})
    assert not result.success and "expired" in result.error


def test_local_reference_is_encoded_for_edit(enabled, tmp_path):
    image = tmp_path / "ảnh mẫu.png"
    image.write_bytes(b"\x89PNG\r\n")
    request = enabled.build_request({"prompt": "edit", "image_path": str(image),
                                     "generation_mode": "edit"})
    assert request["image_urls"][0].startswith("data:image/png;base64,")


def test_registry_and_selector_discover_provider(enabled):
    from tools.tool_registry import registry
    from tools.graphics.image_selector import ImageSelector

    registry.ensure_discovered()
    assert registry.get("apimart_image") is not None
    assert "apimart_image" in [tool.name for tool in ImageSelector()._providers()]
