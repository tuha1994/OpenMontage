"""Offline coverage for async image takes and retry through production entry points."""
import io
import json
from pathlib import Path

import pytest
import requests
from PIL import Image

from tools import tool_registry
from tools.cost_tracker import BudgetExceededError
from tools.fork._common.cost import FilmTasks, OutcomeUnknown, Route
from tools.fork._common.progress import FilmProgress
from tools.fork._common.testing import FakeTransport
from tools.fork.apimart.apimart_gpt_image import ApimartGptImage
from tools.fork.apimart.client import ImageClient
from tools.graphics.image_selector import ImageSelector


BASE = "https://api.example.test/v1"
MODEL = "fixture-image"
KEY = "dummy"
TASKS = json.loads((Path(__file__).parents[1] / "fixtures/apimart/image_tasks.json").read_text())


def response(value):
    result = requests.Response()
    result.status_code = 200
    result._content = value if isinstance(value, bytes) else json.dumps(value).encode()
    result._content_consumed = True
    return result


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("APIMART_BASE_URL", BASE)
    monkeypatch.setenv("APIMART_IMAGE_MODEL", MODEL)
    monkeypatch.setenv("APIMART_API_KEY", KEY)


def submit_inputs(**overrides):
    return dict({"prompt": "A rainy courtyard", "model": MODEL, "request_id": "take-a",
                 "submit_only": True, "budget_usd": 0.2, "quoted_cost_usd": 0.03}, **overrides)


def test_discovery_and_dry_run(monkeypatch):
    registry = tool_registry.ToolRegistry()
    monkeypatch.setattr(registry, "_load_dotenv", lambda: None)
    registry.discover("tools.fork.apimart")
    tool = registry.get("apimart_gpt_image")
    assert tool.get_info()["capability"] == "image_generation"
    assert tool.dry_run(submit_inputs())["would_execute"]
    assert not tool.dry_run({"prompt": "still"})["would_execute"]
    assert not tool.dry_run(submit_inputs(model="other"))["would_execute"]
    monkeypatch.delenv("APIMART_API_KEY")
    assert not tool.dry_run(submit_inputs())["would_execute"]


def test_edit_payload_and_credentials(tmp_path):
    file = tmp_path / "keyframe.png"
    Image.new("RGB", (2, 2)).save(file)
    transport = FakeTransport([response(TASKS["submit"])])
    tool = ApimartGptImage(transport)
    result = tool.execute(submit_inputs(generation_mode="edit", image_path=str(file),
                          image_url="https://refs.example.test/ref", resolution="2k", aspect_ratio="16:9"))
    assert result.success and result.data == {"task_id": "task_demo"}
    method, url, options = transport.calls[0]
    assert (method, url) == ("POST", BASE + "/images/generations")
    assert options["headers"] == {"Authorization": "Bearer " + KEY}
    payload = options["json"].copy()
    urls = payload.pop("image_urls")
    assert urls[0] == "https://refs.example.test/ref" and urls[1].startswith("data:image/png;base64,")
    assert payload == {"model": MODEL, "size": "16:9", "resolution": "2k", "n": 1,
                       "prompt": "A rainy courtyard", "official_fallback": False}


@pytest.mark.parametrize("overrides", [{"model": "other"}, {"submit_only": False}, {"request_id": ""},
    {"quoted_cost_usd": 0}, {"quoted_cost_usd": float("nan")}, {"backend": "other"},
    {"generation_mode": "edit"}, {"image_url": "http://ref.example.test"}, {"resolution": "8k"},
    {"budget_usd": None}, {"budget_usd": 0.01}, {"budget_usd": float("inf")}])
def test_invalid_inputs_prevent_submission(overrides):
    transport = FakeTransport([])
    result = ApimartGptImage(transport).execute(submit_inputs(**overrides))
    assert not result.success and not transport.calls


