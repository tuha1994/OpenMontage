"""Build pinned Dreamina takes and publish selections from the production ledger."""
from hashlib import file_digest
import math
from pathlib import Path
from tools.base_tool import BaseTool, ToolResult
from tools.fork.shoot.prompt import plan_take_prompt


def local_file(root, value, digest=None):
    root = Path(root).resolve()
    path = (root / value).resolve()
    path.relative_to(root)
    if not path.is_file():
        raise ValueError("Missing shot reference")
    if digest:
        with path.open("rb") as stream:
            if file_digest(stream,"sha256").hexdigest() != digest:
                raise ValueError("Approved frame changed")
    return str(path)


def submit_take(tasks, *, route, selector, registry, shot, frames, dialogue, take_id,
                approved_model, settings, motion_reference=None):
    if ((route.tool,route.provider,route.host,route.backend) != ("dreamina_video","dreamina","dreamina","cli")
            or route.model != approved_model):
        raise ValueError("Requested route differs from approved Dreamina route")
    rank = shot["difficulty"]
    if rank not in ("D1","D2","D3","D4","D5","T"):
        raise ValueError("Unknown shot difficulty")
    if (frames["shot_id"],frames["scene_id"]) != (shot["shot_id"],shot["scene_id"]):
        raise ValueError("Keyframes belong to a different shot")
    root = tasks.progress.directory
    first,last = [local_file(root,frames[key]["path"],frames[key]["sha256"]) for key in ("first","last")]
    timing = next((s for s in dialogue["shots"] if s["shot_id"]==shot["shot_id"] and s["scene_id"]==shot["scene_id"]),None)
    if timing is None:
        raise ValueError("Missing timing lock")
    duration = timing["duration_seconds"]
    if type(duration) not in (float, int) or not math.isfinite(duration) or duration <= 0:
        raise ValueError("Invalid timing lock")
    inputs = {k:settings[k] for k in ("canvas_project_id","quoted_cost_usd","budget_usd","credit_ceiling")}
    locked_cues = [c for c in dialogue["cues"] if c["shot_id"] == shot["shot_id"]]
    cues = [c for c in locked_cues if c["delivery"] == "on_screen"]
    if cues or rank=="D3":
        images=[first]
        audio=[]
        for cue in cues:
            if cue["scene_id"]!=shot["scene_id"] or cue["character_id"] not in shot["character_ids"]:
                raise ValueError("On-screen cue differs from the approved shot")
            if cue["identity_version"] != shot["identity_versions"][cue["character_id"]]:
                raise ValueError("Dialogue identity differs from the approved shot")
            images.extend(local_file(root,p) for p in cue["m2v"]["reference_image_paths"])
            audio.append(local_file(root,cue["audio_path"]))
        inputs.update(reference_image_paths=list(dict.fromkeys(images)),reference_audio_paths=audio)
        if rank=="D3":
            if not motion_reference:
                raise ValueError("D3 requires approved previs motion")
            inputs["reference_video_paths"]=[local_file(root,motion_reference)]
    else:
        inputs.update(reference_image_path=first,last_image_path=last)
    mode = "m2v" if cues or rank == "D3" else "first_last_frame"
    profile = shot.get("generation_profile", settings.get("generation_profile"))
    if "generation_profile" in settings and profile != settings["generation_profile"]:
        raise ValueError("Requested generation profile differs from board")
    if profile is None and "beats" not in shot:
        # FilmTasks verifies revision, route and payload on replay. A pending or
        # completed legacy entry can be reconciled without commissioning a new take.
        with tasks.progress.transaction() as db:
            known = db.execute("SELECT 1 FROM takes WHERE take_id=?", (take_id,)).fetchone()
        if not known:
            raise ValueError("A verified generation profile is required for a new take")
        prompt = shot["storyboard"]["prompt"] + ". Axis: " + shot["axis"]
        seconds = math.ceil(duration)
    else:
        prompt, seconds = plan_take_prompt(route, shot, duration, locked_cues, profile, mode)
        if ("beats" in shot or seconds > math.ceil(duration) or "quoted_duration_seconds" in settings):
            quoted = settings.get("quoted_duration_seconds")
            if type(quoted) is not int or quoted != seconds:
                raise ValueError("Approve the quote for the full generated duration")
    inputs.update(prompt=prompt, duration=seconds)
    return tasks.submit(shot_id=shot["shot_id"],take_id=take_id,route=route,selector=selector,
                        registry=registry,inputs=inputs)


def dailies(progress):
    keys=("scene_id","shot_id","take_id","task_id","path","reason","revision")
    rows=[{k:row[k] for k in keys} for row in progress.selected_takes()]
    if not rows:
        raise ValueError("No completed take has a current approval")
    return {"takes":rows}


class FilmDailies(BaseTool):
    name="film_dailies"
    capability="take_review"
    def execute(self, inputs):
        from tools.fork._common.progress import FilmProgress
        try:
            folder=Path(inputs["project_dir"])
            if not (folder/"film-progress.sqlite3").is_file():
                raise ValueError("Missing film progress ledger")
            return ToolResult(True,dailies(FilmProgress(folder)))
        except (KeyError,ValueError,OSError) as exc:
            return ToolResult(False,error=str(exc))
