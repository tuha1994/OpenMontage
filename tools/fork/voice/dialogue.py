"""Build the dialogue timing lock from recorded WAV takes and the approved board."""

import hashlib
import json
import math
import wave
from pathlib import Path

from tools.base_tool import BaseTool, ToolResult, ToolTier


def tts_request(line, casting, output_path):
    """Build inputs for the upstream elevenlabs_tts tool; the caller owns submission."""
    voice = casting[line["character_id"]]
    if not all(isinstance(voice.get(key), str) and voice[key].strip() for key in ("voice_id", "model_id")):
        raise ValueError("Select a voice and model before recording")
    if Path(output_path).suffix.lower() != ".wav":
        raise ValueError("A PCM WAV output path is required")
    return {"text": line["text"], "model_id": voice["model_id"], "voice_id": voice["voice_id"],
            "output_path": str(output_path), "output_format": "pcm_24000", "with_timestamps": True}


def project_file(root, value):
    path = (root / value).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("A recording or reference is missing from the project")
    return path


def seconds(value):
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
        raise ValueError("Expected a finite nonnegative time")
    return value


def recording(root, line, cast, receipt):
    if receipt["provider"] != "elevenlabs" or any(
        receipt[key] != cast[approved] for key, approved in (("model", "model_id"), ("voice_id", "voice_id"))
    ):
        raise ValueError("Recording differs from the approved cast or provider")
    audio = project_file(root, receipt["output"])
    with wave.open(str(audio), "rb") as wav:
        duration = wav.getnframes() / wav.getframerate()
    alignment = project_file(root, receipt["alignment_path"])
    if alignment != audio.with_name(audio.name + ".alignment.json"):
        raise ValueError("Alignment belongs to a different recording")
    saved = json.loads(alignment.read_text(encoding="utf-8"))
    words = saved["words"]
    if not words or saved["text"] != line["text"] or words != receipt["word_timestamps"]:
        raise ValueError("Recording alignment differs from the approved line")
    previous = 0
    for word in words:
        start, end = seconds(word["start"]), seconds(word["end"])
        if not word["word"].strip() or not previous <= start <= end <= duration + 0.001:
            raise ValueError("Invalid word timestamp in the recording")
        previous = end
    if duration <= 0:
        raise ValueError("Recording contains no audio")
    return {"audio_path": audio.relative_to(root).as_posix(), "duration_seconds": duration,
            "voice_id": cast["voice_id"], "model_id": cast["model_id"], "words": words}


def visual_reference(root, character):
    if character["approved"] is not True or not character["references"]:
        raise ValueError("On-screen dialogue requires an approved character reference")
    ref = character["references"][0]
    path = project_file(root, ref["path"])
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if digest != ref["sha256"]:
        raise ValueError("Character reference changed after approval")
    return path.relative_to(root).as_posix()


def build_dialogue(project_dir, screenplay, board, bible, casting, recordings):
    root = Path(project_dir).resolve()
    lines = {}
    for scene in screenplay["scenes"]:
        for line in scene["dialogue"]:
            key = line["dialogue_id"]
            if key in lines:
                raise ValueError("Duplicate screenplay dialogue ID")
            lines[key] = (scene["scene_id"], line)
    characters = {c["character_id"]: c for c in bible["characters"]}
    if len(characters) != len(bible["characters"]):
        raise ValueError("Duplicate character ID in the bible")
    if not board["shots"]:
        raise ValueError("Select at least one shot before locking timing")
    seen_shots, seen_lines = set(), set()
    cues, shots = [], []
    elapsed = 0
    for shot in board["shots"]:
        shot_id, scene_id = shot["shot_id"], shot["scene_id"]
        if shot_id in seen_shots:
            raise ValueError("Duplicate shot ID")
        seen_shots.add(shot_id)
        planned = seconds(shot["duration_seconds"])
        if not planned:
            raise ValueError("Shot duration must be positive")
        cursor = 0
        previous_start = None
        windows = {w["dialogue_id"]: seconds(w["start_seconds"]) for w in shot.get("dialogue_windows", [])}
        for key in shot["dialogue_ids"]:
            source_scene, line = lines[key]
            if key in seen_lines or source_scene != scene_id:
                raise ValueError("Dialogue must belong to exactly one shot in its scene")
            seen_lines.add(key)
            character_id, delivery = line["character_id"], line["delivery"]
            if delivery not in {"on_screen", "vo", "os"}:
                raise ValueError("Unknown dialogue delivery")
            cue = recording(root, line, casting[character_id], recordings[key])
            if line.get("dual") and previous_start is None:
                raise ValueError("Dual dialogue needs its preceding line in the same shot")
            start = (previous_start if line.get("dual") else
                     max(cursor, windows.get(key, 0)))
            previous_start = start
            cue.update(dialogue_id=key, character_id=character_id, delivery=delivery, text=line["text"],
                       scene_id=scene_id, shot_id=shot_id, start_seconds=start)
            if delivery == "on_screen":
                if character_id not in shot["character_ids"]:
                    raise ValueError("On-screen speaker missing from the shot")
                character = characters[character_id]
                if shot["identity_versions"][character_id] != character["identity_version"]:
                    raise ValueError("Board pins a different character identity version")
                cue["identity_version"] = character["identity_version"]
                reference = visual_reference(root, character)
                cue["m2v"] = {"reference_image_paths": [reference], "reference_audio_paths": [cue["audio_path"]]}
            cues.append(cue)
            cursor = max(cursor, start + cue["duration_seconds"])
        duration = max(planned, cursor)
        if duration > seconds(board["model_max_duration_seconds"]) + 1e-9:
            raise ValueError(f"Reboard shot {shot_id}: recorded dialogue exceeds the model duration limit")
        shots.append({"shot_id": shot_id, "scene_id": scene_id, "start_seconds": elapsed,
                      "duration_seconds": duration, "planned_duration_seconds": planned})
        elapsed += duration
    if seen_lines != lines.keys():
        raise ValueError("Board does not cover every screenplay line")
    return {"shots": shots, "cues": cues, "duration_seconds": elapsed}


class FilmDialogueTiming(BaseTool):
    name = "film_dialogue_timing"
    tier = ToolTier.VOICE
    capability = "dialogue_timing"
    capabilities = ["dialogue_timing"]
    input_schema = {"type": "object", "required": [
        "project_dir", "screenplay", "board", "bible", "casting", "recordings"
    ]}

    def execute(self, inputs):
        try:
            artifact = build_dialogue(**{k: inputs[k] for k in self.input_schema["required"]})
            return ToolResult(success=True, data=artifact)
        except (KeyError, TypeError, ValueError, OSError, EOFError, wave.Error) as exc:
            return ToolResult(success=False, error=str(exc))
