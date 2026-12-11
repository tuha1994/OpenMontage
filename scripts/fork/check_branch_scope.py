"""Enforce feature ownership, including both names in a rename."""
import re
from pathlib import Path

import yaml

from git_changes import Changes, arguments, current_branch, git, paths, run_cli


def matches(path, pattern):
    regex = re.escape(pattern).replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return bool(re.fullmatch(regex, path))


def problems(changes, branch, policy_root=Path(".")):
    branches = yaml.safe_load((policy_root / "config/fork/branches.yaml").read_text(encoding="utf-8"))["branches"]
    if branch not in branches:
        return [f"Unrecognized feature branch: {branch!r}"]
    name = branch.removeprefix("feat/")
    register = f"docs/fork/patches/{name}.md"
    allowed = [*branches[branch], f"docs/fork/{name}/**", register]
    upstream = set(paths(git("ls-tree", "-rz", "--name-only", "origin/main")))
    removed = set(changes.files()) - set(changes.files(include_deleted=False))
    errors = []
    for path in changes.files():
        if not any(matches(path, pattern) for pattern in allowed):
            errors.append(f"Outside {branch}: {path}")
        elif path in upstream:
            try:
                lines = changes.blob(register).decode("utf-8").splitlines()
            except ValueError:
                lines = []
            if not any(re.search(r"(?<![\w./-])" + re.escape(path) + r"(?![\w./-])", line) for line in lines):
                errors.append(f"Missing patch entry for {path} in {register}")
            if path == "AGENTS.md":
                def outside(data):
                    left, start, rest = data.partition(b"<!-- FORK:BEGIN")
                    _, end, right = rest.partition(b"<!-- FORK:END -->")
                    if not start or not end:
                        raise ValueError("Missing AGENTS.md fork markers")
                    return left, right
                if path in removed or outside(changes.blob(path)) != outside(git("show", changes.base + ":" + path)):
                    errors.append("AGENTS.md change extends outside the fork block")
            elif path not in removed and f"FORK-PATCH({name}):".encode() not in changes.blob(path):
                errors.append(f"Missing FORK-PATCH marker: {path}")
    return errors


def main():
    parser = arguments(__doc__)
    parser.add_argument("--branch")
    args = parser.parse_args()
    errors = problems(Changes.select(args.against, args.head), args.branch or current_branch())
    for message in errors:
        print(message)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(run_cli(main))
