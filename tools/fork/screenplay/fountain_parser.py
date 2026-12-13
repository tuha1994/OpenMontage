"""Import the numbered production subset of Fountain into film_screenplay."""
import re
import unicodedata
from collections import Counter

SCENE = re.compile(r"^(?P<heading>.+?)\s+#(?P<number>[^\s#]+)#\s*$")
STANDARD_HEADING = re.compile(r"^(?:INT\.?/EXT\.?|INT\.?|EXT\.?|I/E|EST\.?)(?=\s)", re.I)
META = re.compile(r"\[\[(char|line|scene):\s*([^\[\]\s]+)\s*\]\]", re.I)
CAMERA = re.compile(r"^(?:CLOSE[- ]UP|WIDE SHOT|CAMERA (?:PANS?|TILTS?)|GÓC MÁY|CẬN CẢNH)\s*[:\-]", re.I)
EXTENSION = re.compile(r"\s*\((V\.?O\.?|O\.?S\.?)\)$", re.I)


def _slug(name):
    value = unicodedata.normalize("NFKD", name.casefold().replace("đ", "d"))
    return re.sub(r"\W+", "_", "".join(c for c in value if not unicodedata.combining(c))).strip("_")


def _dialogue(cue, body, scene, counts):
    tags = dict((key.lower(), val) for key, val in META.findall(cue))
    name = META.sub("", cue).strip().lstrip("@").strip()
    dual = name.endswith("^")
    name = name.removesuffix("^").strip()
    ext = EXTENSION.search(name)
    delivery = ext[1].lower().replace(".", "") if ext else "on_screen"
    if ext:
        name = name[:ext.start()].strip()
    character = tags.get("char", _slug(name))
    if not name or not character:
        raise ValueError("Each character cue requires a name and character ID")
    counts[character] += 1
    direction = ""
    if body and body[0].startswith("(") and body[0].endswith(")"):
        direction = body[0][1:-1]
        body = body[1:]
    spoken = []
    directions = []
    for part in body:
        if part.startswith("(") and part.endswith(")"):
            directions.append({"before_line": len(spoken), "direction": part[1:-1]})
        else:
            spoken.append(part)
    if not spoken:
        raise ValueError(f"Missing dialogue for {name}")
    line = dict(dialogue_id=tags.get("line", f"{scene}-{character}-{counts[character]}"),
                character_id=character, character_name=name, text="\n".join(spoken),
                delivery=delivery, parenthetical=direction, dual=dual)
    if directions:
        line["inline_directions"] = directions
    return line


