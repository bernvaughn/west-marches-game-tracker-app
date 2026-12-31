# Instructions for coding agents

This is a Django app with a `uv` environment. Run every command from the repo root. Set `export DJANGO_DEBUG=1` first; without it the app refuses to start.

## Before you push

Run these, in this order, with no file arguments, and fix everything they report:

1. `uv run ruff format`
2. `uv run ruff check`
3. `uv run pytest path/to/test_file.py` for the test files of each app you changed.

Do not run the full suite (`uv run pytest` with no path) yourself. It takes many minutes and loads the machine. CI runs it on every PR.

Do not push while ruff fails or one of your own tests fails.

## After you open the PR

CI runs `ruff check`, `ruff format --check` and the full `pytest -q`.

1. Watch it: `gh pr checks <PR number> --watch`.
2. If a check is red, read the log with `gh run view <run id> --log-failed`, fix the cause, push, and watch again.
3. Move the task to review only when CI is green. A red CI means a rework cycle.

## How to size a task

Long tasks stall agents. Keep each task small.

**Planner:**
- Split a task that would touch more than 8 files or change more than about 500 lines.
- Give each task 5 or fewer acceptance items.
- Make each part reviewable and mergeable on its own.
- Order the parts so each builds on a merged one: data and models first, then views and forms, then polish and docs.
- For each part, list the files it touches and a one-line summary in the plan.
- Create the later parts as child tasks of the parent, and say so in the plan.

**Builder:**
- If the work grows more than 3 files past the plan's file list, stop and say so in a comment.
- Never run the full test suite. CI does.

## Lint facts

- Line length is 100. Files end with a newline.
- Ruff skips migrations, HTML, CSS and JS. Never pass those files to ruff by hand.

## Tests

- Tag every new test with `@pytest.mark.story("<story id>")`. Look up story ids in `docs/stories/` with `git grep` or `uv run python -m core.stories`.
- Add a story to a round file in `docs/stories/`. Open the PR first; a draft is fine. The new id is `U<PR number>`, or `U<PR number>01`, `U<PR number>02` for more than one. Name a new round file `docs/stories/round-pr<PR number>-<slug>.md`. Never edit or commit `INDEX.md`. It is not tracked. If it conflicts in a merge, run `git rm docs/stories/INDEX.md` and continue.
- Browser tests need Chromium and are off by default. When you change templates, JavaScript or CSS that a browser test covers, run them (`-m browser`, steps in `README.md`). If you cannot, say so in the hand-off comment.
- CI disables migrations in tests, so a bad migration fails only on a real database.
- Some guard tests live in another app and scan the whole repo. Run them when your change touches what they guard:
  - A change to any template: `uv run pytest accounts/tests/test_one_look.py core/tests/test_one_look_contract.py`.
  - A change to the keys of `LIMITS` in `agent_access/mcp/limits.py`: `uv run pytest agent_access/tests/test_limits_contract.py`.

## Spelling

- Use American spelling in all text a person sees: templates, labels, help text, messages, emails, tool descriptions, seed text and changelog entries.
- Do not rename existing code names (models, fields, URL names, CSS classes) to change their spelling.
- `core/tests/test_american_spelling.py` checks this. Run it with `uv run pytest core/tests/test_american_spelling.py`.

## Migrations

- Use `settings.AUTH_USER_MODEL`, never the string `"AUTH_USER_MODEL"`.
- Model index names must match the migration.
- Check with `uv run python manage.py makemigrations --check --dry-run`.
- Give every new NOT NULL column a `db_default`, so that the previous release can still insert rows.
- A data migration must not call app code that reads tables or columns from a later migration. If it calls app code, list every migration that code reads in `dependencies`.
- Test a data migration with the migration executor on rows from the previous release, including rows that reach each branch. A fresh-database `migrate` does not prove it.

## Scope

- Edit only the files the task names.
- Do not edit shared wiring (registries, `tools_describe.py`, `field_help.py`, `README.md`) unless the task says so.
- Leave no debug code, `print` calls or commented-out blocks.

## Pull requests

- One PR per task. Keep it open across rework instead of opening a new one.
- Run `git merge origin/main` before your last push and fix any conflicts.
- Set the task `artifact` to the PR URL.

## Hand-off comment

List what you ran and the result, the CI result, what you could not run and why, and any assumption you made.

## Where things are

- `README.md`: run and test commands.
- `docs/stories/`: the story files. `uv run python -m core.stories` writes a local index.
- `docs/DATA_MODEL.md`: models and seeding.
- `docs/DEPLOY.md`: deployment.

## Asking for help

Check the plan and the parent task's design first. Ask a person only if they leave the question open.

## Changelog

A change that users or agents can see adds `changelog/entries/<slug>.toml` in the same PR. The slug uses `a-z`, `0-9` and `-`.

```toml
summary = "You can click the version number at the bottom of any page to see what is new."
audience = "everyone"   # everyone | gm | admin
stories = ["U316"]      # optional
agent_tools = ["list_changelog"]         # optional: MCP tools an agent can now use differently
agent_fields = ["whoami.app_version"]    # optional: "tool.field"
```

- Write one or two plain sentences about what a person can now do. Do not copy the PR title.
- Set `audience` to `gm` or `admin` when only game masters or club admins see the change.
- Fill `agent_tools` or `agent_fields` when an agent can propose something new.
- Never write a version or date. The deploy stamps each entry with the release that added it.
- Skip the entry for bug fixes, tests, docs and internal changes.
