"""Prepare APIMart keyframes and lock the image files approved for shoot."""
from hashlib import file_digest
from pathlib import Path
from PIL import Image
from tools.base_tool import BaseTool, ToolResult


def image_ref(root, relative):
    root = Path(root).resolve()
    path = (root / relative).resolve()
    name = path.relative_to(root).as_posix()
    with Image.open(path) as image:
        image.verify()
    with path.open("rb") as stream:
        return {"path": name, "sha256": file_digest(stream,"sha256").hexdigest()}


def submit_frame(tasks, *, route, selector, registry, shot, continuity, side, take_id, quote, budget):
    if (route.tool,route.provider,route.host,route.backend) != ("apimart_gpt_image","apimart","apimart","apimart"):
        raise ValueError("Expected approved APIMart image route")
    if side not in ("first","last"):
        raise ValueError("Unknown frame role")
    refs = continuity["references"]
    if set(refs) != set(shot["character_ids"]):
        raise ValueError("Continuity cast differs from shot")
    paths = [str((tasks.progress.directory / path).resolve()) for group in refs.values() for path in group]
    for path in paths:
        Path(path).relative_to(tasks.progress.directory.resolve())
    return tasks.submit(shot_id=shot["shot_id"],take_id=take_id,route=route,selector=selector,registry=registry,
                        inputs={"prompt":f"{side} frame. {shot['storyboard']['prompt']}. Axis: {shot['axis']}",
                                "image_paths":paths,"quoted_cost_usd":quote,"budget_usd":budget})


def lock_frames(project_dir, board, decisions):
    shots = []
    for shot in board["shots"]:
        review = decisions[shot["shot_id"]]
        if review["approved"] is not True:
            raise ValueError("Keyframes require human approval")
        first = image_ref(project_dir,review["first"])
        if shot["difficulty"] == "T" and shots and first != shots[-1]["last"]:
            raise ValueError("Transition must start with the preceding approved end frame")
        shots.append({"scene_id":shot["scene_id"],"shot_id":shot["shot_id"],"first":first,
                      "last":image_ref(project_dir,review["last"])})
    if not shots or len({s["shot_id"] for s in shots}) != len(shots):
        raise ValueError("Expected unique shots")
    return {"shots":shots}


class FilmKeyframes(BaseTool):
    name = "film_keyframes"
    capability = "keyframe_review"
    def execute(self, inputs):
        try:
            return ToolResult(True, lock_frames(inputs["project_dir"],inputs["board"],inputs["decisions"]))
        except (OSError, KeyError, TypeError, ValueError) as exc:
            return ToolResult(False,error=str(exc))
