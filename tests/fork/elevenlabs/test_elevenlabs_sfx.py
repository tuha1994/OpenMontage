import json
from pathlib import Path

import pytest
import requests

from tools.cost_tracker import BudgetExceededError
from tools.fork._common.cost import FilmTasks, OutcomeUnknown, Route
from tools.fork._common.progress import FilmProgress
from tools.fork._common.testing import FakeTransport
from tools.fork.elevenlabs.elevenlabs_sfx import ElevenLabsSFX
from tools.provider_pricing import PriceQuoteRequired
from tools.tool_registry import ToolRegistry


@pytest.fixture
def cue(monkeypatch, tmp_path):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-elevenlabs-key")
    monkeypatch.setenv("ELEVENLABS_SFX_MODEL", "fixture-model")
    return {"prompt": "Sea against the hull", "output_path": str(tmp_path / "waves.mp3"),
            "quoted_cost_usd": 0.12, "budget_usd": 0.15}


def reply(status=200, body=b"ID3" + bytes(12)):
    headers = Path(__file__).parents[1] / "fixtures/elevenlabs/sound_effect.json"
    response = requests.Response()
    response.status_code = status
    response.headers.update(json.loads(headers.read_text()))
    response._content = body
    response._content_consumed = True
    return response


def test_synchronous_audio_payload_billing_and_discovery(cue):
    registry = ToolRegistry()
    registry.discover()
    assert registry.get("elevenlabs_sfx").get_info()["capability"] == "sound_effects"
    transport = FakeTransport([reply()])
    tool = ElevenLabsSFX(transport)
    inputs = {**cue, "duration_seconds": 2.5, "loop": True, "prompt_influence": 0.2}
    assert tool.dry_run(inputs)["would_execute"]
    assert not transport.calls
    result = tool.execute(inputs)
    assert result.success and result.cost_usd is None
    assert result.data["billed_characters"] == "40"
    assert result.data["estimated_cost_usd"] == 0.12
    assert result.data["task_id"] == "fixture-sfx-request"
    assert Path(result.artifacts[0]).read_bytes() == reply().content
    (method, url, kwargs), = transport.calls
    assert (method, url) == ("POST", "https://api.elevenlabs.io/v1/sound-generation")
    assert kwargs["json"] == {"text": cue["prompt"], "model_id": "fixture-model",
                              "loop": True, "prompt_influence": 0.2, "duration_seconds": 2.5}
    assert kwargs["headers"] == {"xi-api-key": "test-elevenlabs-key"}
    assert kwargs["params"]["output_format"] == "mp3_44100_128"
    assert kwargs["allow_redirects"] is False
    assert not tool.execute(inputs).success
    assert len(transport.calls) == 1


@pytest.mark.parametrize("overrides", [
    {"prompt": " "}, {"loop": 1}, {"duration_seconds": True}, {"duration_seconds": 30.1},
    {"prompt_influence": float("nan")}, {"model": "different"}, {"backend": "other"},
    {"output_path": "effect.wav"}, {"quoted_cost_usd": 0}, {"budget_usd": 0.11},
    {"quoted_cost_usd": float("inf")}, {"budget_usd": None},
])
def test_bad_inputs_rejected_before_charge(cue, overrides):
    transport = FakeTransport([])
    tool = ElevenLabsSFX(transport)
    inputs = {**cue, **overrides}
    assert not tool.dry_run(inputs)["would_execute"]
    assert not tool.execute(inputs).success
    assert not transport.calls


@pytest.mark.parametrize("variable", ["ELEVENLABS_API_KEY", "ELEVENLABS_SFX_MODEL"])
def test_missing_configuration_is_named(cue, monkeypatch, variable):
    monkeypatch.delenv(variable)
    tool = ElevenLabsSFX(FakeTransport([]))
    assert tool.dry_run(cue)["would_execute"] is False
    assert variable in tool.execute(cue).error


@pytest.mark.parametrize("response", [
    requests.Timeout("test-elevenlabs-key"), reply(429, b"test-elevenlabs-key"), reply(302), reply(body=b"")
])
def test_error_never_retries_leaks_secret_or_publishes_audio(cue, response, caplog):
    transport = FakeTransport([response])
    tool = ElevenLabsSFX(transport)
    result = tool.execute(cue)
    assert not result.success
    assert "test-elevenlabs-key" not in result.error + caplog.text
    assert len(transport.calls) == 1
    assert list(Path(cue["output_path"]).parent.iterdir()) == []


def film_submission(cue, transport, budget):
    tool = ElevenLabsSFX(transport)
    registry = ToolRegistry()
    registry.register(tool)
    progress = FilmProgress(Path(cue["output_path"]).parent)
    progress.update_shot("sequence", "scene", "shot", {})
    tasks = FilmTasks(progress, budget_usd=budget)
    route = Route(tool.name, tool.provider, tool.provider, "api", "fixture-model")
    inputs = dict(cue)
    return tasks, dict(shot_id="shot", take_id="take", route=route, inputs=inputs,
                       registry=registry, selector=tool)


@pytest.mark.parametrize("quote, error", [(None, PriceQuoteRequired), (0.12, BudgetExceededError)])
def test_film_budget_stops_before_post(cue, quote, error):
    transport = FakeTransport([])
    tasks, call = film_submission({**cue, "quoted_cost_usd": quote}, transport, budget=0.05)
    with pytest.raises(error):
        tasks.submit(**call)
    assert not transport.calls


def test_film_resume_does_not_regenerate_or_reserve_twice(cue):
    transport = FakeTransport([reply()])
    tasks, call = film_submission(cue, transport, budget=1)
    assert tasks.submit(**call) == tasks.submit(**call) == "fixture-sfx-request"
    tasks.finish("take", "fixture-sfx-request", cue["output_path"], 0.11)
    assert len(transport.calls) == 1
    tracker = json.loads((Path(cue["output_path"]).parent / "cost_log.json").read_text())
    entry, = tracker["entries"]
    assert entry["actual_usd"] == 0.11


def test_film_timeout_holds_take_for_reconciliation(cue):
    transport = FakeTransport([requests.Timeout()])
    tasks, call = film_submission(cue, transport, budget=1)
    for attempt in range(2):
        with pytest.raises(OutcomeUnknown):
            tasks.submit(**call)
    assert len(transport.calls) == 1



@pytest.mark.parametrize("missing", ["quoted_cost_usd", "budget_usd"])
def test_submit_only_with_request_id_requires_quote_and_budget(cue, missing):
    inputs = {**cue, "submit_only": True, "request_id": "take"}
    del inputs[missing]
    transport = FakeTransport([])
    tool = ElevenLabsSFX(transport)
    assert not tool.dry_run(inputs)["would_execute"]
    assert not tool.execute(inputs).success
    assert not transport.calls


@pytest.mark.parametrize("overrides, success", [({}, True), ({"budget_usd": 0}, False), ({"dry_run": "yes"}, False)])
def test_execute_preview_never_submits_or_creates_artifacts(cue, overrides, success):
    transport = FakeTransport([])
    tool = ElevenLabsSFX(transport)
    inputs = {**cue, "dry_run": True, "prompt": "https://fixture.invalid/?signed=secret", **overrides}
    result = tool.execute(inputs)
    assert result.success is success
    assert "signed=secret" not in repr(result)
    assert "test-elevenlabs-key" not in repr(result)
    assert not Path(cue["output_path"]).exists()
    assert not transport.calls
