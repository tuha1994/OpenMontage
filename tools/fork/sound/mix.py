"""Build the local stereo release mix using the original recordings and selected cues."""

import hashlib
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError
from tools.base_tool import BaseTool, ToolResult, ToolTier

from schemas.artifacts import load_schema


def schema(name):
    return Draft202012Validator(load_schema(name))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def project_path(root, relative):
    if not isinstance(relative, str) or not relative.strip() or Path(relative).is_absolute():
        raise ValueError("Expected a project-relative path")
    result = (root / relative).resolve()
    result.relative_to(root)
    return result


def finite(value):
    if type(value) not in {int, float} or not math.isfinite(value):
        raise ValueError("Invalid audio time or gain")
    return value


def collect_cues(edit, dialogue, selections):
    metadata = edit["metadata"]
    if metadata["stage"] != "fine" or not metadata["edit_version"]:
        raise ValueError("Sound requires a versioned fine edit")
    runtime = finite(metadata["runtime_seconds"])
    rows = metadata["timeline"]
    if not rows or [r["cut_id"] for r in rows] != [c["id"] for c in edit["cuts"]]:
        raise ValueError("Edit timeline and cuts differ")
    if runtime <= 0 or not math.isclose(rows[-1]["end_seconds"], runtime, abs_tol=1e-6):
        raise ValueError("Fine edit runtime does not match picture")
    shots = {(s["scene_id"], s["shot_id"]) for s in dialogue["shots"]}
    cues = []
    for row in rows:
        shot = row["scene_id"], row["shot_id"]
        if shot not in shots:
            raise ValueError(f"Missing dialogue lock for shot {shot}")
        audio_start, audio_end, trim_in, trim_out = [
            finite(row[key]) for key in ("audio_start_seconds", "audio_end_seconds",
                                         "audio_in_seconds", "audio_out_seconds")]
        if not (0 <= audio_start < audio_end <= runtime + 1e-6 and 0 <= trim_in < trim_out
                and math.isclose(trim_out - trim_in, audio_end - audio_start, abs_tol=1e-6)):
            raise ValueError("Invalid source or timeline audio window")
        for line in dialogue["cues"]:
            if (line["scene_id"], line["shot_id"]) != shot:
                continue
            line_start = finite(line["start_seconds"])
            start = max(line_start, trim_in)
            end = min(line_start + finite(line["duration_seconds"]), trim_out)
            if start < end:
                cues.append(dict(id=f"{row['cut_id']}:{line['dialogue_id']}", kind="dialogue",
                                 scope_id=row["cut_id"], path=line["audio_path"],
                                 start_seconds=audio_start + start - trim_in,
                                 source_in_seconds=start - line_start, duration_seconds=end - start,
                                 gain_db=0))
    for cue in selections:
        if cue["kind"] not in {"sfx", "score"}:
            raise ValueError("Expected selected SFX or sequence score")
        cues.append(dict(cue))
    cue_schema = schema("film_sound_plan").schema["properties"]["cues"]
    Draft202012Validator(cue_schema).validate(cues)
    if len({c["id"] for c in cues}) != len(cues):
        raise ValueError("Duplicate sound cue ID")
    for cue in cues:
        if finite(cue["start_seconds"]) + finite(cue["duration_seconds"]) > runtime + 1e-6:
            raise ValueError("Cue extends beyond the fine edit")
        finite(cue["source_in_seconds"])
        finite(cue["gain_db"])
    return cues


def ffmpeg(args):
    result = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", *args], capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(f"FFmpeg failed: {result.stderr[-1500:]}")
    return result.stderr


