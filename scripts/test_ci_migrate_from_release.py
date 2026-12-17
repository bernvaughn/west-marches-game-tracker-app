"""Tests for scripts/ci_migrate_from_release.sh and scripts/ci_rollback_smoke.py."""

import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SHELL_SCRIPT = REPO_ROOT / "scripts" / "ci_migrate_from_release.sh"
SMOKE_SCRIPT = REPO_ROOT / "scripts" / "ci_rollback_smoke.py"

HAS_SHELLCHECK = shutil.which("shellcheck") is not None


@pytest.mark.story("U501")
def test_bash_n_passes():
    result = subprocess.run(["bash", "-n", str(SHELL_SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.story("U501")
@pytest.mark.skipif(not HAS_SHELLCHECK, reason="shellcheck is not installed")
def test_shellcheck_passes():
    result = subprocess.run(["shellcheck", str(SHELL_SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.story("U501")
def test_script_exits_zero_with_a_note_when_there_is_no_tag(tmp_path):
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(SHELL_SCRIPT, repo / "scripts" / SHELL_SCRIPT.name)
    git = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t"]
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run([*git, "add", "."], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-q", "-m", "init"], cwd=repo, check=True)
    result = subprocess.run(
        ["bash", str(repo / "scripts" / SHELL_SCRIPT.name)],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "no release tag" in result.stdout


@pytest.mark.story("U501")
def test_smoke_script_writes_rows_and_fails_on_a_broken_database(tmp_path):
    db = tmp_path / "db.sqlite3"
    env = {k: v for k, v in os.environ.items() if k != "DJANGO_SETTINGS_MODULE"}
    env.update(DJANGO_DEBUG="1", DATABASE_PATH=str(db))

    migrate = subprocess.run(
        [sys.executable, "manage.py", "migrate", "-v0"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert migrate.returncode == 0, migrate.stderr

    def run_smoke(run_env):
        return subprocess.run(
            [sys.executable, str(SMOKE_SCRIPT), str(REPO_ROOT)],
            env=run_env,
            capture_output=True,
            text=True,
        )

    good = run_smoke(env)
    assert good.returncode == 0, good.stderr
    assert good.stdout.startswith("ok")

    conn = sqlite3.connect(db)
    conn.execute("DROP TABLE player_characters_character")
    conn.commit()
    conn.close()
    bad = run_smoke(env)
    assert bad.returncode != 0

    no_db = {k: v for k, v in env.items() if k != "DATABASE_PATH"}
    assert run_smoke(no_db).returncode == 2
