"""Build versioned edit decisions in the upstream artifact format."""
from itertools import groupby
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess

from jsonschema import ValidationError

from schemas.artifacts import validate_artifact
from tools.base_tool import BaseTool, ToolResult


PACING = {"action": (1.5, 3.5), "dialogue": (3, 7), "suspense": (4, 10)}
PREVIOUS = {"assembly": None, "rough": "assembly", "fine": "rough"}


def seconds(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("Expected nonnegative finite seconds")
    return value


def video_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-select_streams", "v:0",
         "-show_entries", "stream=duration", "-of", "json", str(path)],
        capture_output=True, check=True, timeout=30,
    )
    streams = json.loads(result.stdout)["streams"]
    if not streams:
        raise ValueError("Approved take has no video stream")
    return seconds(float(streams[0]["duration"]))


def fingerprint(edit):
    metadata = {k: v for k, v in edit["metadata"].items() if k != "edit_version"}
    data = json.dumps({**edit, "metadata": metadata}, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode()
    return sha256(data).hexdigest()


def check_previous(previous, stage, runtime):
    prior_stage = PREVIOUS[stage]
    if prior_stage is None:
        if previous is not None:
            raise ValueError("Assembly starts a new edit")
        return
    if not previous or previous["metadata"]["stage"] != prior_stage:
        raise ValueError(f"{stage} requires a {prior_stage} cut")
    if fingerprint(previous) != previous["metadata"]["edit_version"]:
        raise ValueError("Previous edit version differs from its content")
    if previous["render_runtime"] != runtime:
        raise ValueError("Approved render runtime changed")


def pacing_warnings(rows):
    warnings = []
    for (scene, pace), run in groupby(rows, key=lambda row: (row["scene_id"], row["pacing"])):
        segment = list(run)
        start, end = segment[0]["start_seconds"], segment[-1]["end_seconds"]
        average = (end - start) / len(segment)
        low, high = PACING[pace]
        if not low <= average <= high:
            warnings.append(dict(kind="average_shot_length", scene_id=scene,
                                 pacing=pace, average_seconds=round(average, 6),
                                 start_seconds=start, end_seconds=end))
    for row in rows:
        points = [row["start_seconds"], *row["change_points_seconds"], row["end_seconds"]]
        for start, end in zip(points, points[1:]):
            if end - start > 8 and not row["hold_reason"]:
                warnings.append(dict(kind="unexplained_hold", cut_id=row["cut_id"],
                                     start_seconds=start, end_seconds=end))
    return warnings


def production_plan(proposal_packet, film_pitch, decision_log):
    plan = {}
    if proposal_packet is not None:
        if proposal_packet["approval"]["status"] not in ("approved", "approved_with_changes"):
            raise ValueError("An approved proposal is required")
        plan = dict(proposal_packet["production_plan"])
    if film_pitch is not None:
        validate_artifact("film_pitch", film_pitch)
        validate_artifact("decision_log", decision_log)
        decisions = [d for d in decision_log["decisions"]
                     if d["category"] == "render_runtime_selection" and d.get("user_approved")]
        runtime = film_pitch["render_runtime"]
        if not decisions or decisions[-1]["selected"] != runtime:
            raise ValueError("Pitch renderer needs a matching human-approved runtime decision")
        if plan and plan["render_runtime"] != runtime:
            raise ValueError("Pitch and proposal disagree about render runtime")
        plan["render_runtime"] = runtime
        families = [d["selected"] for d in decision_log["decisions"]
                    if d["category"] == "renderer_family_selection" and d.get("user_approved")]
        if families:
            if "renderer_family" in plan and plan["renderer_family"] != families[-1]:
                raise ValueError("Pitch and proposal disagree about renderer family")
            plan["renderer_family"] = families[-1]
    if not plan:
        raise ValueError("Provide the approved film pitch or proposal")
    if not plan.get("renderer_family"):
        raise ValueError("Compose requires a renderer family selected at pitch")
    return plan


def build_edit(project_dir, film_takes, selections, stage, previous=None, film_pitch=None,
               decision_log=None, proposal_packet=None, bespoke=None):
    """Selections are in editorial order. All source timing is local to each approved take."""
    root = Path(project_dir).resolve(strict=True)
    validate_artifact("film_takes", film_takes)
    plan = production_plan(proposal_packet, film_pitch, decision_log)
    if stage not in PREVIOUS or not selections:
        raise ValueError("Expected a nonempty assembly, rough or fine cut")
    check_previous(previous, stage, plan["render_runtime"])
    takes = {item["shot_id"]: item for item in film_takes["takes"]}
    if len(takes) != len(film_takes["takes"]):
        raise ValueError("Multiple approved takes for one shot")
    selected_ids = [item["shot_id"] for item in selections]
    if stage == "assembly" and set(selected_ids) != set(takes):
        raise ValueError("Assembly must include every approved shot")
    cuts, timeline, media_durations = [], [], {}
    cut_ids = set()
    offset = 0
    for selection in selections:
        shot_id = selection["shot_id"]
        take = takes[shot_id]
        cut_id = selection.get("cut_id", shot_id)
        if not isinstance(cut_id, str) or not cut_id.strip() or cut_id in cut_ids:
            raise ValueError("Duplicate or empty cut ID")
        cut_ids.add(cut_id)
        path = (root / take["path"]).resolve(strict=True)
        source = path.relative_to(root).as_posix()
        if source not in media_durations:
            media_durations[source] = video_duration(path)
        start = seconds(selection.get("in_seconds", 0))
        end = seconds(selection.get("out_seconds", media_durations[source]))
        if not start < end <= media_durations[source]:
            raise ValueError("Trim outside approved source")
        duration = round(end - start, 6)
        pace = selection["pacing"]
        if pace not in PACING or duration <= 0:
            raise ValueError("Invalid pacing group or empty cut")
        finish = round(offset + duration, 6)
        changes = [seconds(value) for value in selection.get("change_points_seconds", [])]
        if any(not start < value < end for value in changes) or sorted(set(changes)) != changes:
            raise ValueError("Change points must increase within the source trim")
        reason = selection.get("hold_reason", "")
        if not isinstance(reason, str):
            raise ValueError("Hold reason must be text")
        row = dict(cut_id=cut_id, scene_id=take["scene_id"], shot_id=shot_id, take_id=take["take_id"],
                   revision=take["revision"], start_seconds=offset, end_seconds=finish,
                   audio_start_seconds=offset, audio_end_seconds=finish, audio_in_seconds=start,
                   audio_out_seconds=end, pacing=pace, hold_reason=reason.strip(),
                   change_points_seconds=[round(offset + value - start, 6) for value in changes])
        cut = dict(id=cut_id, source=source, in_seconds=start, out_seconds=end)
        join = selection.get("join", {"type": "cut"})
        kind = join["type"]
        if kind != "cut" and not timeline:
            raise ValueError("First cut cannot have an incoming transition")
        if kind in ("J", "L"):
            delta = seconds(join["duration_seconds"])
            if not delta:
                raise ValueError("Split edit needs positive duration")
            shift = -delta if kind == "J" else delta
            incoming = round(start + shift, 6)
            outgoing = round(timeline[-1]["audio_out_seconds"] + shift, 6)
            if (not 0 <= incoming < end or not timeline[-1]["audio_in_seconds"] < outgoing
                    <= media_durations[cuts[-1]["source"]]):
                raise ValueError("Split edit exceeds source handles")
            audio_edge = round(offset + shift, 6)
            timeline[-1].update(audio_end_seconds=audio_edge, audio_out_seconds=outgoing)
            row.update(audio_start_seconds=audio_edge, audio_in_seconds=incoming)
        elif kind == "match":
            if not isinstance(join.get("reason"), str) or not join["reason"].strip():
                raise ValueError("Match cut needs a visual match reason")
            cut.update(transition_in="cut", reason=join["reason"])
        elif kind != "cut":
            raise ValueError("Unknown editorial transition")
        row["join"] = dict(join)
        cuts.append(cut)
        timeline.append(row)
        offset = finish
    if previous:
        approvals = {(r["shot_id"], r["take_id"], r["revision"]) for r in previous["metadata"]["timeline"]}
        if any((r["shot_id"], r["take_id"], r["revision"]) not in approvals for r in timeline):
            raise ValueError("New or changed approved take requires a new assembly")
    metadata = dict(stage=stage, runtime_seconds=offset, timeline=timeline,
                    pacing_warnings=pacing_warnings(timeline), review_required=True,
                    parent_edit_version=previous["metadata"]["edit_version"] if previous else None)
    edit = dict(version="1.0", cuts=cuts, render_runtime=plan["render_runtime"], metadata=metadata)
    for key in ("renderer_family", "composition_mode"):
        if key in plan:
            edit[key] = plan[key]
    if edit.get("composition_mode") == "atelier":
        if not bespoke:
            raise ValueError("The approved atelier composition needs its bespoke entry")
        edit["bespoke"] = {**bespoke, "art_direction": plan["art_direction"]}
    metadata["edit_version"] = fingerprint(edit)
    validate_artifact("edit_decisions", edit)
    return edit


class FilmCut(BaseTool):
    name = "film_cut"
    capability = "film_edit"
    description = "Build assembly, rough and fine edits from approved local takes."

    def execute(self, inputs):
        try:
            return ToolResult(True, build_edit(**inputs))
        except (KeyError, TypeError, ValueError, OSError, ValidationError, subprocess.SubprocessError) as exc:
            return ToolResult(False, error=str(exc))
