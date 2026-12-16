#!/usr/bin/env bash
# Deploy a release tag of the downtime app.
#
# Usage:
#   bash deploy.sh <tag>
#   bash -s -- <tag> < deploy.sh   (script on stdin, e.g. streamed over SSH)
#
# Each deploy builds a new release folder under $DEPLOY_ROOT/releases, runs the
# migrations with the new code, switches the $DEPLOY_ROOT/current symlink and
# restarts the service. When a check fails after the switch, the script switches
# back to the previous release by itself. It never restores the database.
#
# Exit codes: 0 deployed, 1 failed (the old release is live, or was restored),
# 2 bad tag, 3 one-time setup needed (docs/DEPLOY.md section 2).
#
# Everything is an absolute path; the script does not use $0 or its own
# directory, so it works when streamed in on stdin. Each constant can be
# replaced by a DEPLOY_* environment variable. Tests use that.
#
# The ERR trap calls fail_before_switch and rollback indirectly.
# shellcheck disable=SC2317,SC2329
set -Eeuo pipefail

# Absolute constants.
APP_DIR="${DEPLOY_APP_DIR:-/srv/app}"
DEPLOY_ROOT="${DEPLOY_ROOT:-/srv/downtime}"
REPO_URL="${DEPLOY_REPO_URL:-https://github.com/bernvaughn/west-marches-game-tracker-app.git}"
ENV_FILE="${DEPLOY_ENV_FILE:-/etc/downtime.env}"
STATE_FILE="${DEPLOY_STATE_FILE:-/var/lib/downtime/last-deployed-tag}"
HEALTH_HOST="${DEPLOY_HEALTH_HOST:-app.downtimemarket.com}"
DEMO_ENV_FILE="${DEPLOY_DEMO_ENV_FILE:-/etc/downtime-demo.env}"
DEMO_HEALTH_HOST="${DEPLOY_DEMO_HEALTH_HOST:-demo.downtimemarket.com}"
UV="${DEPLOY_UV:-/home/deploy/.local/bin/uv}"
LOCK_FILE="${DEPLOY_LOCK_FILE:-/var/lib/downtime/deploy.lock}"

HEALTH_ATTEMPTS="${DEPLOY_HEALTH_ATTEMPTS:-15}"
HEALTH_SLEEP="${DEPLOY_HEALTH_SLEEP:-2}"
KEEP_RELEASES="${DEPLOY_KEEP_RELEASES:-3}"
STAMP="${DEPLOY_STAMP:-$(date -u +%Y%m%dT%H%M%SZ)}"

REPO_GIT="$DEPLOY_ROOT/repo.git"
RELEASES="$DEPLOY_ROOT/releases"
CURRENT="$DEPLOY_ROOT/current"

usage() {
    echo "usage: bash deploy.sh <tag>" >&2
    echo "  or:  bash -s -- <tag> < deploy.sh" >&2
    echo "tag must match ^v[0-9][0-9A-Za-z._-]*$" >&2
}

# Validate the tag first, before the lock and before any state write, so a bad
# tag does nothing and touches nothing. The pattern is ^v[0-9][0-9A-Za-z._-]*$.
TAG="${1:-}"
if [ -z "$TAG" ]; then
    echo "error: missing tag argument" >&2
    usage
    exit 2
fi
TAG_RE='^v[0-9][0-9A-Za-z._-]*$'
if [[ ! $TAG =~ $TAG_RE ]]; then
    echo "error: invalid tag '$TAG'" >&2
    usage
    exit 2
fi

# Take a lock so two deploys cannot overlap. Fail fast (-n).
exec 9>"$LOCK_FILE"
if ! flock -n 9; then
    echo "error: another deploy is already running" >&2
    exit 1
fi

step() {
    echo "==> $*"
}

if [ ! -d "$DEPLOY_ROOT" ] || [ ! -w "$DEPLOY_ROOT" ]; then
    echo "error: $DEPLOY_ROOT is missing or not writable by this user." >&2
    echo "One-time setup needed: see docs/DEPLOY.md section 2." >&2
    exit 3
fi

PHASE=build
PREV_NAME=""
PREV_TAG=""
REL_NAME="$TAG-$STAMP"
REL="$RELEASES/$REL_NAME"
REL_CREATED=0

# Remove one release folder. Prefer git so its worktree record goes too.
remove_release() {
    local name="$1"
    git --git-dir="$REPO_GIT" worktree remove --force "$RELEASES/$name" </dev/null 2>/dev/null ||
        rm -rf "${RELEASES:?}/$name"
}

# Point $CURRENT at a release folder in one atomic step.
swap_current() {
    local name="$1" tmp="$DEPLOY_ROOT/.current.tmp.$$"
    ln -sfn "releases/$name" "$tmp"
    mv -T "$tmp" "$CURRENT"
}

