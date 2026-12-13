"""Build one prompt for the entire take before its provider quote is approved."""
import math


def _seconds(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("Expected finite, nonnegative seconds")
    return value


def _time(value):
    return f"{value:.6f}".rstrip("0").rstrip(".")


def _duration(profile, route, mode, locked):
    if not isinstance(profile, dict) or (profile.get("model"), profile.get("backend"), profile.get("mode")) != (
        route.model, route.backend, mode
    ):
        raise ValueError("Verify the duration profile for the approved model, backend and generation mode")
    allowed = profile.get("allowed_durations_seconds")
    if not isinstance(allowed, list) or not allowed or any(type(n) is not int or n < 1 for n in allowed):
        raise ValueError("Profile must list verified positive whole-second durations")
    valid = [n for n in allowed if n >= locked]
    if not valid:
        raise ValueError("Take exceeds the longest supported duration; reboard at a beat boundary")
    return min(valid)


def plan_take_prompt(route, shot, duration, cues, profile, mode):
    """Return the prompt and billable seconds for a locked take and verified profile."""
    if not _seconds(duration):
        raise ValueError("Timing lock must be positive")
    seconds = _duration(profile, route, mode, duration)
    base = shot["storyboard"]["prompt"] + ". Axis: " + shot["axis"]
    if "beats" not in shot:
        return base, seconds
    beats = shot["beats"]
    if not isinstance(beats, list) or not beats:
        raise ValueError("Expected an ordered beat list")
    if shot["duration_seconds"] != duration:
        raise ValueError("Beat sheet differs from locked timing; review the take before quoting")
    lines = [base, f"Take duration: {seconds}s. Timeline from the start of this clip:"]
    cursor = 0
    for beat in beats:
        start, end = _seconds(beat["start_seconds"]), _seconds(beat["end_seconds"])
        action, camera = beat["action"], beat["camera"]
        if start != cursor or not start < end <= duration:
            raise ValueError("Beats must span the take in order without gaps or overlaps")
        if not all(isinstance(text, str) and text.strip() for text in (action, camera)):
            raise ValueError("Each beat needs visible action and camera direction")
        lines.append(f"{_time(start)}–{_time(end)}s | {action.strip()} | Camera: {camera.strip()}")
        cursor = end
    if cursor != duration:
        raise ValueError("Final beat must end at the locked duration")
    if seconds > duration:
        lines.append(f"{_time(duration)}–{seconds}s | Hold the final composition and pose for the edit.")
    ids = [c["dialogue_id"] for c in cues]
    if len(set(ids)) != len(ids) or set(ids) != set(shot["dialogue_ids"]):
        raise ValueError("Locked cues differ from the approved shot")
    for cue in cues:
        start = _seconds(cue["start_seconds"])
        length = _seconds(cue["duration_seconds"])
        end = start + length
        if (cue["scene_id"] != shot["scene_id"] or not length or end > duration + 1e-9
                or cue["delivery"] not in ("on_screen", "vo", "os")
                or not isinstance(cue["text"], str) or not cue["text"].strip()):
            raise ValueError("Cue differs from the locked dialogue")
        delivery = {"on_screen": "on-screen lip sync", "vo": "voice-over, timing only",
                    "os": "off-screen, timing only"}[cue["delivery"]]
        lines.append(f"{_time(start)}–{_time(end)}s | {cue['character_id']} ({delivery}): {cue['text']}")
    return "\n".join(lines), seconds
