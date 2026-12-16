#!/usr/bin/env bash
# Pull the Droplet's nightly database backups to this machine.
#
# Runs on the owner's PC (inside WSL), not on the server.
# Copies new files only and never deletes anything on the server.
# Local copies older than KEEP_DAYS are removed (default 90), matching db-*.sqlite3 only.
#
# The run fails (exit 1) when there is no backup, the newest one is older than
# DOWNTIME_BACKUP_MAX_AGE_HOURS (default 26, read from the file name), the file is
# damaged, or the sqlite3 CLI is missing.
#
# Optional, off until set:
#   DOWNTIME_BACKUP_S3_URI       copy the newest backup with `aws s3 cp` (a failed copy exits 1)
#   DOWNTIME_BACKUP_S3_ENDPOINT  --endpoint-url for S3-compatible storage (B2, R2)
#   DOWNTIME_BACKUP_PING_URL     curl this URL after full success (a failed ping only warns)
# A scheduled run can keep these in ${DOWNTIME_BACKUP_ENV:-~/.config/downtime/pull-backups.env}.
# Values in that file win over the environment.
#
# Needs a read-only SSH key. See docs/DEPLOY.md section 7.
set -euo pipefail

SETTINGS_FILE="${DOWNTIME_BACKUP_ENV:-$HOME/.config/downtime/pull-backups.env}"
if [ -r "$SETTINGS_FILE" ]; then
  # shellcheck source=/dev/null
  . "$SETTINGS_FILE"
fi

HOST="${DOWNTIME_HOST:-app.downtimemarket.com}"
REMOTE_USER="${DOWNTIME_BACKUP_USER:-deploy}"
KEY="${DOWNTIME_BACKUP_KEY:-$HOME/.ssh/downtime_backup_pull}"
DEST="${DOWNTIME_BACKUP_DEST:-/mnt/e/downtimemarket/backups}"
KEEP_DAYS="${DOWNTIME_BACKUP_KEEP_DAYS:-90}"
MAX_AGE_HOURS="${DOWNTIME_BACKUP_MAX_AGE_HOURS:-26}"
S3_URI="${DOWNTIME_BACKUP_S3_URI:-}"
S3_ENDPOINT="${DOWNTIME_BACKUP_S3_ENDPOINT:-}"
PING_URL="${DOWNTIME_BACKUP_PING_URL:-}"

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

if ! [[ "$MAX_AGE_HOURS" =~ ^[1-9][0-9]*$ ]]; then
  log "ERROR: DOWNTIME_BACKUP_MAX_AGE_HOURS must be a positive whole number, got: $MAX_AGE_HOURS"
  exit 1
fi

# Do not write into WSL's own disk if the E: drive is not mounted.
case "$DEST" in
  /mnt/?/*)
    mount_point="/mnt/$(printf '%s' "${DEST#/mnt/}" | cut -d/ -f1)"
    if ! findmnt -rn "$mount_point" >/dev/null 2>&1; then
      log "ERROR: $mount_point is not mounted. Nothing copied."
      exit 1
    fi
    ;;
esac

[ -r "$KEY" ] || { log "ERROR: key not found or unreadable: $KEY"; exit 1; }
mkdir -p "$DEST"

log "Pulling backups from $REMOTE_USER@$HOST to $DEST"
# The server side is locked to a read-only rsync of the backup folder (rrsync -ro),
# so the source path is the root of that folder.
rsync -a --partial \
  --include='db-*.sqlite3' --exclude='*' \
  -e "ssh -i $KEY -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=20" \
  "$REMOTE_USER@$HOST:/" "$DEST/"

# Pick the newest by file name, not mtime: rsync can change mtimes.
shopt -s nullglob
newest=""
for f in "$DEST"/db-*.sqlite3; do
  if [[ "$(basename "$f")" =~ ^db-[0-9]{8}T[0-9]{6}Z\.sqlite3$ ]]; then
    newest="$f"
  fi
done
shopt -u nullglob
if [ -z "$newest" ]; then
  log "ERROR: no backup files in $DEST. The server has not made one, or the pull failed."
  exit 1
fi
name="$(basename "$newest")"

if ! command -v sqlite3 >/dev/null 2>&1; then
  log "ERROR: the sqlite3 CLI is missing, so the backup cannot be checked. Install it: sudo apt install sqlite3"
  exit 1
fi

stamp="${name#db-}"
stamp="${stamp%.sqlite3}"
file_time="${stamp:0:4}-${stamp:4:2}-${stamp:6:2} ${stamp:9:2}:${stamp:11:2}:${stamp:13:2}"
if ! file_epoch="$(date -u -d "$file_time" +%s 2>/dev/null)"; then
  log "ERROR: cannot read the time from the backup name: $name"
  exit 1
fi
age_seconds=$(( $(date -u +%s) - file_epoch ))
if [ "$age_seconds" -gt $(( MAX_AGE_HOURS * 3600 )) ]; then
  log "ERROR: newest backup is $(( age_seconds / 3600 )) hours old (limit $MAX_AGE_HOURS): $name"
  exit 1
fi

result="$(sqlite3 "$newest" 'PRAGMA integrity_check;' 2>&1 || true)"
if [ "$result" != "ok" ]; then
  log "ERROR: newest backup failed the integrity check: $newest ($result)"
  exit 1
fi

if [ -n "$S3_URI" ]; then
  if ! command -v aws >/dev/null 2>&1; then
    log "ERROR: the aws CLI is missing, so the S3 copy cannot run. See docs/DEPLOY.md section 7."
    exit 1
  fi
  case "$S3_URI" in */) ;; *) S3_URI="$S3_URI/" ;; esac
  aws_args=(s3 cp "$newest" "$S3_URI")
  if [ -n "$S3_ENDPOINT" ]; then
    aws_args+=(--endpoint-url "$S3_ENDPOINT")
  fi
  if ! aws "${aws_args[@]}"; then
    log "ERROR: S3 copy failed: $name to $S3_URI"
    exit 1
  fi
  log "Copied $name to $S3_URI"
fi

find "$DEST" -maxdepth 1 -type f -name 'db-*.sqlite3' -mtime +"$KEEP_DAYS" -delete

log "OK. Newest backup: $name"

if [ -n "$PING_URL" ]; then
  if ! command -v curl >/dev/null 2>&1 || ! curl -fsS --max-time 10 -o /dev/null "$PING_URL"; then
    log "WARNING: ping failed: $PING_URL"
  fi
fi