# Restart the app. The mail worker only warns.
restart_services() {
    sudo systemctl restart downtime </dev/null || return 1
    if ! sudo -n systemctl restart downtime-mail </dev/null; then
        echo "warning: could not restart downtime-mail; add its sudoers line (DEPLOY.md section 2)" >&2
    fi
}

# One /healthz try. Usage: healthz_once <port> <host>. Succeeds on body "ok".
healthz_once() {
    local body
    body=$(curl -fsS --max-time 5 -H "Host: $2" -H "X-Forwarded-Proto: https" "http://127.0.0.1:$1/healthz" 2>/dev/null </dev/null || true)
    [ "$body" = "ok" ]
}

# Poll /healthz up to HEALTH_ATTEMPTS times, HEALTH_SLEEP seconds apart.
# Usage: health_ok <port> <host>.
health_ok() {
    local attempt=0
    while [ "$attempt" -lt "$HEALTH_ATTEMPTS" ]; do
        attempt=$((attempt + 1))
        if healthz_once "$1" "$2"; then
            return 0
        fi
        sleep "$HEALTH_SLEEP"
    done
    return 1
}

# Poll until /healthz answers "ok" and the login page answers 200 and shows the
# release tag in its footer. Usage: release_ok <tag>.
release_ok() {
    local tag="$1" attempt=0 code tmp
    tmp=$(mktemp)
    while [ "$attempt" -lt "$HEALTH_ATTEMPTS" ]; do
        attempt=$((attempt + 1))
        if healthz_once 8000 "$HEALTH_HOST"; then
            code=$(curl -sS --max-time 5 -o "$tmp" -w '%{http_code}' -H "Host: $HEALTH_HOST" -H "X-Forwarded-Proto: https" "http://127.0.0.1:8000/accounts/login/" 2>/dev/null </dev/null || true)
            if [ "$code" = "200" ] && { [ -z "$tag" ] || grep -qF ">$tag<" "$tmp"; }; then
                rm -f "$tmp"
                return 0
            fi
        fi
        sleep "$HEALTH_SLEEP"
    done
    rm -f "$tmp"
    return 1
}

# Restart the demo and check it. A failure here only warns.
demo_update() {
    sudo -n systemctl restart downtime-demo </dev/null || return 1
    health_ok 8001 "$DEMO_HEALTH_HOST" || return 1
}

demo_restart_or_warn() {
    if [ -e "$DEMO_ENV_FILE" ]; then
        step "demo restart and health check"
        if ! demo_update; then
            echo "warning: demo update failed; the live deploy is unaffected" >&2
            journalctl -u downtime-demo -n 30 --no-pager </dev/null 2>/dev/null || true
        fi
    fi
}

# A failure before the switch: the old release was never touched.
fail_before_switch() {
    trap - ERR
    if [ "$REL_CREATED" = 1 ] && [ -d "$REL" ]; then
        cd /
        remove_release "$REL_NAME" || true
    fi
    echo "Deploy of $TAG failed before the switch. ${PREV_TAG:-none} is still live." >&2
    exit 1
}

# A failure after the switch: go back to the previous release by itself. The
# database is never restored; the migrations stay applied.
rollback() {
    trap - ERR
    journalctl -u downtime -n 30 --no-pager </dev/null 2>/dev/null || true
    echo "Deploy of $TAG failed its checks." >&2
    if [ -z "$PREV_NAME" ] || [ ! -d "$RELEASES/$PREV_NAME" ]; then
        echo "ERROR: no previous release to return to; the site may be down. Fix it by hand (DEPLOY.md section 5)." >&2
        exit 1
    fi
    step "switch back to $PREV_NAME"
    if swap_current "$PREV_NAME" && restart_services && release_ok "$PREV_TAG"; then
        demo_restart_or_warn
        echo "Rolled back to $PREV_TAG ($PREV_NAME)" >&2
        exit 1
    fi
    echo "ERROR: the return to $PREV_NAME failed too; the site may be down. Fix it by hand (DEPLOY.md section 5)." >&2
    exit 1
}

on_error() {
    if [ "$PHASE" = build ]; then
        fail_before_switch
    else
        rollback
    fi
}
trap on_error ERR

# 1. Read the previous release (may not exist).
step "read previous release"
if [ -L "$CURRENT" ]; then
    PREV_NAME=$(basename "$(readlink "$CURRENT")")
fi
if [ -n "$PREV_NAME" ] && [ -r "$RELEASES/$PREV_NAME/VERSION" ]; then
    PREV_TAG=$(tr -d '[:space:]' <"$RELEASES/$PREV_NAME/VERSION")
fi
echo "previous release: ${PREV_NAME:-none} (${PREV_TAG:-none})"