def measure(path):
    log = ffmpeg(["-i", str(path), "-af", "loudnorm=I=-16:TP=-2:LRA=11:print_format=json",
                  "-f", "null", "-"])
    stats = json.loads(log[log.rindex("{"):log.rindex("}") + 1])
    if not all(math.isfinite(float(stats[k])) for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")):
        raise ValueError("Cannot master silence or measure finite release loudness")
    return stats


def render_filter_graph(inputs, graph, label, premix):
    prefix = ["-v", "error", *inputs]
    output = [str(graph), "-map", label, "-c:a", "pcm_f32le", str(premix)]
    try:
        ffmpeg([*prefix, "-/filter_complex", *output])
    except ValueError as exc:
        if "Unrecognized option '/filter_complex'" not in str(exc):
            raise
        ffmpeg([*prefix, "-filter_complex_script", *output])


def render(root, cues, runtime, scratch):
    if not cues:
        raise ValueError("No audible cues selected")
    inputs, filters = [], []
    groups = {"dialogue": [], "bed": []}
    for i, cue in enumerate(cues):
        path = project_path(root, cue["path"])
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                                "stream=duration", "-of", "json", str(path)], capture_output=True, check=True)
        streams = json.loads(probe.stdout)["streams"]
        start, length = cue["source_in_seconds"], cue["duration_seconds"]
        if not streams or float(streams[0]["duration"]) + 1 / 48000 < start + length:
            raise ValueError(f"Selected source is shorter than cue {cue['id']}")
        inputs.extend(["-i", str(path)])
        delay = round(cue["start_seconds"] * 48000)
        filters.append(f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,"
                       f"atrim=start={start}:duration={length},asetpts=PTS-STARTPTS,"
                       f"volume={cue['gain_db']}dB,adelay={delay}S:all=1[c{i}]")
        groups["dialogue" if cue["kind"] == "dialogue" else "bed"].append(f"[c{i}]")
    for group, labels in groups.items():
        if labels:
            filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0,"
                           f"apad,atrim=duration={runtime}[{group}]")
    if all(groups.values()):
        filters.extend(["[dialogue]asplit=2[voice][key]",
                        "[bed][key]sidechaincompress=threshold=0.025:ratio=6:attack=15:release=250[ducked]",
                        "[voice][ducked]amix=inputs=2:normalize=0[mix]"])
        label = "[mix]"
    else:
        label = "[dialogue]" if groups["dialogue"] else "[bed]"
    premix = scratch / "premix.wav"
    graph = scratch / "filters.txt"
    graph.write_text(";".join(filters), encoding="utf-8")
    render_filter_graph(inputs, graph, label, premix)
    stats = measure(premix)
    normalizer = ("loudnorm=I=-16:TP=-2:LRA=11:linear=true"
                  f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
                  f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}"
                  f":offset={stats['target_offset']}")
    mix = scratch / "mix.m4a"
    ffmpeg(["-v", "error", "-i", str(premix), "-af", normalizer, "-ar", "48000",
            "-ac", "2", "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "256k", str(mix)])
    release = measure(mix)
    return mix, float(release["input_i"]), float(release["input_tp"])


def build_mix(project_dir, edit, dialogue, selections, mix_path):
    root = Path(project_dir).resolve(strict=True)
    destination = project_path(root, mix_path)
    if destination.suffix.lower() != ".m4a" or destination.exists():
        raise ValueError("Select a new .m4a project path")
    cues = collect_cues(edit, dialogue, selections)
    metadata = edit["metadata"]
    runtime = metadata["runtime_seconds"]
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        path, integrated, peak = render(root, cues, runtime, Path(directory))
        canonical = json.dumps(edit, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        plan = dict(edit_version=metadata["edit_version"], edit_sha256=hashlib.sha256(canonical.encode()).hexdigest(),
                    duration_seconds=runtime, status="draft", cues=cues,
                    mix=dict(path=destination.relative_to(root).as_posix(), sha256=digest(path),
                             codec="aac", sample_rate=48000, channels=2,
                             integrated_lufs=integrated, true_peak_dbtp=peak))
        schema("film_sound_plan").validate(plan)
        os.link(path, destination)
    return plan


def approve_mix(project_dir, plan, reviewer, note):
    validator = schema("film_sound_plan")
    validator.validate(plan)
    if plan["status"] != "draft":
        raise ValueError("Only a draft mix can be approved")
    if digest(project_path(Path(project_dir).resolve(), plan["mix"]["path"])) != plan["mix"]["sha256"]:
        raise ValueError("Mix changed since mastering")
    approved = dict(plan, status="approved", review={"reviewer": reviewer.strip(), "note": note.strip()})
    validator.validate(approved)
    return approved


class FilmSoundMix(BaseTool):
    name = "film_sound_mix"
    tier = ToolTier.ENHANCE
    capability = "sound_mix"
    capabilities = ["sound_mix"]
    dependencies = ["cmd:ffmpeg", "cmd:ffprobe"]
    install_instructions = "Install FFmpeg and ffprobe on PATH."
    input_schema = {"type": "object", "required": ["project_dir", "edit", "dialogue", "selections", "mix_path"]}

    def execute(self, inputs):
        try:
            plan = build_mix(**{key: inputs[key] for key in self.input_schema["required"]})
            return ToolResult(success=True, data=plan, artifacts=[plan["mix"]["path"]])
        except (ValueError, KeyError, TypeError, OSError, ValidationError, subprocess.SubprocessError) as exc:
            return ToolResult(success=False, error=str(exc))
