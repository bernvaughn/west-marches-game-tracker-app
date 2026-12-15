"""Decide and make the weekly GitHub release.

Run by `.github/workflows/weekly-release.yml`. It needs the `gh` CLI and a token
that can write contents and dispatch workflows.

Rules (owner decisions, 2026-12-05):
- Skip when nothing changed since the last release, or only docs changed.
- Skip unless CI on the head of `main` is finished and green.
- Bump the middle number when any merged PR has the `feature` or `enhancement` label, or a title
  that starts like a user story ("U186:", "A37:"). Otherwise bump the last number.
- Publish the release, then start the deploy by hand. A release made with the
  workflow token does not start `deploy.yml` on its own.

A release covers up to 1,000 commits. More than that stops with "Release by hand".

With `--dry-run` it does every check and publishes nothing.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

FEATURE_LABELS = {"feature", "enhancement"}
STORY_TITLE = re.compile(r"^[UA]\d+\b")
REQUIRED_CHECKS = ("pytest", "ruff", "pip-audit")
GOOD_CONCLUSIONS = {"success", "skipped", "neutral"}
SELF_CHECK_NAME = "weekly release"
MAX_COMMITS = 1000
PAGE = 100
FILES_CAP = 300  # the compare API lists at most 300 files
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


def docs_only(paths: list[str]) -> bool:
    """True when every changed path is documentation."""
    return bool(paths) and all(p.startswith("docs/") or p.endswith(".md") for p in paths)


def is_feature(pr: dict) -> bool:
    """A merged PR counts as a user-visible feature."""
    labels = {label.lower() for label in pr.get("labels", [])}
    return bool(labels & FEATURE_LABELS) or bool(STORY_TITLE.match(pr.get("title", "")))


def next_tag(last_tag: str, prs: list[dict]) -> tuple[str, str]:
    """Return (new tag, reason)."""
    match = TAG.match(last_tag)
    if not match:
        raise ValueError(f"Last release tag {last_tag!r} is not vX.Y.Z.")
    major, minor, patch = (int(n) for n in match.groups())
    features = [pr for pr in prs if is_feature(pr)]
    if features:
        shown = ", ".join(f"#{pr['number']}" for pr in features[:8])
        return f"v{major}.{minor + 1}.0", f"Middle number: new for users in {shown}."
    return f"v{major}.{minor}.{patch + 1}", "Last number: no feature PRs, only fixes and tweaks."


def ci_problem(check_runs: list[dict]) -> str | None:
    """Return why CI is not ready, or None when it is finished and green."""
    runs = [r for r in check_runs if r["name"] != SELF_CHECK_NAME]
    names = {r["name"] for r in runs}
    missing = [n for n in REQUIRED_CHECKS if n not in names]
    if missing:
        return f"Missing checks: {', '.join(missing)}."
    for run in runs:
        if run["status"] != "completed":
            return f"Check {run['name']} is still {run['status']}."
        if run["conclusion"] not in GOOD_CONCLUSIONS:
            return f"Check {run['name']} {run['conclusion']}."
    return None


def gh(*args: str, check: bool = True) -> str:
    result = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    if check and result.returncode != 0:
        raise SystemExit(f"gh {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout


def gh_json(*args: str):
    return json.loads(gh(*args) or "null")


def summary(text: str) -> None:
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n\n")


def skip(reason: str) -> int:
    summary(f"**No release.** {reason}")
    return 0


def main_head(repo: str) -> str:
    """The sha at the tip of main."""
    return gh_json("api", f"repos/{repo}/commits/main")["sha"]


def compare_all(repo: str, base: str, head: str) -> tuple[list[dict], list[dict], dict]:
    """Read every page of the compare result. Return (commits, files, first page)."""
    url = f"repos/{repo}/compare/{base}...{head}?per_page={PAGE}"
    first = gh_json("api", f"{url}&page=1")
    total = first["total_commits"]
    if total > MAX_COMMITS:
        raise SystemExit(f"{total} commits since {base}, more than {MAX_COMMITS}. Release by hand.")
    commits = list(first["commits"])
    for page in range(2, -(-total // PAGE) + 1):
        commits += gh_json("api", f"{url}&page={page}")["commits"]
    if len(commits) != total:
        raise SystemExit(f"Read {len(commits)} of {total} commits. Release by hand.")
    if commits and commits[-1]["sha"] != head:
        raise SystemExit(f"The last commit is not the head {head[:7]}. Release by hand.")
    return commits, first.get("files") or [], first


def merged_prs(repo: str, commits: list[dict], first: dict) -> list[dict]:
    """Merged PRs whose merge commit is in `commits`, found with one list call."""
    since = first["merge_base_commit"]["commit"]["committer"]["date"][:10]
    day = datetime.date.fromisoformat(since) - datetime.timedelta(days=1)
    prs = gh_json(
        "pr",
        "list",
        "--repo",
        repo,
        "--state",
        "merged",
        "--base",
        "main",
        "--search",
        f"merged:>={day.isoformat()}",
        "--limit",
        str(MAX_COMMITS),
        "--json",
        "number,title,labels,mergeCommit",
    )
    shas = {c["sha"] for c in commits}
    found = [
        {
            "number": pr["number"],
            "title": pr["title"],
            "labels": [label["name"] for label in pr.get("labels", [])],
        }
        for pr in prs or []
        if (pr.get("mergeCommit") or {}).get("oid") in shas
    ]
    return sorted(found, key=lambda p: p["number"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    repo, mode = args.repo, "DRY RUN" if args.dry_run else "LIVE"
    if not repo:
        raise SystemExit("Pass --repo owner/name.")

    releases = gh_json(
        "release",
        "list",
        "--repo",
        repo,
        "--exclude-drafts",
        "--exclude-pre-releases",
        "--limit",
        "1",
        "--json",
        "tagName",
    )
    if not releases:
        raise SystemExit("No earlier release found. Make the first one by hand.")
    last_tag = releases[0]["tagName"]

    head = main_head(repo)
    commits, files, first = compare_all(repo, last_tag, head)
    if not commits:
        return skip(f"Nothing new since {last_tag}.")
    if len(files) < FILES_CAP and docs_only([f["filename"] for f in files]):
        return skip(f"Only docs changed since {last_tag}.")

    problem = ci_problem(
        gh_json("api", f"repos/{repo}/commits/{head}/check-runs?per_page=100")["check_runs"]
    )
    if problem:
        return skip(f"CI on {head[:7]} is not green. {problem}")

    prs = merged_prs(repo, commits, first)
    tag, reason = next_tag(last_tag, prs)
    if gh("release", "view", tag, "--repo", repo, check=False):
        raise SystemExit(f"Release {tag} already exists.")
    lines = [
        f"### Weekly release {tag} ({mode})",
        f"Last release {last_tag}. {len(commits)} commits, head `{head[:7]}`, CI green.",
        f"**{reason}**",
        "",
        "Merged PRs:",
    ]
    lines += [
        f"- #{p['number']} {p['title']}" + (" (feature)" if is_feature(p) else "") for p in prs
    ]
    summary("\n".join(lines))

    if args.dry_run:
        return skip(f"Dry run. Would publish {tag} on {head[:7]} and start the deploy.")

    gh(
        "release",
        "create",
        tag,
        "--repo",
        repo,
        "--target",
        head,
        "--title",
        tag,
        "--generate-notes",
        "--notes",
        f"Version rule: {reason}",
    )
    gh("workflow", "run", "deploy.yml", "--repo", repo, "-f", f"tag={tag}")
    started = time.time()
    run_id = ""
    while not run_id and time.time() - started < 120:
        time.sleep(10)
        runs = gh_json(
            "run",
            "list",
            "--repo",
            repo,
            "--workflow",
            "deploy.yml",
            "--event",
            "workflow_dispatch",
            "--limit",
            "5",
            "--json",
            "databaseId,createdAt,headBranch",
        )
        for run in runs:
            if run["headBranch"] == tag or run["createdAt"] >= time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime(started - 5)
            ):
                run_id = str(run["databaseId"])
                break
    if not run_id:
        raise SystemExit(f"Published {tag}, but the deploy run did not start. Run deploy by hand.")
    summary(f"Published {tag}. Deploy run: https://github.com/{repo}/actions/runs/{run_id}")
    watch = subprocess.run(
        ["gh", "run", "watch", run_id, "--repo", repo, "--exit-status"], check=False
    )
    return watch.returncode


if __name__ == "__main__":
    sys.exit(main())