# 2. Back up the database before deploying. A failed backup stops the deploy.
step "backup database"
if [ ! -x "$APP_DIR/deploy/backup.sh" ]; then
    echo "skip: $APP_DIR/deploy/backup.sh is not executable; skipping backup"
else
    # Respect DATABASE_PATH from the env file for the backup target.
    if [ -e "$ENV_FILE" ]; then
        set -a
        # shellcheck source=/dev/null
        . "$ENV_FILE"
        set +a
        export DB_PATH="${DATABASE_PATH:-${DB_PATH:-/var/lib/downtime/db.sqlite3}}"
    fi
    "$APP_DIR/deploy/backup.sh" </dev/null
fi

# 3. Build the release in its own folder. The running release is not touched.
step "fetch tags"
if [ ! -d "$REPO_GIT" ]; then
    git clone --bare "$REPO_URL" "$REPO_GIT" </dev/null
fi
git --git-dir="$REPO_GIT" fetch --force origin '+refs/tags/*:refs/tags/*' </dev/null

if ! git --git-dir="$REPO_GIT" rev-parse -q --verify "refs/tags/$TAG^{commit}" >/dev/null 2>&1; then
    echo "error: Tag $TAG does not exist" >&2
    exit 1
fi

step "create release $REL_NAME"
mkdir -p "$RELEASES"
if [ -e "$REL" ]; then
    echo "error: release folder $REL already exists" >&2
    exit 1
fi
REL_CREATED=1
git --git-dir="$REPO_GIT" worktree add --detach "$REL" "refs/tags/$TAG^{commit}" </dev/null

step "write version"
printf '%s\n' "$TAG" >"$REL/VERSION"

# The venv is built in its final path, because a venv cannot be moved.
step "sync dependencies"
cd "$REL"
"$UV" sync --frozen --no-dev </dev/null

# Stamp each changelog entry with the release that added it. A failure only warns.
step "stamp changelog"
if ! .venv/bin/python -m core.changelog stamp --tag "$TAG" </dev/null; then
    echo "warning: changelog stamp failed; new entries show as not released yet" >&2
fi

step "collect static"
if [ -e "$ENV_FILE" ]; then
    set -a
    # shellcheck source=/dev/null
    . "$ENV_FILE"
    set +a
fi
.venv/bin/python manage.py collectstatic --noinput </dev/null

# 4. First run: the app folder is still a real folder (or missing). Point
# current at the new release and stop. The owner moves the layout once.
if [ ! -L "$APP_DIR" ]; then
    swap_current "$REL_NAME"
    trap - ERR
    echo "Release $REL_NAME is built and current points at it." >&2
    echo "$APP_DIR is not a link to $CURRENT yet, so nothing was migrated or restarted." >&2
    echo "One-time setup needed: see docs/DEPLOY.md section 2, Move to release folders." >&2
    exit 3
fi

# 5. Migrate with the new code. A failure leaves the old release live.
step "migrate"
.venv/bin/python manage.py migrate --noinput </dev/null

# 6. Switch, restart and check. A failure from here on returns to the old release.
PHASE=switched
step "switch to $REL_NAME"
swap_current "$REL_NAME"
step "restart service"
if ! restart_services; then
    rollback
fi
step "health check"
if ! release_ok "$TAG"; then
    rollback
fi

# 7. Success: record the tag atomically and announce.
trap - ERR
step "mark deployed"
tmp_state=$(mktemp "${STATE_FILE}.tmp.XXXXXX")
printf '%s' "$TAG" >"$tmp_state"
mv -f "$tmp_state" "$STATE_FILE"
echo "Deployed $TAG"

# 8. Prune old releases. Keep the newest KEEP_RELEASES, current and the previous one.
step "prune old releases"
prune_releases() {
    local d name kept=0 listing
    listing=$(for d in "$RELEASES"/*; do
        [ -d "$d" ] || continue
        name=$(basename "$d")
        printf '%s %s\n' "${name##*-}" "$name"
    done | sort -r | cut -d' ' -f2)
    while IFS= read -r name; do
        [ -n "$name" ] || continue
        kept=$((kept + 1))
        if [ "$kept" -le "$KEEP_RELEASES" ] || [ "$name" = "$REL_NAME" ] || [ "$name" = "$PREV_NAME" ]; then
            continue
        fi
        remove_release "$name"
    done <<<"$listing"
    git --git-dir="$REPO_GIT" worktree prune </dev/null
}
if ! prune_releases; then
    echo "warning: could not prune old releases" >&2
fi

# 9. Demo instance. A failure here only warns: the live deploy is already done.
demo_restart_or_warn

# 10. Record the club catch-up. A failure only warns; the command may not exist yet.
step "catch up report"
if ! (cd "$REL" && .venv/bin/python manage.py catch_up_report </dev/null); then
    echo "warning: catch_up_report failed" >&2
fi
exit 0
