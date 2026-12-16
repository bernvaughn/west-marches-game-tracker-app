"""Tests for deploy/pull-backups.sh, using stub tools on a restricted PATH."""

import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "deploy" / "pull-backups.sh"
TOOLS = ["bash", "date", "mkdir", "find", "basename", "cut", "head", "sort", "rm", "cat", "env"]

SQLITE_STUB = f"""#!{sys.executable}
import sqlite3, sys
try:
    con = sqlite3.connect(sys.argv[1])
    print(con.execute("PRAGMA integrity_check").fetchone()[0])
except Exception as exc:
    print(exc)
    sys.exit(1)
"""


class Env:
    def __init__(self, tmp_path):
        self.root = tmp_path
        self.home = tmp_path / "home"
        self.dest = tmp_path / "dest"
        self.stubs = tmp_path / "stubs"
        self.log = tmp_path / "calls.log"
        for d in (self.home, self.dest, self.stubs, tmp_path / "bin"):
            d.mkdir()
        (self.home / "key").write_text("")
        for tool in TOOLS:
            (tmp_path / "bin" / tool).symlink_to(shutil.which(tool))
        self.stub("rsync", "exit 0")
        self.add_sqlite()
        self.extra = {}

    def stub(self, name, body):
        path = self.stubs / name
        path.write_text(f'#!/bin/bash\necho "{name} $*" >> "{self.log}"\n{body}\n')
        path.chmod(0o755)

    def add_sqlite(self):
        path = self.stubs / "sqlite3"
        path.write_text(SQLITE_STUB)
        path.chmod(0o755)

    def backup(self, hours_old, sound=True):
        when = datetime.now(UTC) - timedelta(hours=hours_old)
        path = self.dest / when.strftime("db-%Y%m%dT%H%M%SZ.sqlite3")
        if sound:
            con = sqlite3.connect(path)
            con.execute("CREATE TABLE t (x)")
            con.commit()
            con.close()
        else:
            path.write_bytes(os.urandom(4096))
        return path

    def calls(self, name):
        if not self.log.exists():
            return []
        return [x for x in self.log.read_text().splitlines() if x.startswith(name + " ")]

    def run(self, **extra):
        env = {
            "PATH": f"{self.stubs}:{self.root / 'bin'}",
            "HOME": str(self.home),
            "DOWNTIME_BACKUP_DEST": str(self.dest),
            "DOWNTIME_BACKUP_KEY": str(self.home / "key"),
            **extra,
        }
        return subprocess.run(
            [str(self.root / "bin" / "bash"), str(SCRIPT)],
            env=env,
            capture_output=True,
            text=True,
        )


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


@pytest.mark.story("U499")
def test_bash_n_passes():
    result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.story("U499")
@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck is not installed")
def test_shellcheck_passes():
    result = subprocess.run(["shellcheck", str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout


@pytest.mark.story("U499")
def test_fresh_and_sound_passes(env):
    newest = env.backup(1)
    result = env.run()
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"OK. Newest backup: {newest.name}" in result.stdout


@pytest.mark.story("U499")
def test_newest_by_name_wins_over_mtime(env):
    newest = env.backup(1)
    older = env.backup(5)
    os.utime(older, (9999999999, 9999999999))
    result = env.run()
    assert result.returncode == 0
    assert newest.name in result.stdout


@pytest.mark.story("U499")
def test_too_old_fails_and_limit_is_configurable(env):
    env.backup(27)
    result = env.run()
    assert result.returncode == 1
    assert "ERROR" in result.stdout
    assert env.run(DOWNTIME_BACKUP_MAX_AGE_HOURS="48").returncode == 0


@pytest.mark.story("U499")
def test_no_backup_fails(env):
    result = env.run()
    assert result.returncode == 1
    assert "ERROR" in result.stdout


@pytest.mark.story("U499")
def test_damaged_backup_fails(env):
    env.backup(1, sound=False)
    result = env.run()
    assert result.returncode == 1
    assert "ERROR" in result.stdout


@pytest.mark.story("U499")
def test_missing_sqlite3_fails(env):
    env.backup(1)
    (env.stubs / "sqlite3").unlink()
    result = env.run()
    assert result.returncode == 1
    assert "sudo apt install sqlite3" in result.stdout


@pytest.mark.story("U500")
def test_s3_off_by_default(env):
    env.backup(1)
    result = env.run()
    assert result.returncode == 0
    assert env.calls("aws") == []
    assert "S3" not in result.stdout


@pytest.mark.story("U500")
def test_s3_on_copies_newest(env):
    newest = env.backup(1)
    env.stub("aws", "exit 0")
    result = env.run(DOWNTIME_BACKUP_S3_URI="s3://bucket/dir")
    assert result.returncode == 0, result.stdout
    assert env.calls("aws") == [f"aws s3 cp {newest} s3://bucket/dir/"]
    env.log.unlink()
    env.run(DOWNTIME_BACKUP_S3_URI="s3://bucket/", DOWNTIME_BACKUP_S3_ENDPOINT="https://e.test")
    assert "--endpoint-url https://e.test" in env.calls("aws")[0]


@pytest.mark.story("U500")
def test_s3_failure_fails_run_and_skips_ping(env):
    env.backup(1)
    env.stub("aws", "exit 1")
    env.stub("curl", "exit 0")
    result = env.run(
        DOWNTIME_BACKUP_S3_URI="s3://bucket/", DOWNTIME_BACKUP_PING_URL="https://p.test"
    )
    assert result.returncode == 1
    assert "ERROR" in result.stdout
    assert env.calls("curl") == []


@pytest.mark.story("U500")
def test_ping_after_success_only(env):
    env.backup(1)
    env.stub("curl", "exit 0")
    result = env.run(DOWNTIME_BACKUP_PING_URL="https://p.test/x")
    assert result.returncode == 0
    assert env.calls("curl") == ["curl -fsS --max-time 10 -o /dev/null https://p.test/x"]


@pytest.mark.story("U500")
def test_no_ping_when_run_fails(env):
    env.backup(40)
    env.stub("curl", "exit 0")
    result = env.run(DOWNTIME_BACKUP_PING_URL="https://p.test/x")
    assert result.returncode == 1
    assert env.calls("curl") == []


@pytest.mark.story("U500")
def test_failed_ping_only_warns(env):
    env.backup(1)
    env.stub("curl", "exit 22")
    result = env.run(DOWNTIME_BACKUP_PING_URL="https://p.test/x")
    assert result.returncode == 0
    assert "WARNING" in result.stdout


@pytest.mark.story("U500")
def test_settings_file_turns_features_on(env):
    env.backup(1)
    env.stub("aws", "exit 0")
    env.stub("curl", "exit 0")
    conf = env.home / ".config" / "downtime"
    conf.mkdir(parents=True)
    (conf / "pull-backups.env").write_text(
        'DOWNTIME_BACKUP_S3_URI="s3://b/"\nDOWNTIME_BACKUP_PING_URL="https://p.test"\n'
    )
    result = env.run()
    assert result.returncode == 0, result.stdout
    assert len(env.calls("aws")) == 1
    assert len(env.calls("curl")) == 1
