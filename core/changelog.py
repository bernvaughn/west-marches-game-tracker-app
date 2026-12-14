"""Changelog source: entry files, past releases and the deploy-time stamp.

This module imports no Django, so deploy.sh can run
``python -m core.changelog stamp --tag vX.Y.Z``.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

CHANGELOG_DIR = Path(__file__).resolve().parent.parent / "changelog"
ENTRIES_SUBDIR = "entries"
PAST_FILE = "past_releases.toml"
STAMP_FILE = "stamped.json"

AUDIENCES = ("everyone", "gm", "admin")
SLUG_RE = re.compile(r"^[a-z0-9-]+$")
VERSION_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
STORY_RE = re.compile(r"^[UA]\d+$")
TOOL_RE = re.compile(r"^[a-z][a-z0-9_]*$")
FIELD_RE = re.compile(r"^[a-z][a-z0-9_]*\.[A-Za-z_][A-Za-z0-9_.]*$")
ENTRY_KEYS = {"summary", "audience", "stories", "agent_tools", "agent_fields"}
MAX_SUMMARY = 300


class ChangelogError(Exception):
    """A changelog file is missing, malformed or invalid."""


@dataclass(frozen=True)
class Entry:
    key: str
    summary: str
    audience: str = "everyone"
    stories: tuple[str, ...] = ()
    agent_tools: tuple[str, ...] = ()
    agent_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class Release:
    version: str | None  # None is the "Not released yet" group
    date: datetime.date | None
    entries: tuple[Entry, ...]


def parse_version(value: str) -> tuple[int, int, int]:
    match = VERSION_RE.match(value) if isinstance(value, str) else None
    if not match:
        raise ChangelogError(f"version {value!r} must look like v1.2.3")
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def _str_list(raw: dict, key: str, pattern: re.Pattern, where: str) -> tuple[str, ...]:
    value = raw.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ChangelogError(f"{where}: {key} must be a list of strings")
    for item in value:
        if not pattern.match(item):
            raise ChangelogError(f"{where}: {key} has a bad value {item!r}")
    return tuple(value)


def _parse_entry(raw: dict, key: str, where: str, extra_keys: set[str] = frozenset()) -> Entry:
    if not isinstance(raw, dict):
        raise ChangelogError(f"{where}: entry must be a table")
    unknown = set(raw) - ENTRY_KEYS - extra_keys
    if unknown:
        raise ChangelogError(f"{where}: unknown key {sorted(unknown)[0]!r}")
    summary = raw.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ChangelogError(f"{where}: summary is required")
    if "\n" in summary or len(summary) > MAX_SUMMARY:
        raise ChangelogError(f"{where}: summary must be one line of at most {MAX_SUMMARY} chars")
    audience = raw.get("audience", "everyone")
    if audience not in AUDIENCES:
        raise ChangelogError(f"{where}: audience must be one of {', '.join(AUDIENCES)}")
    return Entry(
        key=key,
        summary=summary.strip(),
        audience=audience,
        stories=_str_list(raw, "stories", STORY_RE, where),
        agent_tools=_str_list(raw, "agent_tools", TOOL_RE, where),
        agent_fields=_str_list(raw, "agent_fields", FIELD_RE, where),
    )


def _read_toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ChangelogError(f"{path.name}: {exc}") from exc


def _load_entry_files(root: Path) -> dict[str, Entry]:
    entries: dict[str, Entry] = {}
    directory = root / ENTRIES_SUBDIR
    if not directory.is_dir():
        return entries
    for path in sorted(directory.glob("*.toml")):
        if not SLUG_RE.match(path.stem):
            raise ChangelogError(f"{path.name}: file name must match [a-z0-9-]+")
        entries[path.stem] = _parse_entry(_read_toml(path), path.stem, path.name)
    return entries


def _load_past(root: Path) -> list[Release]:
    path = root / PAST_FILE
    if not path.exists():
        return []
    data = _read_toml(path)
    unknown = set(data) - {"release"}
    if unknown:
        raise ChangelogError(f"{PAST_FILE}: unknown key {sorted(unknown)[0]!r}")
    releases = []
    for index, raw in enumerate(data.get("release", [])):
        where = f"{PAST_FILE} release {index + 1}"
        unknown = set(raw) - {"version", "date", "entries"}
        if unknown:
            raise ChangelogError(f"{where}: unknown key {sorted(unknown)[0]!r}")
        version = raw.get("version")
        parse_version(version)
        date = raw.get("date")
        if not isinstance(date, datetime.date):
            raise ChangelogError(f"{where}: date is required")
        entries = tuple(
            _parse_entry(e, f"{version}-{n + 1}", f"{where} entry {n + 1}")
            for n, e in enumerate(raw.get("entries", []))
        )
        releases.append(Release(version, date, entries))
    return releases


def _load_stamp(root: Path) -> list[dict]:
    path = root / STAMP_FILE
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        releases = data["releases"]
        for rel in releases:
            parse_version(rel["version"])
            datetime.date.fromisoformat(rel["date"])
            if not all(isinstance(k, str) for k in rel["entries"]):
                raise ValueError("entries must be strings")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ChangelogError(f"{STAMP_FILE}: {exc}") from exc
    return releases


_cache: dict[Path, tuple[float, list[Release]]] = {}


def _newest_mtime(root: Path) -> float:
    paths = [root / PAST_FILE, root / STAMP_FILE, root / ENTRIES_SUBDIR]
    paths += list((root / ENTRIES_SUBDIR).glob("*.toml"))
    times = [p.stat().st_mtime for p in paths if p.exists()]
    return max(times, default=0.0)


def load_changelog(root: Path = CHANGELOG_DIR) -> list[Release]:
    """Return releases newest first. Unreleased entries come first, with version None."""
    root = Path(root)
    mtime = _newest_mtime(root)
    cached = _cache.get(root)
    if cached and cached[0] == mtime:
        return cached[1]

    files = _load_entry_files(root)
    merged: dict[str, tuple[datetime.date, list[Entry]]] = {}
    for past in _load_past(root):
        slot = merged.setdefault(past.version, (past.date, []))
        slot[1].extend(past.entries)
    stamped_keys: set[str] = set()
    for rel in _load_stamp(root):
        slot = merged.setdefault(rel["version"], (datetime.date.fromisoformat(rel["date"]), []))
        for key in rel["entries"]:
            if key in files:
                slot[1].append(files[key])
                stamped_keys.add(key)
    result: list[Release] = []
    unreleased = tuple(e for k, e in files.items() if k not in stamped_keys)
    if unreleased:
        result.append(Release(None, None, unreleased))
    for version in sorted(merged, key=parse_version, reverse=True):
        date, entries = merged[version]
        if entries:
            result.append(Release(version, date, tuple(entries)))
    _cache[root] = (mtime, result)
    return result


def releases_since(releases: list[Release], since: str | None) -> list[Release]:
    """Keep releases newer than ``since``, plus the unreleased group."""
    if not since:
        return list(releases)
    floor = parse_version(since)
    return [r for r in releases if r.version is None or parse_version(r.version) > floor]


# --- deploy-time stamp ---------------------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=True,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or exc
        raise ChangelogError(f"git {' '.join(args)} failed: {detail}") from exc
    return done.stdout


def _entry_keys(paths: str) -> list[str]:
    keys = []
    for line in paths.splitlines():
        path = Path(line.strip())
        if path.suffix == ".toml" and path.parent.name == ENTRIES_SUBDIR:
            keys.append(path.stem)
    return keys


def stamp(repo_dir: Path, tag: str) -> dict:
    """Assign each entry file to the first release tag that added it."""
    repo = Path(repo_dir)
    ceiling = parse_version(tag)
    tags = sorted(
        (t for t in _git(repo, "tag", "--list", "v*").split() if VERSION_RE.match(t)),
        key=parse_version,
    )
    tags = [t for t in tags if parse_version(t) <= ceiling]
    if tag not in tags:
        raise ChangelogError(f"tag {tag} not found in {repo}")
    pathspec = f"changelog/{ENTRIES_SUBDIR}/"
    releases = []
    previous = None
    for current in tags:
        if previous is None:
            out = _git(repo, "ls-tree", "-r", "--name-only", current, "--", pathspec)
        else:
            out = _git(
                repo,
                "diff",
                "--name-only",
                "--no-renames",
                "--diff-filter=A",
                previous,
                current,
                "--",
                pathspec,
            )
        date = _git(repo, "log", "-1", "--format=%cs", current).strip()
        releases.append({"version": current, "date": date, "entries": sorted(_entry_keys(out))})
        previous = current
    assigned = {k for r in releases for k in r["entries"]}
    checkout = repo / "changelog" / ENTRIES_SUBDIR
    leftover = sorted(p.stem for p in checkout.glob("*.toml") if p.stem not in assigned)
    releases[-1]["entries"] = sorted(releases[-1]["entries"] + leftover)
    return {"tag": tag, "releases": [r for r in releases if r["entries"]]}


def write_stamp(data: dict, root: Path = CHANGELOG_DIR) -> Path:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    target = root / STAMP_FILE
    fd, tmp = tempfile.mkstemp(dir=root, prefix=".stamped-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m core.changelog")
    sub = parser.add_subparsers(dest="command", required=True)
    stamp_cmd = sub.add_parser("stamp", help="write changelog/stamped.json for a release tag")
    stamp_cmd.add_argument("--tag", required=True)
    stamp_cmd.add_argument("--repo", default=str(CHANGELOG_DIR.parent))
    args = parser.parse_args(argv)
    try:
        repo = Path(args.repo)
        data = stamp(repo, args.tag)
        write_stamp(data, repo / "changelog")
    except ChangelogError as exc:
        print(f"changelog stamp failed: {exc}", file=sys.stderr)
        return 1
    count = sum(len(r["entries"]) for r in data["releases"])
    print(
        f"changelog stamped: {count} entries in {len(data['releases'])} releases up to {args.tag}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
