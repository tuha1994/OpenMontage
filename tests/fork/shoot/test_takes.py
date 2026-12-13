import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from jsonschema import validate, ValidationError
from tools.fork.shoot.takes import submit_take,dailies
from tools.fork._common.cost import Route


@pytest.mark.parametrize("rank",["D1","D2","D3","D4","D5","T"])
def test_pinned_video_request(tmp_path, rank):
    (tmp_path/"media").write_bytes(b"fixture")
    ref=dict(path="media",sha256=hashlib.sha256(b"fixture").hexdigest())
    tasks=Mock(progress=SimpleNamespace(directory=tmp_path))
    cue=dict(scene_id="1",shot_id="A",character_id="linh",identity_version="v1",delivery="on_screen",audio_path="media",
             m2v={"reference_image_paths":["media"]})
    kw=dict(route=Route("dreamina_video","dreamina","dreamina","cli","fixture"),selector=None,registry=None,
            shot=dict(shot_id="A",scene_id="1",difficulty=rank,character_ids=["linh"],identity_versions={"linh":"v1"},storyboard={"prompt":"station"},axis="east"),
            frames=dict(shot_id="A",scene_id="1",first=ref,last=ref),
            dialogue={"shots":[dict(shot_id="A",scene_id="1",duration_seconds=2.4)],"cues":[cue] if rank=="D1" else []},
            take_id="take",approved_model="other",settings=dict(canvas_project_id="project",quoted_cost_usd=1,budget_usd=1,credit_ceiling=2))
    with pytest.raises(ValueError,match="route"):
        submit_take(tasks,**kw)
    tasks.submit.assert_not_called()
    kw["approved_model"]="fixture"
    kw["settings"]["generation_profile"] = dict(model="fixture", backend="cli",
        mode="m2v" if rank in ("D1", "D3") else "first_last_frame", allowed_durations_seconds=[3])
    if rank=="D3":
        with pytest.raises(ValueError,match="previs"):
            submit_take(tasks,**kw)
        kw["motion_reference"]="media"
    submit_take(tasks,**kw)
    inputs=tasks.submit.call_args.kwargs["inputs"]
    assert inputs["duration"]==3
    assert ("reference_audio_paths" in inputs)==(rank in ("D1","D3"))


def test_selected_takes_schema():
    schema=json.loads((Path(__file__).resolve().parents[3]/"schemas/artifacts/film_takes.schema.json").read_text())
    row={k:"fixture" for k in ("scene_id","shot_id","take_id","task_id","path","reason","revision")}
    progress=Mock()
    progress.selected_takes.return_value=[row]
    result=dailies(progress)
    validate(result,schema)
    del result["takes"][0]["task_id"]
    with pytest.raises(ValidationError):
        validate(result,schema)
