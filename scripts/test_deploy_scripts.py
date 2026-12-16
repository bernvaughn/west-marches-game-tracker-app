"""Tests for deploy/deploy.sh and deploy/backup.sh.

The backup tests need the `sqlite3` CLI; the shellcheck test needs the
`shellcheck` CLI. Both are skipped when the tool is missing.
"""

import os
import shutil
import sqlite3
import stat
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DEPLOY_DIR = REPO_ROOT / "deploy"
BACKUP_SCRIPT = DEPLOY_DIR / "backup.sh"
DEPLOY_SCRIPT = DEPLOY_DIR / "deploy.sh"

HAS_SQLITE3 = shutil.which("sqlite3") is not None
HAS_SHELLCHECK = shutil.which("shellcheck") is not None


def test_bash_n_passes_for_both_scripts():
    for script in (BACKUP_SCRIPT, DEPLOY_SCRIPT):
        result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr


@pytest.mark.skipif(not HAS_SHELLCHECK, reason="shellcheck is not installed")
def test_shellcheck_passes_for_both_scripts():
    for script in (BACKUP_SCRIPT, DEPLOY_SCRIPT):
        result = subprocess.run(["shellcheck", str(script)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr


def make_db(path, rows):
    """Create a SQLite file with a `widgets` table holding the given rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    try:
        con.execute("CREATE TABLE widgets (name TEXT, value INTEGER)")
        con.executemany("INSERT INTO widgets VALUES (?, ?)", rows)
        con.commit()
    finally:
        con.close()


def read_rows(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("SELECT name, value FROM widgets ORDER BY name").fetchall()
    finally:
        con.close()


def run_backup(db_path, backup_dir, extra_env=None):
    env = dict(os.environ)
    env["DB_PATH"] = str(db_path)
    env["BACKUP_DIR"] = str(backup_dir)
    env["KEEP_DAYS"] = "14"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["bash", str(BACKUP_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.mark.skipif(not HAS_SQLITE3, reason="sqlite3 CLI is not installed")
def test_backup_creates_mode_600_copy_with_same_rows(tmp_path):
    db = tmp_path / "db.sqlite3"
    backup_dir = tmp_path / "backups"
    rows = [("alpha", 1), ("beta", 2), ("gamma", 3)]
    make_db(db, rows)

    result = run_backup(db, backup_dir)
    assert result.returncode == 0, result.stderr

    backups = [
        p for p in backup_dir.iterdir() if p.name.startswith("db-") and p.name.endswith(".sqlite3")
    ]
    assert len(backups) == 1, backups
    backup = backups[0]
    mode = stat.S_IMODE(backup.stat().st_mode)
    assert mode == 0o600, oct(mode)
    assert read_rows(backup) == rows
    assert backup.name in result.stdout
    # no temp leftovers: exactly one entry in the backup dir
    assert [p.name for p in backup_dir.iterdir()] == [backup.name]


@pytest.mark.skipif(not HAS_SQLITE3, reason="sqlite3 CLI is not installed")
def test_missing_database_exits_zero_and_creates_nothing(tmp_path):
    db = tmp_path / "missing.sqlite3"
    backup_dir = tmp_path / "backups"
    result = run_backup(db, backup_dir)
    assert result.returncode == 0, result.stderr
    assert "no database yet, nothing to back up" in result.stdout
    assert not backup_dir.exists() or not any(backup_dir.iterdir())


@pytest.mark.skipif(not HAS_SQLITE3, reason="sqlite3 CLI is not installed")
def test_corrupt_database_fails_and_leaves_no_backup(tmp_path):
    db = tmp_path / "db.sqlite3"
    db.write_bytes(os.urandom(4096))
    backup_dir = tmp_path / "backups"
    result = run_backup(db, backup_dir)
    assert result.returncode != 0
    backups = [
        p for p in backup_dir.iterdir() if p.name.startswith("db-") and p.name.endswith(".sqlite3")
    ]
    assert backups == [], backups
    temps = [p for p in backup_dir.iterdir() if p.name.startswith(".db-tmp")]
    assert temps == [], temps


@pytest.mark.skipif(not HAS_SQLITE3, reason="sqlite3 CLI is not installed")
def test_backup_prunes_old_files_and_keeps_notes(tmp_path):
    db = tmp_path / "db.sqlite3"
    make_db(db, [("keep", 9)])
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()

    old_time = time.time() - 20 * 86400

    old_backup = backup_dir / "db-20200101T000000Z.sqlite3"
    old_backup.write_text("old")
    os.utime(old_backup, (old_time, old_time))

    fresh_backup = backup_dir / "db-20260101T000000Z.sqlite3"
    fresh_backup.write_text("fresh")

    notes = backup_dir / "notes.txt"
    notes.write_text("notes")
    os.utime(notes, (old_time, old_time))

    nonmatching = backup_dir / "db-20200101T000000Z.txt"
    nonmatching.write_text("nonmatching")
    os.utime(nonmatching, (old_time, old_time))

    result = run_backup(db, backup_dir)
    assert result.returncode == 0, result.stderr

    names = {p.name for p in backup_dir.iterdir()}
    assert "db-20200101T000000Z.sqlite3" not in names, names
    assert "notes.txt" in names
    assert "db-20200101T000000Z.txt" in names
    assert "db-20260101T000000Z.sqlite3" in names
    new_backups = [
        p
        for p in backup_dir.iterdir()
        if p.name.startswith("db-")
        and p.name.endswith(".sqlite3")
        and p.name not in ("db-20200101T000000Z.sqlite3", "db-20260101T000000Z.sqlite3")
    ]
    assert len(new_backups) == 1


def make_stub_bin(tmp_path):
    """A fake PATH whose git/uv/sudo/etc. stubs record their calls."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    for name in ("git", "uv", "sudo", "curl", "flock", "systemctl", "journalctl"):
        stub = bin_dir / name
        stub.write_text(
            '#!/usr/bin/env bash\necho "$(basename "$0") $*" >> "${CALLS_FILE}"\nexit 0\n',
        )
        stub.chmod(0o755)
    return bin_dir, calls_file


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["main"],
        ["v1; rm -rf /"],
        ["V1"],
        ["v"],
        ["v1 2"],
        ["v1a; rm -rf /"],
        ["v10 x"],
        ["v1.2$(id)"],
        ["v1.2`id`"],
        ["v1\n"],
        [""],
    ],
)
def test_bad_or_missing_tag_does_nothing(tmp_path, args):
    bin_dir, calls_file = make_stub_bin(tmp_path)
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:/usr/bin:/bin"
    env["CALLS_FILE"] = str(calls_file)

    result = subprocess.run(
        ["bash", str(DEPLOY_SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0, result.stdout
    assert not calls_file.exists() or calls_file.read_text() == "", calls_file.read_text()
    assert "tag" in result.stderr.lower() or "usage" in result.stderr.lower()


@pytest.mark.parametrize("tag", ["v1", "v0.1.0", "v2.0.0-rc_1", "v10A"])
def test_valid_tag_passes_validation(tmp_path, tag):
    """A valid tag gets past validation and stops at the lock, not exit 2."""
    bin_dir, calls_file = make_stub_bin(tmp_path)
    # Make the lock fail so the run stops there and never reaches git. If the
    # real lock dir is missing, opening the lock file fails first; also exit 1.
    (bin_dir / "flock").write_text(
        '#!/usr/bin/env bash\necho "flock $*" >> "${CALLS_FILE}"\nexit 1\n',
    )
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:/usr/bin:/bin"
    env["CALLS_FILE"] = str(calls_file)
    env["DEPLOY_LOCK_FILE"] = str(tmp_path / "deploy.lock")

    result = subprocess.run(
        ["bash", str(DEPLOY_SCRIPT), tag],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1, (result.returncode, result.stderr)
    assert "invalid tag" not in result.stderr
    assert "missing tag" not in result.stderr
    calls = calls_file.read_text() if calls_file.exists() else ""
    assert "git" not in calls, calls


def test_bad_tag_via_stdin_does_nothing(tmp_path):
    bin_dir, calls_file = make_stub_bin(tmp_path)
    script_text = DEPLOY_SCRIPT.read_text()
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:/usr/bin:/bin"
    env["CALLS_FILE"] = str(calls_file)

    result = subprocess.run(
        ["bash", "-s", "--", "main"],
        input=script_text,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0, result.stdout
    assert not calls_file.exists() or calls_file.read_text() == "", calls_file.read_text()


def test_deploy_script_contains_constants_and_failure_message():
    text = DEPLOY_SCRIPT.read_text()
    for constant in (
        "APP_DIR=",
        "DEPLOY_ROOT=",
        "REPO_URL=",
        "ENV_FILE=",
        "STATE_FILE=",
        "HEALTH_HOST=",
        "UV=",
        "LOCK_FILE=",
    ):
        assert constant in text, constant
    assert "Deploy of $TAG failed before the switch." in text
    assert "Rolled back to $PREV_TAG" in text
    # The lock is taken before any git call.
    assert text.index("flock") < text.index("git clone")


# Full deploys against a local tagged repo and stub binaries.

STUB_LOG = '#!/usr/bin/env bash\necho "$(basename "$0") $*" >> "${CALLS_FILE}"\n'

STUB_UV = (
    STUB_LOG
    + """if [ "$1" = sync ]; then
  mkdir -p .venv/bin
  cp "$PYTHON_STUB" .venv/bin/python
  chmod +x .venv/bin/python
fi
exit 0
"""
)

# Stub python: log, and fail migrate when the tagged tree has FAIL_MIGRATE.
STUB_PYTHON = (
    STUB_LOG
    + """case "$*" in
  *"manage.py migrate"*) [ -e FAIL_MIGRATE ] && exit 1 ;;
  *"manage.py catch_up_report"*) [ -e FAIL_REPORT ] && exit 1 ;;
esac
exit 0
"""
)

# Stub curl: answers like the app of the release that `current` points at.
STUB_CURL = (
    STUB_LOG
    + """cur="$DEPLOY_ROOT/current"
out=""; fmt=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift ;;
    -w) fmt="$2"; shift ;;
    http*) url="$1" ;;
  esac
  shift
done
case "$url" in
  */healthz)
    if [ -e "$cur/FAIL_HEALTHZ" ]; then exit 22; fi
    echo ok ;;
  */8001/*) echo ok ;;
  *)
    if [ -e "$cur/FAIL_PAGE" ]; then code=500; else code=200; fi
    printf '<a>%s</a>' "$(cat "$cur/VERSION")" > "$out"
    printf '%s' "$code" ;;
esac
exit 0
"""
)

STUB_SUDO_TAIL = 'if [ "$1" = -n ]; then shift; fi\nexec "$@"\n'
STUB_SUDO = STUB_LOG + STUB_SUDO_TAIL


def _git(cwd, *args, env):
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)


class DeployEnv:
    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.root = tmp_path / "root"
        self.root.mkdir()
        self.app = tmp_path / "app"
        self.calls = tmp_path / "calls.txt"
        self.state = tmp_path / "state" / "last-deployed-tag"
        self.state.parent.mkdir()
        self.n = 0
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        (tmp_path / "python-stub").write_text(STUB_PYTHON)
        stubs = {
            "uv": STUB_UV,
            "curl": STUB_CURL,
            "sudo": STUB_SUDO,
            "systemctl": STUB_LOG + "exit 0\n",
            "journalctl": STUB_LOG + "exit 0\n",
        }
        for name, body in stubs.items():
            (bin_dir / name).write_text(body)
        for path in [*bin_dir.iterdir(), tmp_path / "python-stub"]:
            path.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}:/usr/bin:/bin",
            "HOME": str(tmp_path),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "CALLS_FILE": str(self.calls),
            "PYTHON_STUB": str(tmp_path / "python-stub"),
            "DEPLOY_ROOT": str(self.root),
            "DEPLOY_APP_DIR": str(self.app),
            "DEPLOY_REPO_URL": str(tmp_path / "src"),
            "DEPLOY_UV": "uv",
            "DEPLOY_LOCK_FILE": str(tmp_path / "deploy.lock"),
            "DEPLOY_STATE_FILE": str(self.state),
            "DEPLOY_ENV_FILE": str(tmp_path / "missing.env"),
            "DEPLOY_DEMO_ENV_FILE": str(tmp_path / "missing-demo.env"),
            "DEPLOY_HEALTH_ATTEMPTS": "2",
            "DEPLOY_HEALTH_SLEEP": "0",
        }
        self._make_repo()
        self.link_app()

    def _make_repo(self):
        src = self.tmp / "src"
        src.mkdir()
        _git(src, "init", "-q", env=self.env)
        for tag, marker in (
            ("v1.0.0", None),
            ("v1.1.0", None),
            ("v1.2.0-badmigrate", "FAIL_MIGRATE"),
            ("v1.3.0-badhealth", "FAIL_HEALTHZ"),
            ("v1.4.0-badpage", "FAIL_PAGE"),
        ):
            for old in src.glob("FAIL_*"):
                old.unlink()
            (src / "manage.py").write_text(f"# {tag}\n")
            if marker:
                (src / marker).write_text("x")
            _git(src, "add", "-A", env=self.env)
            _git(src, "commit", "-q", "-m", tag, env=self.env)
            _git(src, "tag", tag, env=self.env)

    def link_app(self):
        """Make the app path a link to current, as on a moved server."""
        self.app.symlink_to(self.root / "current")

    def deploy(self, tag, **extra):
        self.n += 1
        env = {**self.env, "DEPLOY_STAMP": f"2026010{self.n}T000000Z", **extra}
        result = subprocess.run(
            ["bash", str(DEPLOY_SCRIPT), tag], env=env, capture_output=True, text=True
        )
        return result

    def current(self):
        link = self.root / "current"
        return os.readlink(link) if link.is_symlink() else None

    def releases(self):
        return sorted(p.name for p in (self.root / "releases").iterdir())

    def call_lines(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def restarts(self):
        return [c for c in self.call_lines() if c == "systemctl restart downtime"]

    def mark_calls(self):
        """Forget the calls so far; returns the old log."""
        old = self.call_lines()
        self.calls.write_text("")
        return old


@pytest.fixture
def deploy_env(tmp_path):
    if shutil.which("git") is None or shutil.which("flock") is None:
        pytest.skip("git and flock are needed")
    return DeployEnv(tmp_path)


@pytest.mark.story("U498")
def test_good_deploys_switch_current_and_leave_old_release_alone(deploy_env):
    first = deploy_env.deploy("v1.0.0")
    assert first.returncode == 0, first.stderr
    assert deploy_env.current() == "releases/v1.0.0-20260101T000000Z"
    old = deploy_env.root / "releases" / "v1.0.0-20260101T000000Z"
    old_files = sorted(p.name for p in old.iterdir())
    second = deploy_env.deploy("v1.1.0")
    assert second.returncode == 0, second.stderr
    assert deploy_env.current() == "releases/v1.1.0-20260102T000000Z"
    new = deploy_env.root / "releases" / "v1.1.0-20260102T000000Z"
    assert (new / "VERSION").read_text() == "v1.1.0\n"
    assert (new / ".venv" / "bin" / "python").exists()
    assert deploy_env.state.read_text() == "v1.1.0"
    assert (old / "VERSION").read_text() == "v1.0.0\n"
    assert sorted(p.name for p in old.iterdir()) == old_files
    assert "Deployed v1.1.0" in second.stdout


@pytest.mark.story("U498")
def test_catch_up_report_runs_after_restart(deploy_env):
    result = deploy_env.deploy("v1.0.0")
    assert result.returncode == 0, result.stderr
    calls = deploy_env.call_lines()
    restart = calls.index("systemctl restart downtime")
    report = [i for i, c in enumerate(calls) if "manage.py catch_up_report" in c]
    assert report and report[0] > restart


@pytest.mark.story("U498")
def test_catch_up_report_failure_only_warns(deploy_env):
    deploy_env.deploy("v1.0.0")
    src = deploy_env.tmp / "src"
    for marker in src.glob("FAIL_*"):
        marker.unlink()
    (src / "FAIL_REPORT").write_text("x")
    _git(src, "add", "-A", env=deploy_env.env)
    _git(src, "commit", "-q", "-m", "report", env=deploy_env.env)
    _git(src, "tag", "v1.5.0", env=deploy_env.env)
    result = deploy_env.deploy("v1.5.0")
    assert result.returncode == 0, result.stderr
    assert "warning: catch_up_report failed" in result.stderr


@pytest.mark.story("U498")
def test_demo_restarts_after_success_and_failure_only_warns(deploy_env, tmp_path):
    demo_env = tmp_path / "demo.env"
    demo_env.write_text("")
    result = deploy_env.deploy("v1.0.0", DEPLOY_DEMO_ENV_FILE=str(demo_env))
    assert result.returncode == 0, result.stderr
    assert "systemctl restart downtime-demo" in deploy_env.call_lines()
    (tmp_path / "bin" / "sudo").write_text(
        STUB_LOG + 'case "$*" in *downtime-demo*) exit 1;; esac\n' + STUB_SUDO_TAIL
    )
    result = deploy_env.deploy("v1.1.0", DEPLOY_DEMO_ENV_FILE=str(demo_env))
    assert result.returncode == 0, result.stderr
    assert "warning: demo update failed" in result.stderr


@pytest.mark.story("U498")
def test_failed_migration_leaves_current_and_never_restarts(deploy_env):
    assert deploy_env.deploy("v1.0.0").returncode == 0
    before = deploy_env.current()
    deploy_env.mark_calls()
    result = deploy_env.deploy("v1.2.0-badmigrate")
    assert result.returncode == 1
    assert "failed before the switch. v1.0.0 is still live." in result.stderr
    assert deploy_env.current() == before
    assert not any(c.startswith("systemctl") for c in deploy_env.call_lines())
    assert deploy_env.state.read_text() == "v1.0.0"
    assert len(deploy_env.releases()) == 1


@pytest.mark.story("U498")
@pytest.mark.parametrize("tag", ["v1.3.0-badhealth", "v1.4.0-badpage"])
def test_failed_check_switches_back_to_previous_release(deploy_env, tag):
    assert deploy_env.deploy("v1.0.0").returncode == 0
    before = deploy_env.current()
    deploy_env.mark_calls()
    result = deploy_env.deploy(tag)
    assert result.returncode == 1
    assert "Rolled back to v1.0.0" in result.stderr
    assert deploy_env.current() == before
    assert len(deploy_env.restarts()) == 2
    assert deploy_env.state.read_text() == "v1.0.0"
    assert not any("manage.py migrate" in c and "stub" in c for c in deploy_env.call_lines())


@pytest.mark.story("U498")
def test_page_check_needs_the_deployed_tag(deploy_env, tmp_path):
    assert deploy_env.deploy("v1.0.0").returncode == 0
    # A page that shows another tag fails the check even with a 200.
    curl = tmp_path / "bin" / "curl"
    curl.write_text(
        curl.read_text().replace('$(cat "$cur/VERSION")', '$(sed s/v1.1.0/v0.0.1/ "$cur/VERSION")')
    )
    result = deploy_env.deploy("v1.1.0")
    assert result.returncode == 1
    assert "Rolled back to v1.0.0" in result.stderr


@pytest.mark.story("U498")
def test_no_previous_release_fails_loudly_without_switch_back(deploy_env):
    result = deploy_env.deploy("v1.3.0-badhealth")
    assert result.returncode == 1
    assert "Rolled back" not in result.stderr
    assert "ERROR: no previous release to return to" in result.stderr
    assert len(deploy_env.restarts()) == 1


@pytest.mark.story("U498")
def test_failed_return_prints_loud_error(deploy_env):
    assert deploy_env.deploy("v1.0.0").returncode == 0
    # Break the old release too: its page check fails.
    old = deploy_env.root / "releases" / "v1.0.0-20260101T000000Z"
    (old / "FAIL_PAGE").write_text("x")
    result = deploy_env.deploy("v1.3.0-badhealth")
    assert result.returncode == 1
    assert "the return to" in result.stderr
    assert "Rolled back" not in result.stderr


@pytest.mark.story("U498")
def test_missing_tag_writes_nothing(deploy_env):
    result = deploy_env.deploy("v9.9.9")
    assert result.returncode == 1
    assert "Tag v9.9.9 does not exist" in result.stderr
    assert not (deploy_env.root / "releases").exists()
    assert deploy_env.current() is None


@pytest.mark.story("U498")
def test_first_run_with_real_app_folder_exits_3_and_points_current(deploy_env):
    deploy_env.app.unlink()
    deploy_env.app.mkdir()
    result = deploy_env.deploy("v1.0.0")
    assert result.returncode == 3, result.stderr
    assert "docs/DEPLOY.md section 2" in result.stderr
    assert deploy_env.current() == "releases/v1.0.0-20260101T000000Z"
    calls = deploy_env.call_lines()
    assert not any("manage.py migrate" in c for c in calls)
    assert not any(c.startswith("systemctl") for c in calls)
    assert not deploy_env.state.exists()


@pytest.mark.story("U498")
def test_missing_deploy_root_exits_3(deploy_env):
    result = deploy_env.deploy("v1.0.0", DEPLOY_ROOT=str(deploy_env.tmp / "nope"))
    assert result.returncode == 3
    assert "docs/DEPLOY.md section 2" in result.stderr


@pytest.mark.story("U498")
def test_prune_keeps_three_newest_and_matching_worktrees(deploy_env):
    for _ in range(5):
        assert deploy_env.deploy("v1.0.0").returncode == 0
    assert len(deploy_env.releases()) == 3
    assert deploy_env.releases()[-1] == "v1.0.0-20260105T000000Z"
    listing = subprocess.run(
        ["git", "--git-dir", str(deploy_env.root / "repo.git"), "worktree", "list"],
        env=deploy_env.env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    # The bare repo line plus 3 worktrees.
    assert len(listing.strip().splitlines()) == 4


@pytest.mark.story("U317")
def test_deploy_writes_version_and_stamps_changelog_before_restart(deploy_env):
    result = deploy_env.deploy("v1.0.0")
    assert result.returncode == 0, result.stderr
    calls = deploy_env.call_lines()
    stamp = next(
        i for i, c in enumerate(calls) if "python -m core.changelog stamp --tag v1.0.0" in c
    )
    assert stamp < calls.index("systemctl restart downtime")


@pytest.mark.story("U317")
def test_deploy_stamp_failure_only_warns(deploy_env, tmp_path):
    (tmp_path / "python-stub").write_text(
        STUB_PYTHON.replace("case ", 'if [ "$1" = -m ]; then exit 3; fi\ncase ', 1)
    )
    result = deploy_env.deploy("v1.0.0")
    assert result.returncode == 0, result.stderr
    assert "warning: changelog stamp failed" in result.stderr
    assert deploy_env.restarts()


@pytest.mark.story("U447")
def test_deploy_restarts_mail_worker_after_app(deploy_env):
    result = deploy_env.deploy("v1.0.0")
    assert result.returncode == 0, result.stderr
    calls = deploy_env.call_lines()
    assert calls.index("systemctl restart downtime") < calls.index(
        "systemctl restart downtime-mail"
    )


@pytest.mark.story("U447")
def test_deploy_mail_restart_failure_only_warns(deploy_env, tmp_path):
    (tmp_path / "bin" / "sudo").write_text(
        STUB_LOG + 'case "$*" in *downtime-mail*) exit 1;; esac\n' + STUB_SUDO_TAIL
    )
    result = deploy_env.deploy("v1.0.0")
    assert result.returncode == 0, result.stderr
    assert "warning: could not restart downtime-mail" in result.stderr
    assert deploy_env.state.read_text() == "v1.0.0"
