"""Report changed paths and rule names only. Never display a matched value."""
import re
from pathlib import PurePosixPath

from git_changes import Changes, arguments, run_cli

SAFE_EXAMPLES = {".env.example", ".env.fork.example"}
PREFIX = re.compile(rb"(?:sk-(?:proj-)?[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{24,}|AKIA[A-Z0-9]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)")
ASSIGN = re.compile(rb"""(?ix)^\s*(?:export\s+)?["']?(?:[A-Z][A-Z0-9_]*_)?(?:KEY|TOKEN|SECRET|PASSWORD)["']?\s*[:=]\s*["']?([A-Za-z0-9.+/_=-]{12,})["']?\s*(?:[,#].*)?$""")


def problems(changes):
    errors = []
    for path in changes.files(include_deleted=False):
        if PurePosixPath(path).name.lower().startswith(".env") and path not in SAFE_EXAMPLES:
            errors.append(f"Prohibited env file: {path}")
            continue
        for line in changes.diff("--unified=0", path=path).splitlines():
            if not line.startswith(b"+") or line.startswith(b"+++ "):
                continue
            value = line[1:]
            if PREFIX.search(value) or ASSIGN.match(value):
                errors.append(f"Potential secret in {path}")
                break
    return errors


def main():
    args = arguments(__doc__).parse_args()
    errors = problems(Changes.select(args.against, args.head))
    for message in errors:
        print(message)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(run_cli(main))
