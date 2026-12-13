import json
from pathlib import Path
import shutil
import subprocess

import pytest

from tools.fork.previs.planner import plan


def sample():
    shot = {"scene_id":"12","shot_id":"A","difficulty":"D3","axis":"east","aspects":{"camera":"track"}}
    return {"shots":[shot]}, {"shots":[dict(scene_id="12",shot_id="A",start_seconds=0,duration_seconds=0.1)]}


def test_camera_path_and_lock():
    board, timing = sample()
    block = plan(board,timing,24)["blocks"][0]
    assert (block["first"],block["last"]) == (1,2)
    assert block["camera_start"] != block["camera_end"]
    timing["shots"][0]["start_seconds"] = 1
    with pytest.raises(ValueError):
        plan(board,timing,24)


@pytest.mark.requires_blender
def test_headless_animatic(tmp_path):
    blender = shutil.which("blender")
    if not blender:
        pytest.skip("Blender unavailable")
    script = Path(__file__).resolve().parents[3] / "blender_scripts/fork/previs.py"
    data = tmp_path / "plan.json"
    data.write_text(json.dumps(plan(*sample(),24)), encoding="utf-8")
    out = tmp_path / "render"
    subprocess.run([blender,"-b","--python-exit-code","1","--python",str(script),"--",str(data),str(out)],
                   check=True, timeout=180)
    assert (out/"blockout.blend").is_file()
    assert len(list(out.glob("frame-*.png"))) == 2
    assert (out/"animatic.mp4").stat().st_size > 0
