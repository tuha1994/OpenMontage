"""Exercise the CLI against a real local repository, its index and distinct PR refs."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def repo(tmp_path):
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    # Hooks export repo-local variables such as GIT_INDEX_FILE. A fixture must
    # never inherit that index or worktree when it creates its own repository.
    local = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True)
    for key in local.stdout.splitlines():
        env.pop(key, None)
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, env=env, capture_output=True, check=True)
    def write(path, text):
        dest = tmp_path / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
    git("init", "-b", "main")
    git("config", "user.name", "fixture")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "core.hooksPath", str(tmp_path / "unused-hooks"))
    write("existing.txt", "upstream\n")
    write("AGENTS.md", "upstream\n")
    git("add", "existing.txt", "AGENTS.md")
    git("commit", "-m", "initial")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    write("AGENTS.md", "upstream\n<!-- FORK:BEGIN -->\nexisting\n<!-- FORK:END -->\n")
    write("docs/fork/patches/core.md", "- AGENTS.md: approved bootstrap\n")
    (tmp_path / "config/fork").mkdir(parents=True)
    shutil.copy(ROOT / "config/fork/branches.yaml", tmp_path / "config/fork")
    git("add", "AGENTS.md", "docs/fork/patches/core.md", "config/fork/branches.yaml")
    git("commit", "-m", "bootstrap")
    git("update-ref", "refs/remotes/origin/develop", "HEAD")
    git("switch", "-c", "feat/qa")
    def guard(script, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / f"scripts/fork/{script}.py"), *args],
            cwd=tmp_path, capture_output=True, text=True, env=env,
        )
    return tmp_path, git, write, guard


def test_allowed_and_unowned_rename(repo):
    _, git, write, guard = repo
    write("tests/fork/qa/ok.py", "pass\n")
    git("add", "tests/fork/qa/ok.py")
    assert guard("check_branch_scope", "--staged").returncode == 0
    git("mv", "existing.txt", "tests/fork/qa/moved.txt")
    assert guard("check_branch_scope", "--staged").returncode == 1


def test_staged_and_committed_secret_when_index_clean(repo):
    _, git, write, guard = repo
    value = "sk-" + "x" * 35
    path = "tests/fork/qa/sample.py"
    write(path, f"some_var = '{value}'\n")
    git("add", path)
    write(path, "clean\n")
    result = guard("scan_secrets", "--staged")
    assert result.returncode == 1 and value not in result.stdout + result.stderr
    git("commit", "-m", "dummy")
    assert guard("scan_secrets", "--staged").returncode == 0
    assert guard("scan_secrets", "--against", "origin/develop").returncode == 1


def test_ignore_unstaged_and_absent_ref(repo):
    _, git, write, guard = repo
    write("tests/fork/qa/staged.txt", "clean\n")
    git("add", "tests/fork/qa/staged.txt")
    write("tests/fork/qa/staged.txt", "TOKEN=" + "x" * 30)
    assert guard("scan_secrets", "--staged").returncode == 0
    assert guard("scan_secrets", "--against", "absent-ref").returncode != 0


def test_scan_examples_and_env_paths(repo):
    _, git, write, guard = repo
    write(".env.fork.example", "APIMART_API_KEY=\n")
    git("add", ".env.fork.example")
    assert guard("scan_secrets", "--staged").returncode == 0
    write("nested/.env.fake", "")
    git("add", "-f", "nested/.env.fake")
    assert guard("scan_secrets", "--staged").returncode == 1


def test_scope_and_scan_use_explicit_pr_head(repo):
    _, git, write, guard = repo
    write("outside.py", "TOKEN=" + "x" * 30)
    git("add", "outside.py")
    git("commit", "-m", "pr head")
    tip = git("rev-parse", "HEAD").stdout.decode().strip()
    git("switch", "--detach", "origin/develop")
    for script in ("check_branch_scope", "scan_secrets"):
        args = ["--branch", "feat/qa"] if script == "check_branch_scope" else []
        assert guard(script, "--against", "origin/develop", *args).returncode == 0
        assert guard(script, "--against", "origin/develop", "--head", tip, *args).returncode == 1


def test_core_can_only_modify_approved_agents_block(repo):
    base, git, write, guard = repo
    git("switch", "-c", "feat/core")
    text = (base / "AGENTS.md").read_text(encoding="utf-8")
    write("AGENTS.md", text.replace("existing", "changed"))
    git("add", "AGENTS.md")
    assert guard("check_branch_scope", "--staged").returncode == 0
    write("AGENTS.md", text.replace("upstream", "changed"))
    git("add", "AGENTS.md")
    assert guard("check_branch_scope", "--staged").returncode == 1
