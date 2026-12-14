"""Tests for the changelog loader and the deploy-time stamp. No database needed."""

import datetime
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core import changelog
from core.changelog import (
    ChangelogError,
    load_changelog,
    parse_version,
    releases_since,
    stamp,
    write_stamp,
)

pytestmark = pytest.mark.story("U317")


def put_entry(root, slug, body='summary = "You can do a thing."\n'):
    path = root / "entries" / f"{slug}.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    return path


def put_stamp(root, releases):
    (root / "stamped.json").write_text(json.dumps({"tag": "x", "releases": releases}))


PAST = """
[[release]]
version = "v1.0.0"
date = 2026-01-02
[[release.entries]]
summary = "Old thing."
[[release]]
version = "v1.10.0"
date = 2026-03-04
[[release.entries]]
summary = "Newer thing."
audience = "gm"
"""


def test_load_orders_newest_first_with_unreleased_on_top(tmp_path):
    (tmp_path / "past_releases.toml").write_text(PAST)
    put_entry(tmp_path, "stamped-one")
    put_entry(tmp_path, "fresh-one")
    put_stamp(
        tmp_path,
        [{"version": "v1.9.0", "date": "2026-02-01", "entries": ["stamped-one", "gone"]}],
    )
    releases = load_changelog(tmp_path)
    assert [r.version for r in releases] == [None, "v1.10.0", "v1.9.0", "v1.0.0"]
    assert [e.key for e in releases[0].entries] == ["fresh-one"]
    assert releases[1].date == datetime.date(2026, 3, 4)
    assert releases[1].entries[0].audience == "gm"
    assert [e.key for e in releases[2].entries] == ["stamped-one"]


def test_empty_directory_loads_nothing(tmp_path):
    assert load_changelog(tmp_path) == []


@pytest.mark.parametrize(
    "body",
    [
        "",
        'summary = ""\n',
        'summary = "a\\nb"\n',
        'summary = "' + "x" * 301 + '"\n',
        'summary = "ok"\naudience = "nobody"\n',
        'summary = "ok"\nstories = ["X1"]\n',
        'summary = "ok"\nagent_tools = ["Bad Name"]\n',
        'summary = "ok"\nagent_fields = ["nodot"]\n',
        'summary = "ok"\nversion = "v1.0.0"\n',
        "summary = ",
    ],
)
def test_bad_entry_raises_naming_file(tmp_path, body):
    put_entry(tmp_path, "bad-one", body)
    with pytest.raises(ChangelogError, match="bad-one.toml"):
        load_changelog(tmp_path)


def test_bad_slug_raises(tmp_path):
    put_entry(tmp_path, "Bad_Slug")
    with pytest.raises(ChangelogError, match="file name"):
        load_changelog(tmp_path)


def test_full_entry_fields(tmp_path):
    put_entry(
        tmp_path,
        "full",
        'summary = "Agents can list it."\naudience = "admin"\nstories = ["A68"]\n'
        'agent_tools = ["list_changelog"]\nagent_fields = ["whoami.app_version"]\n',
    )
    entry = load_changelog(tmp_path)[0].entries[0]
    assert (entry.audience, entry.stories) == ("admin", ("A68",))
    assert entry.agent_tools == ("list_changelog",)
    assert entry.agent_fields == ("whoami.app_version",)


@pytest.mark.parametrize(
    "body",
    [
        '[[release]]\nversion = "1.0"\ndate = 2026-01-01\n',
        '[[release]]\nversion = "v1.0.0"\n',
        '[[release]]\nversion = "v1.0.0"\ndate = 2026-01-01\nextra = 1\n',
    ],
)
def test_bad_past_releases_raise(tmp_path, body):
    (tmp_path / "past_releases.toml").write_text(body)
    with pytest.raises(ChangelogError):
        load_changelog(tmp_path)


def test_bad_stamp_raises(tmp_path):
    (tmp_path / "stamped.json").write_text("{not json")
    with pytest.raises(ChangelogError, match="stamped.json"):
        load_changelog(tmp_path)


