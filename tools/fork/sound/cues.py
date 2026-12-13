"""Translate approved cue-sheet rows into costed requests for the FilmTasks queue."""

import math
from pathlib import Path

from tools.audio.music_gen import MusicGen
from tools.fork.elevenlabs.elevenlabs_sfx import ElevenLabsSFX
from tools.fork.sound.mix import finite, project_path


def prepare_requests(project_dir, cues, *, runtime_seconds, budget_usd):
    """Price the whole batch before the director can enqueue any individual cue."""
    root = Path(project_dir).resolve(strict=True)
    runtime = finite(runtime_seconds)
    budget = finite(budget_usd)
    if runtime <= 0 or budget < 0:
        raise ValueError("Invalid runtime or sound budget")
    requests = []
    used_ids, used_paths = set(), set()
    for cue in cues:
        cue_id = cue["id"]
        prompt = cue["prompt"].strip()
        scope = cue["scope_id"].strip()
        if not cue_id or not prompt or not scope or cue_id in used_ids:
            raise ValueError("Each cue needs a unique ID, scope and prompt")
        path = project_path(root, cue["path"])
        if path.suffix.lower() != ".mp3" or path.exists() or path in used_paths:
            raise ValueError("Each generated cue needs a fresh MP3 path")
        start, duration = finite(cue["start_seconds"]), finite(cue["duration_seconds"])
        if start < 0 or start + duration > runtime + 1e-6:
            raise ValueError("Cue falls outside edit")
        inputs = dict(prompt=prompt, duration_seconds=duration, output_path=str(path))
        if cue["kind"] == "sfx" and 0.5 <= duration <= 30:
            tool = ElevenLabsSFX()
            inputs.update(quoted_cost_usd=cue["quoted_cost_usd"], budget_usd=budget)
        elif cue["kind"] == "score" and 3 <= duration <= 600:
            tool = MusicGen()
            inputs["force_instrumental"] = True
        else:
            raise ValueError("Unsupported cue type or provider duration")
        estimate = tool.estimate_cost(inputs)
        requests.append(dict(id=cue_id, scope_id=scope, tool=tool.name, inputs=inputs,
                             estimated_cost_usd=estimate))
        used_ids.add(cue_id)
        used_paths.add(path)
    if math.fsum(r["estimated_cost_usd"] for r in requests) > budget:
        raise ValueError("Cue sheet exceeds the sound budget")
    return requests
