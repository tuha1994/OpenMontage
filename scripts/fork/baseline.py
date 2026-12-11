"""Apply the approved upstream exception list after pytest has run every test."""
import json
import re
from pathlib import Path


def approved(text, upstream):
    match = re.search(r"^" + chr(96) * 3 + r"json\s*\n(.+?)\n" + chr(96) * 3 + r"\s*$", text, re.M | re.S)
    if not match:
        raise ValueError("Missing JSON in docs/fork/baseline.md")
    data = json.loads(match[1])
    if data["commit"] != upstream:
        raise ValueError("Baseline is stale for origin/main; upstream approval required")
    return {(item["nodeid"], item["outcome"], item["signature"]) for item in data["exceptions"]}


def summarize(records, exceptions):
    unexpected = []
    recovered = []
    failed = set()
    passed = set()
    for record in records:
        node = record["nodeid"]
        outcome = record["outcome"]
        if outcome == "passed":
            passed.add(node)
            continue
        failed.add(node)
        key = (node, outcome, record["signature"])
        if key not in exceptions and not record.get("environment_skip", False):
            unexpected.append(key)
    for node in sorted({entry[0] for entry in exceptions} & (passed - failed)):
        recovered.append(node)
    return unexpected, recovered


def normalize_failure(message):
    """Recognize the MIME-prefix mismatch recorded in the approved Windows baseline."""
    expected = re.search(r"(?:\.startswith|<built-in method startswith of str object at 0x[0-9a-fA-F]+>)\('(?P<mime>data:image/[\w+-]+;base64,)'\)", message)
    actual = re.search(r"'(?P<prefix>data:image/[\w+-]+;base64,[A-Za-z0-9+/]{5})", message)
    if expected and actual and "AssertionError" in message:
        return f"expected {expected['mime']}; received {actual['prefix']}"
    return message.strip()


def load(root, upstream):
    return approved((Path(root) / "docs/fork/baseline.md").read_text(encoding="utf-8-sig"), upstream)
