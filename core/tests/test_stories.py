"""Guard tests for docs/stories/ and the index builder (core.stories)."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

from core import stories as stories_module
from core.stories import (
    INDEX_NAME,
    REPO_ROOT,
    STORIES_DIR,
    STORY_LINE,
    load_stories,
    main,
    next_free_ids,
    next_round,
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
    S4 S5 S6 S8 S9 S10 S11 U49 U54 U66 U76 U533 WISHLIST""".split()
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


def test_index_is_current():
    committed = (STORIES_DIR / INDEX_NAME).read_text(encoding="utf-8")
    assert render_index() == committed, "run uv run python -m core.stories"


def test_no_new_double_ids():
    counts = Counter(story.id for story in load_stories())
    doubled = {story_id for story_id, count in counts.items() if count > 1}
    assert doubled - KNOWN_DOUBLE_IDS == set(), "take the next free id from INDEX.md"
    assert KNOWN_DOUBLE_IDS - doubled == set(), "remove ids that are no longer doubled"


def test_test_story_ids_are_indexed():
    indexed = {story.id for story in load_stories()}
    unknown = set()
    for value in _test_story_ids():
        ends = value.split("-") if re.fullmatch(r"[A-Z]\d+-[A-Z]?\d+", value) else [value]
        ends = [e if e[0].isalpha() else value[0] + e for e in ends]
        if not all(end in indexed for end in ends):
            unknown.add(value)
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


def test_next_ids_and_round(tmp_path):
    _write(tmp_path, "a.md", "## Round 4: a\n\n**U9 A.** x\n**A2 B.** y\n")
    _write(tmp_path, "b.md", "## Round 7: b\n\n**U3 C.** z\n")
    assert next_free_ids(load_stories(tmp_path)) == {"A": "A3", "U": "U10"}
    assert next_round(tmp_path) == 8


def test_double_id_gives_two_rows(tmp_path):
    _write(tmp_path, "a.md", "**U1 One | pipe.** x\n")
    _write(tmp_path, "b.md", "**U1 Two.** y\n")
    index = render_index(tmp_path)
    assert index.count("| U1 |") == 2
    assert "One \\| pipe" in index
    assert index.endswith("\n")


def test_check_exits_one_on_stale_index(tmp_path, monkeypatch):
    _write(tmp_path, "a.md", "**U1 One.** x\n")
    _write(tmp_path, INDEX_NAME, "old\n")
    monkeypatch.setattr(stories_module, "STORIES_DIR", tmp_path)
    monkeypatch.setattr(stories_module, "render_index", lambda: render_index(tmp_path))
    assert main(["--check"]) == 1
    assert main([]) == 0
    assert main(["--check"]) == 0
