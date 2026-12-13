from pathlib import Path
import json
from types import SimpleNamespace
from unittest.mock import Mock

from jsonschema import validate, ValidationError
from PIL import Image
import pytest
from tools.fork.keyframes.frames import lock_frames, submit_frame
from tools.fork._common.cost import Route


def test_lock_and_transition(tmp_path):
    for n in ("a","b"):
        Image.new("RGB",(2,2), "red" if n=="a" else "blue").save(tmp_path/f"{n}.png")
    board={"shots":[dict(scene_id="1",shot_id="A",difficulty="D1"),dict(scene_id="1",shot_id="B",difficulty="T")]}
    decisions={k:dict(approved=True,first="a.png",last="b.png") for k in ("A","B")}
    with pytest.raises(ValueError,match="Transition"):
        lock_frames(tmp_path,board,decisions)
    decisions["B"]["first"]="b.png"
    result=lock_frames(tmp_path,board,decisions)
    schema=json.loads((Path(__file__).resolve().parents[3]/"schemas/artifacts/film_keyframes.schema.json").read_text())
    validate(result,schema)
    result["shots"][0]["first"]["sha256"]="invalid"
    with pytest.raises(ValidationError):
        validate(result,schema)


def test_quoted_frame_submit(tmp_path):
    tasks=Mock(progress=SimpleNamespace(directory=tmp_path))
    route=Route("apimart_gpt_image","apimart","apimart","apimart","fixture")
    submit_frame(tasks,route=route,selector=None,registry=None,shot=dict(shot_id="A",character_ids=["linh"],
                 storyboard={"prompt":"station"},axis="east"),continuity={"references":{"linh":["linh.png"]}},
                 side="first",take_id="frame-1",quote=0.1,budget=1)
    assert tasks.submit.call_args.kwargs["inputs"]["image_paths"] == [str(tmp_path/"linh.png")]
    assert tasks.submit.call_args.kwargs["take_id"]=="frame-1"
