"""Preserve reference roles and ordering across the supported backends."""


def references(inputs):
    frames = []
    first = inputs.get("reference_image_url") or inputs.get("reference_image_path") or inputs.get("image_url")
    last = inputs.get("last_image_url") or inputs.get("last_image_path")
    if last and not first:
        raise ValueError("A last frame requires a first frame")
    if first:
        frames.append(("first_frame", first))
    if last:
        frames.append(("last_frame", last))
    refs = []
    for media in ("image", "video", "audio"):
        if media != "image":
            for kind in ("url", "path"):
                if inputs.get(f"reference_{media}_{kind}"):
                    refs.append((f"reference_{media}", inputs[f"reference_{media}_{kind}"]))
        for kind in ("urls", "paths"):
            items = inputs.get(f"reference_{media}_{kind}", [])
            if not isinstance(items, list):
                raise ValueError("Reference lists must be arrays")
            refs.extend((f"reference_{media}", item) for item in items)
    if frames and refs:
        raise ValueError("Choose frame inputs or multimodal references")
    if any(not isinstance(value, str) or not value.strip() for _, value in frames + refs):
        raise ValueError("Every reference must identify media")
    operation = "image_to_video" if frames else "reference_to_video" if refs else "text_to_video"
    if inputs.get("operation", operation) != operation:
        raise ValueError("Requested operation does not match supplied references")
    return frames + refs