def parse_fountain(source):
    if not isinstance(source, str):
        raise ValueError("Fountain source must be text")
    source = source.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    cuts = re.findall(r"/\*(.*?)\*/", source, re.S)
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    if "/*" in source or "*/" in source:
        raise ValueError("Unbalanced Fountain boneyard")
    scenes, preamble = [], []
    scene = None
    act = sequence = ""
    counts = Counter()
    scene_ids, line_ids = set(), set()
    lines = source.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i].strip()
        i += 1
        if not raw:
            continue
        if raw.startswith("# "):
            act, sequence = raw[2:].strip(), ""
            continue
        if raw.startswith("## "):
            sequence = raw[3:].strip()
            continue
        if raw.startswith(".") and not raw.startswith("..") or STANDARD_HEADING.match(raw):
            heading = SCENE.fullmatch(raw.lstrip("."))
            if not heading:
                raise ValueError(f"Missing stable scene number: {raw}")
            sid = heading["number"]
            if sid in scene_ids:
                raise ValueError(f"Duplicate scene number: {sid}")
            scene_ids.add(sid)
            counts.clear()
            scene = dict(scene_id=sid, heading=heading["heading"], act=act, sequence=sequence,
                         synopsis="", action=[], dialogue=[], order=[], character_ids=[])
            scenes.append(scene)
            continue
        if scene is None:
            preamble.append(raw)
            continue
        if raw.startswith("=") and not raw.startswith("==="):
            scene["synopsis"] = "\n".join(filter(None, [scene["synopsis"], raw[1:].strip()]))
            continue
        block = [raw]
        while i < len(lines) and lines[i].strip():
            following = lines[i].strip()
            if (following.startswith(("@", "## ", "# ", "="))
                    or following.startswith(".") and not following.startswith("..")
                    or STANDARD_HEADING.match(following)):
                break
            block.append(following)
            i += 1
        is_cue = raw.startswith("@") or (len(block) > 1 and raw.isupper() and not raw.startswith("!"))
        if is_cue:
            line = _dialogue(raw, block[1:], scene["scene_id"], counts)
            if line["dialogue_id"] in line_ids:
                raise ValueError(f"Duplicate dialogue ID: {line['dialogue_id']}")
            line_ids.add(line["dialogue_id"])
            scene["dialogue"].append(line)
            scene["order"].append("dialogue")
            chars = [line["character_id"]]
        else:
            action = "\n".join(block).removeprefix("!")
            scene["action"].append(action)
            scene["order"].append("action")
            chars = [v for k, v in META.findall(action) if k.lower() == "char"]
        for char in chars:
            if char not in scene["character_ids"]:
                scene["character_ids"].append(char)
    if not scenes:
        raise ValueError("At least one numbered scene is required")
    for scene in scenes:
        if not scene["synopsis"]:
            raise ValueError(f"Missing synopsis hook in scene {scene['scene_id']}")
        for action in scene["action"]:
            if any(CAMERA.match(line.strip()) for line in action.splitlines()):
                raise ValueError(f"Move camera directions in scene {scene['scene_id']} to shot list")
            for key, target in META.findall(action):
                if key.lower() == "scene" and target not in scene_ids:
                    raise ValueError(f"Unknown linked scene {target}")
    return dict(version="1.0", preamble=preamble, cut_material=cuts, scenes=scenes)


def fountain_lint(source):
    """Return the first blocking import diagnostic, or an empty list."""
    try:
        parse_fountain(source)
    except ValueError as error:
        return [str(error)]
    return []


def to_fountain(screenplay):
    """Export canonical Fountain. Pin identities so later insertions preserve dialogue links."""
    parts = list(screenplay["preamble"])
    parts.extend(f"/*{cut}*/" for cut in screenplay["cut_material"])
    act = sequence = ""
    for scene in screenplay["scenes"]:
        if scene["act"] != act:
            act, sequence = scene["act"], ""
            parts.append("# " + act)
        if scene["sequence"] != sequence:
            sequence = scene["sequence"]
            parts.append("## " + sequence)
        parts.append(f".{scene['heading']} #{scene['scene_id']}#")
        parts.extend("= " + line for line in scene["synopsis"].splitlines())
        actions, dialogue = iter(scene["action"]), iter(scene["dialogue"])
        for kind in scene["order"]:
            if kind == "action":
                parts.append("!" + next(actions))
                continue
            line = next(dialogue)
            cue = "@" + line["character_name"]
            cue += {"on_screen": "", "vo": " (V.O.)", "os": " (O.S.)"}[line["delivery"]]
            if line["dual"]:
                cue += " ^"
            cue += f" [[char: {line['character_id']}]] [[line: {line['dialogue_id']}]]"
            words = [cue]
            if line["parenthetical"]:
                words.append("(" + line["parenthetical"] + ")")
            spoken = line["text"].splitlines()
            for cue in reversed(line.get("inline_directions", [])):
                spoken.insert(cue["before_line"], "(" + cue["direction"] + ")")
            parts.append("\n".join([*words, *spoken]))
    return "\n\n".join(parts) + "\n"


def changed_scene_ids(previous, current):
    """Report new, edited and removed scenes once, in current then removed order."""
    before = {s["scene_id"]: s for s in previous["scenes"]}
    after = {s["scene_id"]: s for s in current["scenes"]}
    return [sid for sid in dict.fromkeys([*after, *before]) if before.get(sid) != after.get(sid)]


def changed_dialogue_ids(previous, current):
    """Map changed performance or scene ownership back to shot dependencies."""
    def index(film):
        return {line["dialogue_id"]: (scene["scene_id"], line)
                for scene in film["scenes"] for line in scene["dialogue"]}

    before, after = index(previous), index(current)
    return [key for key in dict.fromkeys([*after, *before]) if before.get(key) != after.get(key)]
