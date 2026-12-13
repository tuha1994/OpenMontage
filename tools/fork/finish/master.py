"""Conform a runtime-rendered picture to its approved mix, review and release."""

import hashlib
import json
import math
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import jsonschema
from tools.video.video_compose import VideoCompose

SCHEMAS = Path(__file__).resolve().parents[3] / "schemas" / "artifacts"
MASTER = "master.mp4"
REPORT = "render_report.json"
REVIEW = "final_review.json"


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _edit_digest(edit):
    encoded = json.dumps(edit, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate(name, document):
    jsonschema.validate(document, _read(SCHEMAS / f"{name}.schema.json"))


def _run(*args, cwd=None):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(result.stderr[-2500:])
    return result


def _qc(path, duration):
    probe = json.loads(_run("ffprobe", "-v", "error", "-show_streams",
                            "-show_format", "-of", "json", path).stdout)
    video, = (s for s in probe["streams"] if s["codec_type"] == "video")
    audio, = (s for s in probe["streams"] if s["codec_type"] == "audio")
    fps = float(Fraction(video["avg_frame_rate"]))
    if (audio["codec_name"], audio["profile"], audio["sample_rate"], audio["channels"]) != (
        "aac", "LC", "48000", 2
    ):
        raise ValueError("Encoded master must contain AAC-LC stereo at 48 kHz")
    tolerance = max(1 / fps, 1024 / 48000) + .001
    for stream in (audio, video):
        if abs(float(stream["duration"]) - duration) > tolerance:
            raise ValueError(f"{stream['codec_type']} duration {stream['duration']}s "
                             f"differs from approved edit {duration}s")
    log = _run("ffmpeg", "-nostdin", "-hide_banner", "-i", path, "-map", "0:a:0",
               "-af", "loudnorm=I=-16:TP=-1:LRA=11:print_format=json",
               "-f", "null", "-").stderr
    metrics = json.loads(log[log.rindex("{"):log.rindex("}") + 1])
    loudness, peak = float(metrics["input_i"]), float(metrics["input_tp"])
    if not (-17 <= loudness <= -15 and math.isfinite(peak) and peak <= -1):
        raise ValueError(f"Encoded master fails web loudness: {loudness} LUFS, {peak} dBTP")
    output = dict(path=MASTER, format="mp4", codec=video["codec_name"], audio_codec="aac",
                  resolution=f"{video['width']}x{video['height']}", fps=fps,
                  duration_seconds=float(video["duration"]), file_size_bytes=path.stat().st_size)
    return output, dict(integrated_lufs=loudness, true_peak_dbtp=peak)


def _local_inputs(edit, inputs, project_root):
    """Resolve approved take IDs and project-relative source paths for VideoCompose."""
    root = Path(project_root).resolve(strict=True)
    manifest = inputs["asset_manifest"]
    sources = {}
    for asset in manifest["assets"]:
        for key in (asset["id"], asset["path"]):
            if key in sources and sources[key] != asset:
                raise ValueError(f"Ambiguous asset in manifest: {key}")
            sources[key] = asset
    resolved = []
    takes = {row["cut_id"]: row["take_id"] for row in edit["metadata"]["timeline"]}
    for cut in edit["cuts"]:
        source = cut["source"]
        if source not in sources:
            raise ValueError(f"Missing cut source in asset manifest: {source}")
        asset = sources[source]
        if takes.get(cut["id"]) != asset["id"]:
            raise ValueError("Cut source does not match its approved take")
        path = (root / asset["path"]).resolve(strict=True)
        if not path.is_relative_to(root):
            raise ValueError("Cut source outside project")
        resolved.append(dict(asset, id=source, path=str(path)))
    return dict(inputs, asset_manifest=dict(manifest, assets=resolved))


def compose_master(edit, sound_plan_path, approved_runtime, approved_edit_version,
                   composer_inputs, destination, *, project_root, lut=None, grain=False, upscale=1):
    """Render the fine edit through VideoCompose, then conform into a fresh version."""
    _validate("edit_decisions", edit)
    meta = edit["metadata"]
    runtime = edit["render_runtime"]
    version_input = dict(edit, metadata={k: v for k, v in meta.items() if k != "edit_version"})
    version = hashlib.sha256(json.dumps(version_input, sort_keys=True, separators=(",", ":"),
                                        allow_nan=False).encode()).hexdigest()
    if version != approved_edit_version or version != meta["edit_version"]:
        raise ValueError("Fine edit differs from its approved version")
    if meta["stage"] != "fine" or runtime != approved_runtime:
        raise ValueError("Expected the fine edit and approved runtime")
    plan_path = Path(sound_plan_path)
    plan = _read(plan_path)
    duration = float(meta["runtime_seconds"])
    if (plan["status"] != "approved" or not plan["review"]["reviewer"].strip()
            or not plan["review"]["note"].strip() or plan["edit_version"] != meta["edit_version"]
            or plan["edit_sha256"] != _edit_digest(edit)
            or not math.isfinite(duration) or duration <= 0
            or not math.isclose(plan["duration_seconds"], duration, abs_tol=1e-6)):
        raise ValueError("Expected the approved sound plan for this exact fine edit")
    root = plan_path.parent.resolve()
    mix = (root / plan["mix"]["path"]).resolve()
    if not mix.is_relative_to(root) or _sha(mix) != plan["mix"]["sha256"]:
        raise ValueError("Approved mix path or SHA-256 mismatch")
    if type(upscale) is not int or upscale not in (1, 2):
        raise ValueError("Supported upscale factors are 1 and 2")
    dest = Path(destination)
    if dest.exists():
        raise FileExistsError(dest)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp).resolve()
        picture = work / "picture.mp4"
        composer = VideoCompose()
        if runtime == "remotion" and not composer._needs_remotion(edit["cuts"]):
            raise ValueError("Approved Remotion runtime unavailable")
        inputs = _local_inputs(edit, composer_inputs, project_root)
        preview_mix = mix
        if runtime == "ffmpeg":
            # The composer's -shortest mux can drop reordered video packets at
            # equal stream lengths. Add a silent tail only to its preview track.
            preview_mix = work / "preview.wav"
            _run("ffmpeg", "-nostdin", "-v", "error", "-i", mix, "-af",
                 "apad=pad_dur=1", "-c:a", "pcm_s16le", preview_mix)
        result = composer.execute(dict(inputs, operation="render", edit_decisions=edit,
                                       audio_path=str(preview_mix), output_path=str(picture)))
        if not result.success:
            raise ValueError(result.error)
        receipt = result.data["final_review"]
        promise = receipt["checks"]["promise_preservation"]
        if (receipt["status"] != "pass" or Path(receipt["output_path"]).resolve() != picture
                or promise.get("runtime_swap_detected") is not False
                or promise.get("render_runtime_used") != runtime):
            raise ValueError("Composer review does not confirm this picture and runtime")
        package = work / "package"
        package.mkdir()
        filters = []
        if lut is not None:
            shutil.copyfile(lut, work / "look.cube")
            filters.append("lut3d=file=look.cube")
        if upscale == 2:
            filters.append("scale=iw*2:ih*2:flags=lanczos")
        if grain:
            filters.append("noise=alls=3:allf=t+u")
        video_args = (["-vf", ",".join(filters), "-c:v", "libx264", "-pix_fmt", "yuv420p"]
                      if filters else ["-c:v", "copy"])
        _run("ffmpeg", "-nostdin", "-v", "error", "-i", picture, "-i", mix,
             "-map", "0:v:0", "-map", "1:a:0", *video_args, "-c:a", "copy",
             "-movflags", "+faststart", package / MASTER, cwd=work)
        output, levels = _qc(package / MASTER, duration)
        report = dict(version="1.0", outputs=[output], final_review_ref=REVIEW,
                      metadata=dict(edit_version=meta["edit_version"], edit_sha256=plan["edit_sha256"],
                                    render_runtime=runtime, mix_sha256=_sha(mix),
                                    master_sha256=_sha(package / MASTER), **levels))
        if report["metadata"]["mix_sha256"] != plan["mix"]["sha256"]:
            raise ValueError("Approved mix changed during compose")
        _validate("render_report", report)
        _write(package / REPORT, report)
        package.rename(dest)
    return report


