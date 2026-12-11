"""Read the Git index for commit gates and immutable objects for push/PR gates."""
from __future__ import annotations

import argparse
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


def git(*args: str) -> bytes:
    result = subprocess.run(["git", *args], capture_output=True, check=False)
    if result.returncode:
        raise ValueError(f"git {args[0]} failed (exit {result.returncode}); check refs and working directory")
    return result.stdout


def rev(ref: str) -> str:
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()


def current_branch() -> str:
    return git("branch", "--show-current").decode().strip()


def paths(raw: bytes) -> list[str]:
    return [os.fsdecode(p) for p in raw.split(b"\0") if p]


@dataclass(frozen=True)
class Changes:
    base: str
    head: str | None

    @classmethod
    def select(cls, against: str | None, head: str) -> Changes:
        if not against:
            if head != "HEAD":
                raise ValueError("--head requires --against")
            return cls(rev("HEAD"), None)
        tip = rev(head)
        base = git("merge-base", rev(against), tip).decode().strip()
        return cls(base, tip)

    def diff(self, *args: str, path: str | None = None) -> bytes:
        target = [self.base, self.head] if self.head else ["--cached", self.base]
        tail = ["--", ":(literal)" + path] if path else ["--"]
        return git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", *args, *target, *tail)

    def files(self, include_deleted: bool = True) -> list[str]:
        extra = [] if include_deleted else ["--diff-filter=ACMT"]
        return paths(self.diff("--name-only", "-z", *extra))

    def blob(self, path: str) -> bytes:
        return git("show", f"{self.head or ''}:{path}")


def arguments(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true")
    mode.add_argument("--against")
    parser.add_argument("--head", default="HEAD")
    return parser


def run_cli(function) -> int:
    try:
        return function()
    except (ValueError, OSError, KeyError) as exc:
        print(f"Gate error: {exc}")
        return 1
