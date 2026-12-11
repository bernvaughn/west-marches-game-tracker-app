"""Tests for the weekly release rules (no network)."""

import pytest

from scripts.weekly_release import ci_problem, docs_only, is_feature, next_tag


def run(name, status="completed", conclusion="success"):
    return {"name": name, "status": status, "conclusion": conclusion}


GREEN = [run("pytest"), run("ruff"), run("pip-audit")]


def test_docs_only():
    assert docs_only(["docs/USER_STORIES.md", "README.md"])
    assert not docs_only(["docs/a.md", "agent_access/models.py"])
    assert not docs_only([])


def test_feature_by_label_or_story_title():
    assert is_feature({"number": 1, "title": "Anything", "labels": ["Feature"]})
    assert is_feature({"number": 9, "title": "Anything", "labels": ["enhancement"]})
    assert is_feature({"number": 2, "title": "U186: item icon", "labels": []})
    assert is_feature({"number": 3, "title": "A37: change pending", "labels": []})
    assert not is_feature({"number": 4, "title": "Fix approving an item", "labels": []})
    assert not is_feature({"number": 5, "title": "Update docs", "labels": ["docs"]})


def test_bump_middle_for_feature():
    tag, reason = next_tag("v1.5.3", [{"number": 7, "title": "U9: x", "labels": []}])
    assert tag == "v1.6.0"
    assert "#7" in reason


def test_bump_last_for_fixes():
    tag, _ = next_tag("v1.5.3", [{"number": 7, "title": "Fix thing", "labels": []}])
    assert tag == "v1.5.4"


def test_bad_tag_refused():
    with pytest.raises(ValueError):
        next_tag("release-1", [])


def test_ci_green():
    assert ci_problem(GREEN) is None


def test_ci_ignores_its_own_run():
    assert ci_problem([*GREEN, run("weekly release", "in_progress", None)]) is None


@pytest.mark.parametrize(
    "runs, text",
    [
        ([run("pytest"), run("ruff")], "Missing checks: pip-audit"),
        ([*GREEN, run("extra", "in_progress", None)], "still in_progress"),
        ([run("pytest", conclusion="failure"), run("ruff"), run("pip-audit")], "failure"),
    ],
)
def test_ci_not_ready(runs, text):
    assert text in ci_problem(runs)