def _verified_report(folder):
    report = _read(folder / REPORT)
    _validate("render_report", report)
    if (len(report["outputs"]) != 1 or report["outputs"][0]["path"] != MASTER
            or report["metadata"]["master_sha256"] != _sha(folder / MASTER)):
        raise ValueError("Master does not match its render report")
    return report


def _check_review(report, status, checks, issues):
    required = {"visual_spotcheck", "audio_spotcheck", "subtitle_check", "promise_preservation"}
    if not required.issubset(checks):
        raise ValueError("Human inspection is incomplete")
    promise = checks["promise_preservation"]
    flags = {
        "visual_spotcheck": ("black_frames_detected", "broken_overlays", "missing_assets", "unreadable_text"),
        "audio_spotcheck": ("unexpected_silence", "clipping_detected"),
        "promise_preservation": ("silent_downgrade_detected",),
        "subtitle_check": ("timing_drift_detected",),
    }
    if status == "pass" and (
        issues or any(check.get("issues") for check in checks.values())
        or any(checks[group].get(key) for group, keys in flags.items() for key in keys)
        or checks["visual_spotcheck"].get("frames_sampled", 0) < 4
        or checks["audio_spotcheck"].get("mix_intelligible") is not True
        or promise.get("delivery_promise_honored") is not True
        or promise.get("render_runtime_used") != report["metadata"]["render_runtime"]
        or promise.get("runtime_swap_detected") is not False
        or checks["subtitle_check"].get("subtitles_expected") is None
        or checks["subtitle_check"].get("subtitles_expected") and not checks["subtitle_check"].get("subtitles_present")
    ):
        raise ValueError("Unresolved inspection findings block a pass")


