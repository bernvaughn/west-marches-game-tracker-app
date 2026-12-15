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


# --- whole run with a fake gh ---

from scripts import weekly_release as wr  # noqa: E402


def make_commits(n):
    return [{"sha": f"{i:040x}"} for i in range(1, n + 1)]


class FakeGh:
    def __init__(self, n, files, prs=()):
        self.commits = make_commits(n)
        self.files = files
        self.prs = list(prs)
        self.calls = []

    def __call__(self, *args, check=True):
        import json

        self.calls.append(args)
        if args[0] == "release" and args[1] == "list":
            return json.dumps([{"tagName": "v1.7.0"}])
        if args[0] == "release" and args[1] == "view":
            return ""
        if args[0] == "api":
            url = args[1]
            if url.endswith("/commits/main"):
                return json.dumps({"sha": self.commits[-1]["sha"]})
            if "/compare/" in url:
                page = int(url.rsplit("page=", 1)[1])
                body = {
                    "total_commits": len(self.commits),
                    "commits": self.commits[(page - 1) * 100 : page * 100],
                    "merge_base_commit": {
                        "commit": {"committer": {"date": "2026-12-07T03:50:00Z"}}
                    },
                }
                if page == 1:
                    body["files"] = [{"filename": f} for f in self.files]
                return json.dumps(body)
            if "check-runs" in url:
                return json.dumps({"check_runs": GREEN})
        if args[0] == "pr":
            return json.dumps(self.prs)
        if args[0] == "run":
            return json.dumps(
                [{"databaseId": 7, "createdAt": "2999-01-01T00:00:00Z", "headBranch": "x"}]
            )
        return ""

    def pages(self):
        return [c for c in self.calls if c[0] == "api" and "/compare/" in c[1]]


@pytest.fixture
def harness(monkeypatch, tmp_path):
    out = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(out))
    monkeypatch.setattr(wr.time, "sleep", lambda s: None)
    monkeypatch.setattr(wr.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0})())

    def go(fake, *flags):
        monkeypatch.setattr(wr, "gh", fake)
        monkeypatch.setattr(wr.sys, "argv", ["x", "--repo", "o/r", *flags])
        code = wr.main()
        return code, out.read_text() if out.exists() else ""

    return go


@pytest.mark.story("U362")
def test_318_commits_over_four_pages(harness):
    commits = make_commits(318)
    fake = FakeGh(
        318,
        [f"app/f{i}.py" for i in range(300)],
        prs=[
            {
                "number": 5,
                "title": "Add thing",
                "labels": [{"name": "enhancement"}],
                "mergeCommit": {"oid": commits[150]["sha"]},
            },
            {"number": 6, "title": "Outside", "labels": [], "mergeCommit": {"oid": "f" * 40}},
        ],
    )
    code, text = harness(fake)
    assert code == 0
    assert len(fake.pages()) == 4
    head = commits[-1]["sha"]
    create = next(c for c in fake.calls if c[:2] == ("release", "create"))
    assert create[2] == "v1.8.0"
    assert create[create.index("--target") + 1] == head
    assert "318 commits" in text and head[:7] in text
    assert "#5 Add thing" in text and "#6" not in text


@pytest.mark.story("U362")
def test_over_limit_stops_with_number(harness):
    fake = FakeGh(1001, ["a.py"])
    with pytest.raises(SystemExit) as err:
        harness(fake)
    assert "1001" in str(err.value) and "Release by hand" in str(err.value)
    assert len(fake.pages()) == 1


@pytest.mark.story("U362")
def test_300_docs_files_are_not_docs_only(harness):
    fake = FakeGh(3, [f"docs/f{i}.md" for i in range(300)])
    code, text = harness(fake, "--dry-run")
    assert "Only docs" not in text
    assert "Weekly release v1.7.1" in text


@pytest.mark.story("U362")
def test_few_docs_files_still_skip(harness):
    code, text = harness(FakeGh(3, ["docs/a.md"]))
    assert "Only docs" in text
