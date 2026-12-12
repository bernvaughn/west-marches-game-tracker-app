# Working in this repo
Django app, run commands from repo root.

## Before you push
1. `uv run ruff format`
2. `uv run ruff check`
3. `DJANGO_DEBUG=1 uv run pytest -q`
Fix all output. Do not push on failure. Run app tests; full suite before review. CI runs `ruff check`, `ruff format --check`, `pytest -q`; red CI means rework. Read failure: `gh pr checks <n>` then `gh run view <id> --log-failed`.

## Lint facts
Line length 100; files end with newline; ruff skips migrations, HTML, CSS, JS; never pass those to ruff.

## Tests
Tag tests with `@pytest.mark.story("<id>")` (id from `docs/USER_STORIES.md`). Browser tests: `-m browser`, need Chromium (README). Run when templates, JS, CSS change; note if not possible. No "Yes"/"No" counting tests.

## Migrations
CI disables migrations in tests; bad migration fails only on real DB. Use `settings.AUTH_USER_MODEL`, never string. Index names match migration. Run `export DJANGO_DEBUG=1; uv run python manage.py makemigrations --check --dry-run` and quote output. Do not add migration unless required.

## Scope
Edit only task-named files. Do not edit registries, `tools_describe.py`, `field_help.py`, README. No debug code, `print`, or commented blocks.

## Pull requests
One PR per task; keep open across rework; link task; `git merge origin/main` before last push; set task artifact to PR URL.

## Hand-off comment
List what you ran and result, what you could not run and why, and assumptions.

## Where things are
`docs/USER_STORIES.md`, `docs/DATA_MODEL.md`, `docs/DEPLOY.md`, `README.md`

## Asking for help
Check plan and parent task design first; ask person only if still unclear; do not ask what plan answers.