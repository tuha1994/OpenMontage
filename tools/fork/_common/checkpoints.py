"""Film-specific checks at the EP checkpoint boundary, layered over upstream gates."""
import json
from pathlib import Path

import jsonschema

from lib.checkpoint import write_checkpoint
from lib.pipeline_loader import load_pipeline_readonly
from schemas.artifacts import SCHEMA_DIR


def _schema(root: Path, name: str):
    if not name.isidentifier():
        raise ValueError(f"Invalid artifact name {name!r}")
    path = root / f"{name}.schema.json"
    if not path.is_file() and root != SCHEMA_DIR:
        path = SCHEMA_DIR / path.name
    return json.loads(path.read_text(encoding="utf-8"))


def check_manifest(manifest, *, skills_dir, registry, schema_dir=SCHEMA_DIR):
    """Resolve the connections a successful YAML schema check cannot verify."""
    produced = set()
    for stage in manifest["stages"]:
        director = skills_dir / (stage["skill"] + ".md")
        if not director.is_file():
            raise ValueError(f"Missing director {director}")
        for tool in stage.get("tools_available", []):
            if registry.get(tool) is None:
                raise ValueError(f"Unregistered tool {tool}")
        missing = set(stage.get("required_artifacts_in", [])) - produced
        if missing:
            raise ValueError(f"No producer for {sorted(missing)}")
        for name in stage.get("produces", []):
            schema = _schema(schema_dir, name)
            jsonschema.validators.validator_for(schema).check_schema(schema)
            produced.add(name)


def write_film_checkpoint(pipeline_dir, project_id, stage, status, artifacts, *,
                          pipeline_type="ai-film", schema_dir=SCHEMA_DIR, **kwargs):
    manifest = load_pipeline_readonly(pipeline_type)
    definition = next((entry for entry in manifest["stages"] if entry["name"] == stage), None)
    if definition is None:
        raise ValueError(f"Undeclared film stage {stage}")
    if status in {"completed", "awaiting_human"}:
        missing = set(definition.get("produces", [])) - artifacts.keys()
        if missing:
            raise ValueError(f"Missing required artifacts: {sorted(missing)}")
    for name, value in artifacts.items():
        jsonschema.validate(value, _schema(schema_dir, name))
    if pipeline_type == "ai-film" and stage == "proposal" and status == "completed":
        runtime = artifacts["film_pitch"]["render_runtime"]
        plan = artifacts["proposal_packet"]["production_plan"]
        decisions = [d for d in artifacts["decision_log"]["decisions"]
                     if d["category"] == "render_runtime_selection"]
        if (plan.get("render_runtime") != runtime or not decisions
                or decisions[-1]["selected"] != runtime or not decisions[-1].get("user_approved")):
            raise ValueError("Pitch, proposal and approved runtime decision must agree")
    return write_checkpoint(pipeline_dir, project_id, stage, status, artifacts,
                            pipeline_type=pipeline_type, **kwargs)
