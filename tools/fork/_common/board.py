"""Project the current approved timeline into upstream-compatible Backlot artifacts."""
import json

from schemas.artifacts import validate_artifact


def board_artifacts(progress, title, timeline, *, render_runtime):
    """timeline supplies ordered shot_id, text, description and duration_seconds per shot."""
    chosen = {take["shot_id"]: take for take in progress.selected_takes()}
    sections, scenes, assets, decisions, cuts = [], [], [], [], []
    offset = 0.0
    for shot in timeline:
        shot_id = shot["shot_id"]
        if shot_id not in chosen:
            raise ValueError(f"Shot {shot_id} needs an approved take for its current revision")
        take = chosen.pop(shot_id)
        duration = shot["duration_seconds"]
        if duration <= 0:
            raise ValueError("Shot duration must be positive")
        scene_id = take["scene_id"]
        if not scenes or scenes[-1]["id"] != scene_id:
            if any(scene["id"] == scene_id for scene in scenes):
                raise ValueError("Noncontiguous scene in storyboard timeline")
            scenes.append(dict(id=scene_id, type="generated", description=shot["description"],
                               script_section_id=scene_id, start_seconds=offset, end_seconds=offset))
            sections.append(dict(id=scene_id, text="", start_seconds=offset, end_seconds=offset))
        offset += duration
        scenes[-1]["end_seconds"] = sections[-1]["end_seconds"] = offset
        sections[-1]["text"] = (sections[-1]["text"] + " " + shot["text"]).strip()
        route = json.loads(take["route"])
        assets.append(dict(id=take["take_id"], scene_id=scene_id, type="video", path=take["path"],
                           source_tool=route["tool"], provider=route["provider"], model=route["model"],
                           cost_usd=take["cost"]))
        decisions.append(dict(decision_id=f"film-approval-{take['number']}", stage="dailies",
                              category="approval_policy", subject=f"Approved take for {scene_id}/{shot_id}",
                              options_considered=[dict(option_id=take["take_id"], label=take["take_id"],
                                                       score=1, reason=take["reason"])],
                              selected=take["take_id"], reason=take["reason"], user_approved=True))
        cuts.append(dict(id=shot_id, source=str(progress.directory / take["path"]),
                         in_seconds=0, out_seconds=duration))
    artifacts = {
        "script": dict(version="1.0", title=title, total_duration_seconds=offset, sections=sections),
        "scene_plan": dict(version="1.0", scenes=scenes),
        "asset_manifest": dict(version="1.0", assets=assets),
        "decision_log": dict(version="1.0", project_id=progress.directory.name, decisions=decisions),
        "edit_decisions": dict(version="1.0", cuts=cuts, render_runtime=render_runtime),
    }
    for name, value in artifacts.items():
        validate_artifact(name, value)
    return artifacts
