"""Guard tests for docs/stories/ and the index builder (core.stories)."""

from __future__ import annotations

import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from core.stories import (
    INDEX_NAME,
    REPO_ROOT,
    STORY_LINE,
    load_stories,
    render_index,
)

pytestmark = pytest.mark.story("U530")

# Ids that were defined twice before the split. Tests use them, so they stay.
KNOWN_DOUBLE_IDS = {
    "A83",
    "A84",
    "A85",
    "A86",
    "A87",
    "D1",
    "D2",
    "D3",
    "D4",
    "D5",
    "U112",
    "U113",
    "U124",
    "U320",
    "U362",
    "U408",
}

# Test markers that match no story today. The list may only shrink.
KNOWN_UNINDEXED_TEST_IDS = set(
    """A B C0 ClosingSoon FOUNDATION I166 MAP_CONTRACT N2 R57-first-class-traits
    S4 S5 S6 S8 S9 S10 S11 U49 U54 U66 U76 WISHLIST""".split()
) | {"Shop weight column", "menu search"}

STORY_MARK = re.compile(r"mark\.story\(([^)]*)\)")
QUOTED = re.compile(r'"([^"]*)"')


def _test_story_ids() -> set[str]:
    found: set[str] = set()
    for path in REPO_ROOT.rglob("*.py"):
        parts = path.relative_to(REPO_ROOT).parts
        if any(p.startswith((".", "~")) or p == "node_modules" for p in parts):
            continue
        if not (path.name.startswith("test_") or path.name == "conftest.py"):
            continue
        for call in STORY_MARK.findall(path.read_text(encoding="utf-8")):
            found.update(QUOTED.findall(call))
    return found


def _write(directory: Path, name: str, text: str) -> None:
    (directory / name).write_text(text, encoding="utf-8")


def test_no_new_double_ids():
    counts = Counter(story.id for story in load_stories())
    doubled = {story_id for story_id, count in counts.items() if count > 1}
    assert doubled - KNOWN_DOUBLE_IDS == set(), "take the id from the PR number: U<PR>, or U<PR>01"
    assert KNOWN_DOUBLE_IDS - doubled == set(), "remove ids that are no longer doubled"


def _unknown_ids(values, indexed):
    unknown = set()
    for value in values:
        ends = value.split("-") if re.fullmatch(r"[A-Z]\d+-[A-Z]?\d+", value) else [value]
        ends = [e if e[0].isalpha() else value[0] + e for e in ends]
        if not all(end in indexed for end in ends):
            unknown.add(value)
    return unknown


def test_test_story_ids_are_indexed():
    indexed = {story.id for story in load_stories()}
    unknown = _unknown_ids(_test_story_ids(), indexed)
    assert unknown - KNOWN_UNINDEXED_TEST_IDS == set(), "add the story to docs/stories/"
    assert KNOWN_UNINDEXED_TEST_IDS & indexed == set(), "remove ids that are now indexed"


def test_user_stories_md_holds_no_stories():
    lines = (REPO_ROOT / "docs" / "USER_STORIES.md").read_text(encoding="utf-8").splitlines()
    assert not [line for line in lines if STORY_LINE.match(line)], (
        "add the story to a file in docs/stories/"
    )


def test_title_with_question_mark_and_note_line(tmp_path):
    _write(
        tmp_path,
        "a.md",
        "## Round 3: x (2026-01-01)\n\n"
        "**U1 Where can I buy this?** As a player. *(shops)*\n"
        "**U154 Give items a weight** and **U152 Other.** note.\n",
    )
    loaded = load_stories(tmp_path)
    assert [(s.id, s.title) for s in loaded] == [("U1", "Where can I buy this?")]


def test_bullets_join_text(tmp_path):
    _write(tmp_path, "a.md", "**U1 One.** Sentence.\n- first\n- second\n")
    assert load_stories(tmp_path)[0].text == "first second "


def test_missing_directory_is_empty(tmp_path):
    assert load_stories(tmp_path / "nope") == []


def test_pr_number_ids_are_found_and_match_markers(tmp_path):
    _write(
        tmp_path,
        "round-pr2330-x.md",
        "## PR 2330: x (2026-12-27)\n\n**U233001 One.** a\n**U233002 Two.** b\n",
    )
    ids = {story.id for story in load_stories(tmp_path)}
    assert ids == {"U233001", "U233002"}
    assert _unknown_ids({"U233001", "U233001-U233002", "U233003"}, ids) == {"U233003"}


def test_local_index_is_not_a_story_file(tmp_path):
    _write(tmp_path, "a.md", "**U1 One.** x\n**U2 Two.** y\n")
    before = load_stories(tmp_path)
    _write(tmp_path, INDEX_NAME, render_index(tmp_path))
    assert load_stories(tmp_path) == before


def _index_is_tracked(root: Path) -> bool:
    result = subprocess.run(
        ["git", "ls-files", f"docs/stories/{INDEX_NAME}"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return bool(result.stdout.strip())


@pytest.mark.skipif(shutil.which("git") is None, reason="git is missing")
def test_index_is_not_tracked():
    if not (REPO_ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    assert not _index_is_tracked(REPO_ROOT), "git rm docs/stories/INDEX.md; it is not tracked"


@pytest.mark.skipif(shutil.which("git") is None, reason="git is missing")
def test_tracked_index_guard_fails_when_added(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "docs" / "stories").mkdir(parents=True)
    assert not _index_is_tracked(tmp_path)
    _write(tmp_path / "docs" / "stories", INDEX_NAME, "x\n")
    subprocess.run(["git", "add", f"docs/stories/{INDEX_NAME}"], cwd=tmp_path, check=True)
    assert _index_is_tracked(tmp_path)


def test_double_id_gives_two_rows(tmp_path):
    _write(tmp_path, "a.md", "**U1 One | pipe.** x\n")
    _write(tmp_path, "b.md", "**U1 Two.** y\n")
    index = render_index(tmp_path)
    assert index.count("| U1 |") == 2
    assert "One \\| pipe" in index
    assert index.endswith("\n")
