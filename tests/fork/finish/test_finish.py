import hashlib
import json
import subprocess

import pytest

from styles.playbook_loader import load_playbook
from tools.fork.finish.master import compose_master, deliver, record_review


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *args], check=True)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_playbook():
    assert load_playbook("fork-cinema")["identity"]["category"] == "cinematic"


def test_ffmpeg_smoke(tmp_path):
    image = tmp_path / "source.mp4"
    mix = tmp_path / "mix.m4a"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=160x90:rate=24:duration=3",
           "-c:v", "libx264", image)
    original = digest(image)
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=3",
           "-af", "aformat=channel_layouts=stereo,loudnorm=I=-16:TP=-2:LRA=11",
           "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k", mix)
    lut = tmp_path / "look.cube"
    lut.write_text("LUT_3D_SIZE 2\n0 0 0\n1 0 0\n0 1 0\n1 1 0\n"
                   "0 0 1\n1 0 1\n0 1 1\n1 1 1\n")
    edit = {"version": "1.0", "cuts": [{"source": "source.mp4", "in_seconds": 0,
            "out_seconds": 3, "id": "a"}], "metadata": {"stage": "fine", "runtime_seconds": 3,
            "compose_target": {"width": 160, "height": 90},
            "timeline": [{"cut_id": "a", "take_id": "take-1"}]},
            "render_runtime": "ffmpeg", "renderer_family": "cinematic-trailer"}
    edit_version = hashlib.sha256(json.dumps(edit, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    edit["metadata"]["edit_version"] = edit_version
    plan = {"status": "approved", "review": {"reviewer": "Sound editor", "note": "Auditioned"},
            "edit_version": edit_version, "duration_seconds": 3, "mix": {"path": mix.name,
            "sha256": digest(mix)}, "edit_sha256": hashlib.sha256(json.dumps(
                edit, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}
    plan_path = tmp_path / "film_sound_plan.json"
    plan_path.write_text(json.dumps(plan))
    version = tmp_path / "v2"

    inputs = {"asset_manifest": {"assets": [{"id": "take-1", "path": "source.mp4"}]},
              "proposal_packet": {"production_plan": {"render_runtime": "ffmpeg"}}}

    def compose(**kwargs):
        return compose_master(edit, plan_path, "ffmpeg", edit_version, inputs, version, project_root=tmp_path, **kwargs)

    for overrides in ({"edit_version": "stale"}, {"status": "draft"},
                      {"mix": {"path": mix.name, "sha256": "0" * 64}}):
        plan_path.write_text(json.dumps({**plan, **overrides}))
        with pytest.raises(ValueError):
            compose()
        assert not version.exists()
    plan_path.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="runtime"):
        compose_master(edit, plan_path, "remotion", edit_version, inputs, version, project_root=tmp_path)
    with pytest.raises(ValueError, match="approved version"):
        compose_master(edit, plan_path, "ffmpeg", "stale", inputs, version, project_root=tmp_path)
    report = compose(lut=lut, upscale=2, grain=True)
    assert digest(image) == original
    assert report["outputs"][0]["resolution"] == "320x180"
    assert report["outputs"][0]["fps"] == 30  # upstream FFmpeg composition rate
    assert -17 <= report["metadata"]["integrated_lufs"] <= -15
    assert report["metadata"]["true_peak_dbtp"] <= -1
    release = tmp_path / "release"
    with pytest.raises(FileNotFoundError):
        deliver(version, release)
    checks = {"visual_spotcheck": {"frames_sampled": 4}, "audio_spotcheck": {"mix_intelligible": True},
              "subtitle_check": {"subtitles_expected": False}, "promise_preservation": {
              "render_runtime_used": "ffmpeg", "runtime_swap_detected": False,
              "delivery_promise_honored": True}}
    with pytest.raises(ValueError, match="inspection findings"):
        record_review(version, reviewer="Editor", note="Clipping", status="pass",
                      checks={**checks, "audio_spotcheck": {"mix_intelligible": True, "clipping_detected": True}})
    record_review(version, reviewer="Editor", note="Listen again", status="revise", checks=checks)
    with pytest.raises(ValueError):
        deliver(version, release)
    record_review(version, reviewer="Editor", note="Checked all four beats", status="pass", checks=checks)
    manifest = deliver(version, release)
    assert manifest["master.mp4"] == digest(release / "master.mp4") == digest(version / "master.mp4")
    assert manifest["render_report.json"] == digest(release / "render_report.json")
    with pytest.raises(FileExistsError):
        deliver(version, release)
    report_path = version / "render_report.json"
    report_path.write_bytes(report_path.read_bytes() + b" ")
    with pytest.raises(ValueError):
        deliver(version, tmp_path / "another-release")
    (version / "master.mp4").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Master"):
        deliver(version, tmp_path / "wrong-release")

