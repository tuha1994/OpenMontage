import json
from pathlib import Path
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/fork"))
import baseline
import gate
from validate_models import validate


def test_branch_policies_cover_same_16_owners():
    scopes, checks = [
        yaml.safe_load((ROOT / f"config/fork/{name}.yaml").read_text(encoding="utf-8"))["branches"]
        for name in ("branches", "gates")
    ]
    assert len(scopes) == 16 and set(scopes) == set(checks)
    assert checks["feat/eleven"]["tests"] == ["tests/fork/elevenlabs"]
    assert checks["feat/ui"]["npm"] == "studio-film"


def test_baseline_exact_and_recovery():
    entry = {"nodeid": "test_x.py::test_y", "outcome": "skipped", "signature": "missing renderer"}
    data = {"commit": "a" * 40, "exceptions": [entry]}
    fence = chr(96) * 3
    doc = f"{fence}json\n{json.dumps(data)}\n{fence}"
    allowed = baseline.approved(doc, data["commit"])
    assert baseline.summarize([entry], allowed) == ([], [])
    for key in ("nodeid", "outcome", "signature"):
        errors, _ = baseline.summarize([dict(entry, **{key: "changed"})], allowed)
        assert len(errors) == 1
    assert baseline.summarize([dict(entry, outcome="passed")], allowed) == ([], [entry["nodeid"]])
    with pytest.raises(ValueError, match="stale"):
        baseline.approved(doc, "b" * 40)


def test_pytest_subprocess_allowed_failure_and_unexpected_skip(tmp_path, monkeypatch):
    case = tmp_path / "test_example.py"
    case.write_text("import pytest\n\ndef test_one():\n    pytest.skip('missing renderer')\n", encoding="utf-8")
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="pytest gate failed"):
        gate.run_tests([case.name], set())
    gate.run_tests([case.name], {("test_example.py::test_one", "skipped", "missing renderer")})
    case.write_text("def test_one():\n    raise ValueError('message')\n", encoding="utf-8")
    gate.run_tests([case.name], {("test_example.py::test_one", "failure", "ValueError: message")})


def test_model_mapping_validation():
    data = {"default": "sample", "models": {"sample": {"cli": None, "apimart": "fake", "byteplus": None}}}
    validate(data)
    data["models"]["sample"]["cli"] = 42
    with pytest.raises(ValueError, match="invalid"):
        validate(data)
    data["default"] = "unknown"
    with pytest.raises(ValueError, match="default"):
        validate(data)
