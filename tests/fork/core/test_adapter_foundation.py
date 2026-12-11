from subprocess import CompletedProcess

import pytest
from requests import Response

from tools.fork._common.download import download
from tools.fork._common.env import redact, require_env
from tools.fork._common.polling import poll_task
from tools.fork._common.testing import FakeRunner, FakeTransport


def response(code, body):
    value = Response()
    value.status_code = code
    value._content = body
    value._content_consumed = True
    return value


def test_missing_and_redacted_credential(monkeypatch):
    env_name = "FILM_FIXTURE_CREDENTIAL"
    monkeypatch.delenv(env_name, raising=False)
    with pytest.raises(ValueError, match=env_name):
        require_env(env_name)
    monkeypatch.setenv(env_name, "fixture-only")
    assert redact("failed: fixture-only", require_env(env_name)) == "failed: [redacted]"


def test_download_preserves_previous_file_on_error(tmp_path):
    path = tmp_path / "take.mp4"
    transport = FakeTransport([response(200, b"clip"), response(503, b"temporary failure")])
    assert download(transport, "fixture", path).read_bytes() == b"clip"
    with pytest.raises(RuntimeError, match="503"):
        download(transport, "fixture", path)
    assert path.read_bytes() == b"clip"
    assert len(transport.calls) == 2


def test_polling_bounds_and_fake_runner():
    now = [0]

    def sleep(delay):
        now[0] += delay

    with pytest.raises(TimeoutError):
        poll_task("task", lambda task: (False, None), timeout=2, interval=0.5, clock=lambda: now[0], sleep=sleep)
    assert now == [2]
    assert poll_task("task", lambda task: (True, task)) == "task"
    runner = FakeRunner([CompletedProcess(["mock"], 0)])
    assert runner(["mock"], capture_output=True).returncode == 0
    assert runner.calls == [(("mock",), {"capture_output": True})]