def test_missing_key_and_error_redaction(monkeypatch, caplog):
    transport = FakeTransport([requests.ConnectionError(f"Bearer {KEY}")])
    tool = ApimartGptImage(transport)
    error = tool.execute(submit_inputs()).error
    assert "transport" in error and KEY not in error + caplog.text
    monkeypatch.delenv("APIMART_API_KEY")
    assert "APIMART_API_KEY" in tool.execute(submit_inputs()).error
    assert len(transport.calls) == 1


def test_poll_timeout_and_terminal_failure(tmp_path):
    transport = FakeTransport([response(TASKS["pending"]), response(TASKS["failed"])])
    clock = iter([0, 0, 0, 2])
    with pytest.raises(TimeoutError):
        ImageClient(transport).wait("task_demo", timeout=1, clock=lambda: next(clock), sleep=lambda _: None)
    tool = ApimartGptImage(transport)
    result = tool.execute({"task_id": "task_demo", "output_path": str(tmp_path / "still.png")})
    assert not result.success and result.data["task_id"] == "task_demo" and "failed" in result.error
    assert [call[0] for call in transport.calls] == ["GET", "GET"]


@pytest.fixture
def film(tmp_path, monkeypatch):
    transport = FakeTransport([])
    tool = ApimartGptImage(transport)
    registry = tool_registry.ToolRegistry()
    registry.register(tool)
    monkeypatch.setattr(registry, "ensure_discovered", lambda: None)
    monkeypatch.setattr(tool_registry, "registry", registry)
    progress = FilmProgress(tmp_path)
    progress.update_shot("seq", "scene", "shot", {"frame": "v1"})
    tasks = FilmTasks(progress, budget_usd=0.05)
    args = dict(shot_id="shot", take_id="take", route=Route(tool.name, "apimart", "apimart", "apimart", MODEL),
                selector=ImageSelector(), registry=registry, inputs={"prompt": "Courtyard", "budget_usd": 0.2, "quoted_cost_usd": 0.03})
    return tool, tasks, args, transport


def test_selector_submit_poll_resume_and_billing(tmp_path, film):
    tool, tasks, args, transport = film
    image = io.BytesIO()
    Image.new("RGB", (2, 2)).save(image, format="PNG")
    transport.responses.extend([response(TASKS["submit"]), response(TASKS["completed"]),
        requests.Timeout("a signed media URL"), response(TASKS["completed"]), response(image.getvalue())])
    task_id = tasks.submit(**args)
    path = tmp_path / "still.png"
    resume = {"task_id": task_id, "output_path": str(path)}
    failed = tool.execute(resume)
    assert not failed.success and failed.data["cost"] == 0.03 and failed.cost_usd is None
    assert not path.exists() and tasks.submit(**args) == task_id
    success = tool.execute({**resume, "billing_currency": "USD"})
    assert success.success and success.cost_usd == 0.03 and path.read_bytes() == image.getvalue()
    tasks.finish("take", task_id, "still.png", success.cost_usd)
    assert [method for method, *_ in transport.calls] == ["POST", "GET", "GET", "GET", "GET"]
    assert all("headers" not in options for _, url, options in transport.calls if url.startswith("https://media."))
    with tasks.progress.transaction() as db:
        assert db.execute("SELECT count(*) FROM takes").fetchone()[0] == 1


def test_ambiguous_submit_is_not_retried(film):
    _, tasks, args, transport = film
    transport.responses.append(requests.Timeout())
    with pytest.raises(OutcomeUnknown):
        tasks.submit(**args)
    with pytest.raises(OutcomeUnknown):
        tasks.submit(**args)
    assert [call[0] for call in transport.calls] == ["POST"]


def test_budget_rejected_before_submit(film):
    _, tasks, args, transport = film
    args["inputs"]["quoted_cost_usd"] = 0.1
    with pytest.raises(BudgetExceededError, match="(?i)budget"):
        tasks.submit(**args)
    assert not transport.calls
