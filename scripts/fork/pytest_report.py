"""Pytest reporting plugin, loaded only by gate.py; never changes test outcomes."""
import json
import os
from pathlib import Path

from baseline import normalize_failure

_records = []


def _record(report, phase):
    if report.passed:
        if phase == "call":
            _records.append({"nodeid": report.nodeid, "outcome": "passed"})
        return
    if report.skipped:
        reason = report.longrepr[2] if isinstance(report.longrepr, tuple) else str(report.longrepr)
        signature = reason.removeprefix("Skipped: ")
        markers = getattr(report, "keywords", {})
        approved_environment = (
            ("live_api" in markers and signature == "live API test — costs money; set OPENMONTAGE_ALLOW_NETWORK=1 to run")
            or ("requires_blender" in markers and signature == "Blender executable unavailable")
            or ("requires_gpu" in markers and signature == "GPU runtime unavailable")
        )
        outcome = "skipped"
    else:
        crash = getattr(report.longrepr, "reprcrash", None)
        signature = normalize_failure(crash.message if crash else report.longreprtext)
        outcome = "failure" if phase == "call" else "error"
        approved_environment = False
    _records.append({
        "nodeid": report.nodeid, "outcome": outcome,
        "signature": signature, "environment_skip": approved_environment,
    })


def pytest_collectreport(report):
    _record(report, "collect")


def pytest_runtest_logreport(report):
    _record(report, report.when)


def pytest_sessionfinish(session, exitstatus):
    Path(os.environ["FORK_GATE_REPORT"]).write_text(json.dumps(_records), encoding="utf-8")
