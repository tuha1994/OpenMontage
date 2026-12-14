from pathlib import Path

from lib.checkpoint import _stage_requires_approval, get_pipeline_stages
from lib.pipeline_loader import list_pipelines, load_pipeline
from styles.playbook_loader import load_playbook
from tools.fork._common.checkpoints import check_manifest
from tools.tool_registry import ToolRegistry


ROOT = Path(__file__).resolve().parents[3]
STAGES = [
    "research", "proposal", "story", "screenplay", "bible", "shotlist", "previs",
    "voice", "keyframes", "shoot", "dailies", "cut", "sound", "finish",
    "compose", "qc", "deliver",
]


def test_production_pipeline_resolves_directors_tools_and_artifacts():
    assert "ai-film" in list_pipelines()
    manifest = load_pipeline("ai-film")
    assert get_pipeline_stages("ai-film") == STAGES
    skills = ROOT / "skills"
    for name in [manifest["orchestration"]["skill"], *manifest["required_skills"]]:
        assert (skills / (name + ".md")).is_file(), name
    for playbook in manifest["compatible_playbooks"]["recommended"]:
        assert load_playbook(playbook)
    registry = ToolRegistry()
    registry.discover()
    check_manifest(manifest, skills_dir=skills, registry=registry)


def test_human_gates_bind_creative_and_delivery_decisions():
    for stage in ("proposal", "screenplay", "bible", "shotlist", "previs", "voice",
                  "keyframes", "dailies", "cut", "sound", "qc", "deliver"):
        assert _stage_requires_approval("ai-film", stage) is True, stage


def test_final_mix_and_review_reach_their_consumers():
    stages = {s["name"]: s for s in load_pipeline("ai-film")["stages"]}
    for source, target, artifact in [
        ("proposal", "compose", "proposal_packet"),
        ("voice", "shoot", "film_dialogue"),
        ("keyframes", "shoot", "film_keyframes"),
        ("dailies", "cut", "film_takes"),
        ("cut", "sound", "edit_decisions"),
        ("sound", "finish", "film_sound_plan"),
        ("sound", "compose", "film_sound_plan"),
        ("finish", "compose", "decision_log"),
        ("compose", "qc", "render_report"),
        ("compose", "deliver", "render_report"),
        ("qc", "deliver", "final_review"),
    ]:
        assert artifact in stages[source]["produces"]
        assert artifact in stages[target]["required_artifacts_in"]