def test_releases_since(tmp_path):
    (tmp_path / "past_releases.toml").write_text(PAST)
    put_entry(tmp_path, "fresh")
    releases = load_changelog(tmp_path)
    assert [r.version for r in releases_since(releases, "v1.0.0")] == [None, "v1.10.0"]
    assert [r.version for r in releases_since(releases, "v1.10.0")] == [None]
    assert len(releases_since(releases, None)) == 3
    with pytest.raises(ChangelogError):
        releases_since(releases, "latest")


def test_cache_reloads_after_file_change(tmp_path):
    put_entry(tmp_path, "one")
    assert len(load_changelog(tmp_path)[0].entries) == 1
    path = put_entry(tmp_path, "two")
    future = time.time() + 5
    import os

    os.utime(path, (future, future))
    assert len(load_changelog(tmp_path)[0].entries) == 2


def test_parse_version():
    assert parse_version("v1.2.10") == (1, 2, 10)
    for bad in ("1.2.3", "v1.2", "v1.2.3-rc1"):
        with pytest.raises(ChangelogError):
            parse_version(bad)


def test_real_changelog_directory_loads():
    root = Path(changelog.__file__).resolve().parent.parent / "changelog"
    assert root.is_dir()
    load_changelog(root)


# --- stamp ---------------------------------------------------------------------------------


def git(repo, *args, date="2026-05-01T12:00:00"):
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "HOME": str(repo),
    }
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def commit_entry(repo, slug, tag, date):
    put_entry(repo / "changelog", slug)
    git(repo, "add", "-A")
    git(repo, "commit", "-m", slug, date=date)
    if tag:
        git(repo, "tag", tag, date=date)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    commit_entry(tmp_path, "first", "v1.0.0", "2026-05-01T12:00:00")
    commit_entry(tmp_path, "second", "v1.1.0", "2026-05-08T12:00:00")
    commit_entry(tmp_path, "third", "not-a-version", "2026-05-09T12:00:00")
    commit_entry(tmp_path, "fourth", "v1.2.0", "2026-05-15T12:00:00")
    return tmp_path


def test_stamp_assigns_entries_to_first_tag(repo):
    data = stamp(repo, "v1.2.0")
    assert data["tag"] == "v1.2.0"
    assert data["releases"] == [
        {"version": "v1.0.0", "date": "2026-05-01", "entries": ["first"]},
        {"version": "v1.1.0", "date": "2026-05-08", "entries": ["second"]},
        {"version": "v1.2.0", "date": "2026-05-15", "entries": ["fourth", "third"]},
    ]


def test_stamp_for_older_tag_ignores_newer_ones(repo):
    data = stamp(repo, "v1.1.0")
    assert [r["version"] for r in data["releases"]] == ["v1.0.0", "v1.1.0"]


def test_stamp_puts_untracked_files_on_the_tag(repo):
    put_entry(repo / "changelog", "uncommitted")
    data = stamp(repo, "v1.2.0")
    assert "uncommitted" in data["releases"][-1]["entries"]


def test_stamp_unknown_tag_raises(repo):
    with pytest.raises(ChangelogError):
        stamp(repo, "v9.9.9")


def test_written_stamp_feeds_the_loader(repo):
    write_stamp(stamp(repo, "v1.2.0"), repo / "changelog")
    releases = load_changelog(repo / "changelog")
    assert [r.version for r in releases] == ["v1.2.0", "v1.1.0", "v1.0.0"]


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "core.changelog", *args], capture_output=True, text=True
    )


def test_cli_stamp_writes_file_and_exits_zero(repo):
    result = run_cli("stamp", "--tag", "v1.2.0", "--repo", str(repo))
    assert result.returncode == 0, result.stderr
    assert (repo / "changelog" / "stamped.json").exists()
    assert "v1.2.0" in result.stdout


def test_cli_stamp_failure_exits_one(repo):
    result = run_cli("stamp", "--tag", "v9.9.9", "--repo", str(repo))
    assert result.returncode == 1
    assert "failed" in result.stderr