def record_review(folder, *, reviewer, note, status, checks, issues=()):
    """Record the human inspection of the final multiplexed master."""
    folder = Path(folder)
    if not reviewer.strip() or not note.strip():
        raise ValueError("Human reviewer and observations are required")
    report = _verified_report(folder)
    out = report["outputs"][0]
    _check_review(report, status, checks, issues)
    tech = dict(valid_container=True, has_audio=True, **{k: out[k] for k in
                ("codec", "resolution", "fps", "duration_seconds", "file_size_bytes")})
    review = dict(version="1.0", output_path=MASTER, status=status,
                  checks={**checks, "technical_probe": tech}, issues_found=list(issues),
                  metadata=dict(reviewer=reviewer, note=note, edit_version=report["metadata"]["edit_version"],
                                master_sha256=report["metadata"]["master_sha256"],
                                render_report_sha256=_sha(folder / REPORT)))
    _validate("final_review", review)
    with TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / REVIEW
        _write(path, review)
        path.replace(folder / REVIEW)
    return review


def deliver(folder, destination):
    """Copy exact reviewed artifacts into a new, atomic local release."""
    folder, dest = Path(folder), Path(destination)
    if dest.exists():
        raise FileExistsError(dest)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        package = Path(tmp) / "delivery"
        package.mkdir()
        for name in (MASTER, REPORT, REVIEW):
            shutil.copyfile(folder / name, package / name)
        report = _verified_report(package)
        review = _read(package / REVIEW)
        _validate("final_review", review)
        _check_review(report, review["status"], review["checks"], review.get("issues_found", []))
        meta = review["metadata"]
        if (review["status"] != "pass" or review["output_path"] != MASTER
                or report.get("final_review_ref") != REVIEW or not meta["reviewer"].strip()
                or not meta["note"].strip() or meta["render_report_sha256"] != _sha(package / REPORT)
                or any(meta[k] != report["metadata"][k] for k in ("edit_version", "master_sha256"))):
            raise ValueError("Delivery requires a human pass for this exact report and master")
        manifest = {name: _sha(package / name) for name in (MASTER, REPORT, REVIEW)}
        _write(package / "delivery_manifest.json", manifest)
        package.rename(dest)
    return manifest
