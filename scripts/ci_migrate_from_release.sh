#!/usr/bin/env bash
# Build a database at the last release tag, migrate it with this checkout's code,
# then check that the old code can still write to it.
# Usage: scripts/ci_migrate_from_release.sh [TAG]
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"

TAG=${1:-$(git describe --tags --abbrev=0 --match 'v[0-9]*' 2>/dev/null || true)}
if [ -z "$TAG" ]; then
    echo "NOTE: no release tag found (v[0-9]*). Nothing to migrate from."
    exit 0
fi

WORK=$(mktemp -d)
cleanup() {
    git -C "$ROOT" worktree remove --force "$WORK/old" >/dev/null 2>&1 || true
    git -C "$ROOT" worktree prune >/dev/null 2>&1 || true
    rm -rf "$WORK"
}
trap cleanup EXIT

step() {
    echo
    echo "=== [$TAG] $1"
}

export DJANGO_DEBUG=1
export DATABASE_PATH="$WORK/db.sqlite3"
unset VIRTUAL_ENV UV_PROJECT_ENVIRONMENT

OLD="$WORK/old"
step "check out the release into a worktree"
git worktree add --detach "$OLD" "$TAG"

step "install the release dependencies"
uv sync --locked --project "$OLD"

old_python() {
    uv run --project "$OLD" --no-sync python "$@"
}

step "release code: migrate"
(cd "$OLD" && old_python manage.py migrate --noinput)

step "release code: seed_demo"
(cd "$OLD" && old_python manage.py seed_demo)

step "PR code: migrate the same database"
uv run python manage.py migrate --noinput

step "PR code: makemigrations --check --dry-run"
uv run python manage.py makemigrations --check --dry-run

step "release code: write a user, club, membership and character"
old_python "$ROOT/scripts/ci_rollback_smoke.py" "$OLD"

echo
echo "OK: $TAG database migrated by this code, and $TAG code can still write to it."
