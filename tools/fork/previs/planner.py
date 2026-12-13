"""Convert approved shot timing to frame-accurate Blender camera blocks."""
import math
from tools.base_tool import BaseTool, ToolResult


def plan(board, timing, fps):
    if type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError("Expected integer fps between 1 and 120")
    shots = board["shots"]
    locks = timing["shots"]
    ids = [shot["shot_id"] for shot in shots]
    if not ids or len(set(ids)) != len(ids) or ids != [lock["shot_id"] for lock in locks]:
        raise ValueError("Shot order differs from timing lock")
    elapsed = 0.0
    blocks = []
    for shot, lock in zip(shots, locks):
        duration = lock["duration_seconds"]
        if (shot["scene_id"] != lock["scene_id"] or not math.isfinite(duration) or duration <= 0
                or not math.isclose(lock["start_seconds"], elapsed, abs_tol=1e-6)):
            raise ValueError("Invalid locked shot timing")
        first = round(elapsed * fps) + 1
        elapsed += duration
        last = round(elapsed * fps)
        if first > last:
            raise ValueError("Shot shorter than one frame")
        moving = shot["difficulty"] in ("D3", "D4", "D5", "T")
        blocks.append({"shot_id": shot["shot_id"], "scene_id": shot["scene_id"], "first": first,
                       "last": last, "axis": shot["axis"], "camera_note": shot["aspects"]["camera"],
                       "camera_start": [0, -6, 2], "camera_end": [2 if moving else 0, -6, 2]})
    return {"fps": fps, "blocks": blocks}


class FilmPrevis(BaseTool):
    name = "film_previs"
    capability = "previsualization"
    def execute(self, inputs):
        try:
            return ToolResult(True, plan(inputs["board"], inputs["timing"], inputs.get("fps", 24)))
        except (ValueError, KeyError, TypeError) as exc:
            return ToolResult(False, error=str(exc))
