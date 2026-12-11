"""Run the same quality gate locally, in Git hooks, and in fork CI."""
import argparse
import json
import os
from pathlib import Path
import py_compile
import shutil
import subprocess
import sys
import tempfile

import yaml

import baseline
import check_branch_scope
import scan_secrets
from git_changes import Changes, current_branch, git, paths, rev, run_cli
from validate_models import validate

POLICY_ROOT = Path(__file__).resolve().parents[2]
ROOT = Path(os.environ.get("FORK_GATE_WORKTREE", POLICY_ROOT)).resolve()


def run_tests(targets, exceptions):
    with tempfile.TemporaryDirectory(prefix="fork-gate-") as temp:
        report = Path(temp) / "pytest.json"
        env = dict(os.environ, PYTHONUTF8="1", FORK_GATE_REPORT=str(report))
        for name in git("rev-parse", "--local-env-vars").decode().splitlines():
            env.pop(name, None)
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(POLICY_ROOT / "scripts/fork"), env.get("PYTHONPATH")]))
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "pytest_report", *targets, "-q", "-rs"],
            env=env, cwd=ROOT, check=False,
        )
        if not report.exists():
            raise ValueError(f"pytest did not produce a report (exit {result.returncode})")
        records = json.loads(report.read_text(encoding="utf-8"))
    unexpected, recovered = baseline.summarize(records, exceptions)
    for node in recovered:
        print(f"Recovered upstream test: {node}")
    for node, outcome, signature in unexpected:
        print(f"Unexpected {outcome}: {node}: {signature}")
    known_failures = sum(r["outcome"] == "failure" for r in records)
    if unexpected or result.returncode not in (0, 1) or (result.returncode == 1 and not known_failures):
        raise ValueError(f"pytest gate failed (exit {result.returncode}; {len(unexpected)} unexpected reports)")


def check_call(command):
    if subprocess.run(command, cwd=ROOT, check=False).returncode:
        raise ValueError(f"Command failed: {command[0]}")


def branch_checks(config, ci):
    tool = config.get("registry")
    if tool:
        code = "from tools.tool_registry import registry; registry.discover()"
        if tool != "discovery":
            code += f"; assert registry.get({tool!r})"
        check_call([sys.executable, "-c", code])
    if "models" in config:
        validate(yaml.safe_load(Path(config["models"]).read_text(encoding="utf-8")))
    if "compile_dir" in config:
        scripts = sorted(Path(config["compile_dir"]).rglob("*.py"))
        if not scripts:
            raise ValueError("No previs scripts to compile")
        for script in scripts:
            py_compile.compile(str(script), doraise=True)
    if "npm" in config:
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            raise ValueError("npm is required")
        cmd = [npm, "--prefix", config["npm"]]
        if ci:
            check_call([*cmd, "ci"])
        for args in (["run", "lint"], ["test", "--", "--run"], ["run", "build"]):
            check_call([*cmd, *args])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, choices=("commit", "push"))
    parser.add_argument("--ci", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    if os.environ.get("OPENMONTAGE_ALLOW_NETWORK", "").lower() in {"1", "yes", "true"}:
        raise ValueError("Quality gates must run offline; unset OPENMONTAGE_ALLOW_NETWORK")
    branch = current_branch()
    head = "HEAD"
    if args.ci:
        branch = os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME") or branch
        if os.environ.get("GITHUB_EVENT_NAME") == "pull_request":
            event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
            head = event["pull_request"]["head"]["sha"]
    if not branch:
        raise ValueError("Detached HEAD: the source branch is required")
    feature = branch.startswith("feat/")
    config = {}
    if feature:
        config = yaml.safe_load((POLICY_ROOT / "config/fork/gates.yaml").read_text(encoding="utf-8"))["branches"][branch]
    elif not (branch == "develop" or branch == "integration/nightly" or branch.startswith(("sync/", "bootstrap/"))):
        raise ValueError(f"Unsupported gate branch {branch!r}")
    against = "origin/develop" if args.stage == "push" else None
    changes = Changes.select(against, head)
    problems = scan_secrets.problems(changes)
    if feature:
        problems.extend(check_branch_scope.problems(changes, branch, POLICY_ROOT))
    for problem in problems:
        print(problem)
    if problems:
        return 1
    exceptions = baseline.load(POLICY_ROOT, rev("origin/main"))
    branch_checks(config, args.ci)
    if not feature and Path("studio-film/package.json").is_file():
        branch_checks({"npm": "studio-film"}, args.ci or os.environ.get("GITHUB_ACTIONS") == "true")
    if args.stage == "push" or not feature:
        # Full-suite collection includes contracts, branch tests and all E2E tests.
        # Once E2E exists on develop, reject accidental removal from collection.
        targets = ["tests"]
        expected = paths(git("ls-tree", "-rz", "--name-only", "origin/develop", "--", "tests/fork/e2e"))
        if any(Path(p).match("test_*.py") for p in expected):
            run_tests(["tests/fork/e2e"], exceptions)
    else:
        targets = ["tests/contracts", *config.get("tests", [])]
        # Directory collection already covers an explicitly listed contract module.
        targets = [p for p in targets if not p.startswith("tests/contracts/")]
    run_tests(targets, exceptions)
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli(main))
