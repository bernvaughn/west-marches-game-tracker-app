# Deploying Downtime Market

Plain-English runbook for the one-Droplet deployment at https://app.downtimemarket.com.
Every fenced block holds exactly one command. Copy and paste.

## 1. What runs where

Browser → Caddy (HTTPS, serves `/static/*` from disk) → gunicorn on `127.0.0.1:8000` → Django → one SQLite file in WAL mode.

```text
Browser
  |
  v
Caddy (HTTPS, static files from /srv/app/staticfiles)
  |
  v
gunicorn 127.0.0.1:8000
  |
  v
Django
  |
  v
SQLite (/var/lib/downtime/db.sqlite3, WAL mode)
```

The server already exists: Ubuntu 24.04, Caddy installed, a Linux user `deploy` who owns `/srv/downtime`, `/var/lib/downtime`, and `/var/backups/downtime`, and `/etc/downtime.env` holding the production settings. `/srv/app` is a fixed link owned by root. DNS is a Cloudflare A record for `app.downtimemarket.com`.

An optional demo instance runs beside it (`demo.downtimemarket.com`, gunicorn on `127.0.0.1:8001`, its own SQLite file). See section 10.

Each release lives in its own folder. The units and the Caddyfile keep using `/srv/app`, which is a link:

```text
/srv/app            -> /srv/downtime/current      (link, owned by root)
/srv/downtime/
  repo.git                                         (bare clone, all tags)
  releases/<tag>-<UTC stamp>/                      (one git worktree per deploy)
    .venv  VERSION  staticfiles
  current           -> releases/<tag>-<UTC stamp>  (link, owned by deploy)
```

A daily timer (`downtime-cleanup.timer`) clears old rows at 04:15.

Deploy flow:
1. Publish a GitHub release with a tag such as `v0.1.0`.
2. The workflow streams `deploy/deploy.sh` from that tag onto the Droplet over SSH.
3. The script backs up the database. It builds a new release folder, migrates with the new code, runs `collectstatic` (which builds the CSS and JS bundles and `bundles/icons.svg` via `VersionedStaticFilesStorage.post_process`), and switches `current` to it. Then it restarts gunicorn and the mail worker. It also writes `bundles/area-<name>.css` for each area in `AREA_CSS`. A page links `site.css` and its own area file.
4. The script checks that `/healthz` answers `ok`, and that `/accounts/login/` answers 200 and shows the tag in its footer.
5. If a check fails, the script switches `current` back to the previous release by itself and exits with 1. It never restores the database.
6. If the build or the migration fails, nothing switches and nothing restarts. The old release stays live.

## 2. One-time server setup

The app block of the Caddyfile refuses peers outside Cloudflare's ranges. Install it only with the proxy on (section 11).

What already exists on the server (do not recreate it):
- Ubuntu 24.04 Droplet, UFW allows 22, 80, 443
- Caddy (official apt package), config at `/etc/caddy/Caddyfile`
- User `deploy` owning `/var/lib/downtime`, `/var/backups/downtime`
- `uv` at `/home/deploy/.local/bin/uv`; `sqlite3`, `git`, `curl`, `fail2ban` installed
- `/etc/downtime.env` (root:deploy, 640) with `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_PATH`, `RATELIMIT_TRUST_XFF`, `TIME_ZONE`

The whitelist rate limit counts POSTs per club admin. Set these optional variables in `/etc/downtime.env` to override its defaults.

- `RATELIMIT_WHITELIST_ATTEMPTS` defaults to 30 POSTs per window.
- `RATELIMIT_WHITELIST_WINDOW` defaults to 3600 seconds.

Rate limit counters live in `/var/lib/downtime/cache`, so both gunicorn workers share them. The app makes the directory on first use.

The sign-in lockout counters (login account, login device and two-factor) live in their own cache at `/var/lib/downtime/lockouts`. A flood of other entries cannot delete them. Set `DJANGO_LOCKOUT_CACHE_LOCATION` in `/etc/downtime.env` to move it. The app makes the directory on first use. The old counters are lost once at the deploy that adds it.

Do the setup in this order on a new server:
1. Make the release root. The next block runs as the owner's admin account.
2. Run the first deploy (section 3, first command). It builds the first release folder and points `current` at it. It then stops with exit 3, because `/srv/app` is not a link yet. This is expected.
3. Make the `/srv/app` link, then install the files below from `/srv/app/deploy/`. All paths are absolute, so the working directory does not matter.
4. Re-run the same deploy command. It now migrates, restarts the service, passes both checks, and records the tag.

Make the release root:
```bash
sudo install -d -m 755 -o deploy -g deploy /srv/downtime
```

Make the `/srv/app` link, after the first deploy:
```bash
sudo ln -s /srv/downtime/current /srv/app
```

`deploy` can only run `sudo systemctl restart downtime` and `sudo systemctl restart downtime-mail`. So run the install steps as the owner's admin account, with `sudo`.

Log in to the server as the admin account:
```bash
ssh <admin-user>@<host>
```

Install the unit file:
```bash
sudo cp /srv/app/deploy/downtime.service /etc/systemd/system/downtime.service
```
```bash
sudo systemctl daemon-reload
```
```bash
sudo systemctl enable --now downtime
```

Install the Caddyfile:
```bash
sudo cp /srv/app/deploy/Caddyfile /etc/caddy/Caddyfile
```
```bash
caddy validate --config /etc/caddy/Caddyfile
```
```bash
sudo systemctl reload caddy
```

Install the cron file and the backup log file:
```bash
sudo install -m 644 -o root -g root /srv/app/deploy/downtime-backup.cron /etc/cron.d/downtime-backup
```
```bash
sudo install -m 640 -o deploy -g deploy /dev/null /var/log/downtime-backup.log
```

Install the mail worker unit. It runs all the time, and systemd restarts it after 5 seconds if it stops:
```bash
sudo cp /srv/app/deploy/downtime-mail.service /etc/systemd/system/downtime-mail.service
```
```bash
sudo systemctl daemon-reload
```
```bash
sudo systemctl enable --now downtime-mail
```

Let `deploy` restart the mail worker. Paste one line: `deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart downtime-mail`
```bash
sudo visudo -f /etc/sudoers.d/downtime-mail
```
Without this line, a deploy prints a warning and the worker keeps its old code until you restart it.

### Move to release folders (once)

Do this once on a server that still has `/srv/app` as a real folder. The site keeps running on the old folder until step 5. Run steps 1, 4, 5 and 6 on the server as the admin account. Run steps 2, 3 and 7 from your PC.

A weekly release may run the new script before you finish. It then stops with exit 3 and the site stays on the old code. This is safe. Finish the steps, then deploy again.

1. Make the release root:
```bash
sudo install -d -m 755 -o deploy -g deploy /srv/downtime
```
2. Read the tag that is live now:
```bash
ssh deploy@<host> cat /var/lib/downtime/last-deployed-tag
```
3. Deploy that same tag from your PC. Exit 3 is expected. It builds the first release folder and points `current` at it. Nothing is migrated, because the live tag is already applied:
```bash
ssh deploy@<host> 'bash -s -- <live-tag>' < deploy/deploy.sh
```
4. Move the old folder aside and make the link:
```bash
sudo mv /srv/app /srv/app.old
```
```bash
sudo ln -s /srv/downtime/current /srv/app
```
5. Restart the services, one block each:
```bash
sudo systemctl restart downtime
```
```bash
sudo systemctl restart downtime-mail
```
```bash
sudo systemctl restart downtime-demo
```
6. Check the site:
```bash
curl -fsS https://app.downtimemarket.com/healthz
```
7. Deploy again from your PC. It must exit 0:
```bash
ssh deploy@<host> 'bash -s -- <live-tag>' < deploy/deploy.sh
```
8. Later, when you are sure the new layout works, remove the old folder:
```bash
sudo rm -r /srv/app.old
```

### Switch from the mail timer to the mail worker (once)

Run these steps once on a server that still has the old `downtime-mail.timer`:
```bash
sudo systemctl disable --now downtime-mail.timer
```
```bash
sudo rm /etc/systemd/system/downtime-mail.timer
```
```bash
sudo cp /srv/app/deploy/downtime-mail.service /etc/systemd/system/downtime-mail.service
```
```bash
sudo systemctl daemon-reload
```
Add the sudoers line above, then:
```bash
sudo systemctl enable --now downtime-mail
```
```bash
systemctl status downtime-mail
```

### Install the daily cleanup timer

The timer runs `manage.py daily_cleanup` at 04:15 and catches up after the server was off. It clears expired sessions and OAuth tokens, then deletes emails, reminder, cancel and change notices, and dismissed player notices older than 90 days, and form tokens older than 7 days.
```bash
sudo cp /srv/app/deploy/downtime-cleanup.service /srv/app/deploy/downtime-cleanup.timer /etc/systemd/system/
```
```bash
sudo systemctl daemon-reload
```
```bash
sudo systemctl enable --now downtime-cleanup.timer
```
```bash
sudo systemctl start downtime-cleanup
```
```bash
systemctl list-timers downtime-cleanup.timer
```

## 3. First deploy and first admin

Run this from your own clone of the repo, on your PC. It streams your local `deploy/deploy.sh` onto the Droplet and deploys tag `v0.1.0`:
```bash
ssh deploy@<host> 'bash -s -- v0.1.0' < deploy/deploy.sh
```

On the very first run this stops with exit 3, because `/srv/app` is not a link yet. Follow section 2 (make the link, install the files), then run the same command again.

Then create the first site admin. The app uses `email` as the username field, so `createsuperuser` asks for an email. Password must be 12+ chars with upper, lower, digit, and special character:
```bash
ssh deploy@<host>
```
```bash
cd /srv/app
```
```bash
set -a && . /etc/downtime.env && set +a
```
```bash
.venv/bin/python manage.py createsuperuser
```
```bash
exit
```

Log in to the site admin and use the "new club" form to create the first club; it seeds the XP table, options, items, starting equipment, and a General Store. The `seed_*` commands (`seed_starting_equipment`, `seed_pack_containers`, `seed_general_store`, each with `--club <slug>`) are for existing clubs only. See [EXISTING_CLUBS.md](EXISTING_CLUBS.md) for the full list of catch-up commands.

**Never run `seed_demo` in production.** It creates a known login (`admin@example.com` / `demo-password`) and a known agent token (`wm_demo_local_token_change_me`). It is for local use only and must never exist on a hosted site.

## 4. Release flow

Publish a GitHub release with a tag such as `v0.1.0`. The workflow `.github/workflows/deploy.yml` (owned by the owner) connects to the Droplet as `deploy` and runs the same command, streaming the release's own `deploy/deploy.sh`:

```bash
ssh deploy@<host> 'bash -s -- <tag>' < deploy/deploy.sh
```

The deploy writes the tag to `VERSION` in the new release folder (`/srv/app/VERSION` through the link), and the footer shows it after the service restarts.

A failed build or migration exits 1 and leaves the old release live. A failed check switches back by itself (section 5).

After a good deploy, the script runs `manage.py catch_up_report` and prints its output at the end. If that command fails, the script only warns.

Do not change the workflow internals here; that file is the owner's.

After deploying the stacked-ammunition release, run this once per existing club on the server (it is a dry run until you add `--apply`, and safe to run twice):
```bash
cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py convert_seeded_bundles --club <slug> --apply
```

After deploying the renamed-items release, run this once per existing club on the server (dry run first, then add `--apply` to write):
```bash
ssh dtm "sudo -u deploy bash -c 'cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py rename_seeded_items --club <slug>'"
```

After deploying the weight-seeding release, run this once per existing club on the server (it is a dry run until you add `--apply`, and safe to run twice):
```bash
ssh dtm "sudo -u deploy bash -c 'cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py seed_item_weights --club <slug>'"
```
```bash
ssh dtm "sudo -u deploy bash -c 'cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py seed_item_weights --club <slug> --apply'"
```
To backfill every club at once, use `--all` instead of `--club <slug>`:
```bash
ssh dtm "sudo -u deploy bash -c 'cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py seed_item_weights --all --apply'"
```

After deploying the coin bag release, run this once per existing club on the server (it is a dry run until you add `--apply`, and safe to run twice):
```bash
ssh dtm "sudo -u deploy bash -c 'cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py seed_coin_bags --club <slug>'"
```
```bash
ssh dtm "sudo -u deploy bash -c 'cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py seed_coin_bags --club <slug> --apply'"
```
To backfill every club at once, use `--all` instead of `--club <slug>`:
```bash
ssh dtm "sudo -u deploy bash -c 'cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py seed_coin_bags --all --apply'"
```

OAuth tokens (U484): the release that adds `agent_access` migration `0012` clears the stored plain-text OAuth tokens. Connected agents keep working, because lookups use the token checksum. An agent that goes unused for 30 days must connect again. Registration tokens last 1 hour. Rollback (section 5) is safe, because the old code also finds tokens by checksum.

## 5. Rollback

A deploy returns to the last release by itself when a check fails after the switch. The checks are `/healthz` answering `ok`, and `/accounts/login/` answering 200 with the tag in its footer. The script then:

1. switches `current` back to the previous release folder,
2. restarts `downtime` and `downtime-mail`, and checks again,
3. exits with 1 and prints `Rolled back to <previous-tag>`.

The script never restores the database. The new migrations stay applied, so the rule below decides if the old code runs on them.

If there is no previous release, or the return fails too, the script prints a loud `ERROR` line and exits 1. The site may be down. Roll back by hand as below.

To roll back by hand, list the release folders:
```bash
ls -1 /srv/downtime/releases
```
Make a temporary link to the folder you want, as `deploy`:
```bash
ln -sfn releases/<folder> /srv/downtime/.current.tmp
```
Switch `current` in one step:
```bash
mv -T /srv/downtime/.current.tmp /srv/downtime/current
```
Restart the app:
```bash
sudo systemctl restart downtime
```
```bash
sudo systemctl restart downtime-mail
```

Or re-run the deploy command with the previous tag. This builds a new release folder:

```bash
ssh deploy@<host> 'bash -s -- <previous-tag>' < deploy/deploy.sh
```

The previous tag is also stored in `/var/lib/downtime/last-deployed-tag` before the next deploy. The script keeps the 3 newest release folders, plus `current` and the previous one.

A code rollback is safe only when all three of these hold:

1. Every new NOT NULL column has a `db_default`.
2. No column or table was dropped or renamed.
3. No data migration changed rows that the old code reads.

If one of them does not hold, restore the pre-deploy backup instead (section 6). The script takes a backup before every deploy, so that backup is the real safety net.

Example: release v1.8.2 added `Character.rules_edition` with a Python default only. The database column had no default. After a code rollback to v1.8.1, the old code could not insert a character.

Releases v1.8.2 to v1.8.4 have 4 columns without a database default:

- `User.plan`
- `Membership.deactivated_note`
- `Membership.deactivated_reason`
- `Character.rules_edition`

A code rollback from any of these releases to v1.8.1 or earlier needs the backup (section 6). This holds until the release ships that adds the defaults (story U497).

## 6. Backups and restore

`deploy/backup.sh` runs nightly at 03:15 UTC via cron and writes to `/var/backups/downtime/db-<UTC timestamp>.sqlite3`, mode 600, keeping 14 days. It uses SQLite's own `.backup` command (safe while the app writes) and checks each copy with `PRAGMA integrity_check`. Output goes to `/var/log/downtime-backup.log`.

To restore, use the owner's admin account. `deploy` cannot stop or start the service, and the backup files are mode 600. So every step uses `sudo`.

List the backups and pick one:
```bash
sudo ls -l /var/backups/downtime
```

Stop the service:
```bash
sudo systemctl stop downtime
```

Copy the backup over the database. Replace `<timestamp>` with the one you picked:
```bash
sudo cp /var/backups/downtime/db-<timestamp>.sqlite3 /var/lib/downtime/db.sqlite3
```

Give the file back to `deploy`:
```bash
sudo chown deploy:deploy /var/lib/downtime/db.sqlite3
```

Remove the old write-ahead files, which belong to the replaced database:
```bash
sudo rm -f /var/lib/downtime/db.sqlite3-wal /var/lib/downtime/db.sqlite3-shm
```

Start the service:
```bash
sudo systemctl start downtime
```

To test a restore without touching production, copy a backup to a scratch path and check it there.

Make the scratch copy:
```bash
sudo cp /var/backups/downtime/db-<timestamp>.sqlite3 /tmp/restore-test.sqlite3
```

Check that the file is sound. The output must be `ok`:
```bash
sudo sqlite3 /tmp/restore-test.sqlite3 "PRAGMA integrity_check;"
```

Check that it holds real data. The count must be more than zero:
```bash
sudo sqlite3 /tmp/restore-test.sqlite3 "SELECT count(*) FROM django_migrations;"
```

Delete the scratch copy:
```bash
sudo rm -f /tmp/restore-test.sqlite3
```

Never run the restore commands against the live `/var/lib/downtime/db.sqlite3` unless you intend to replace production data.

## 7. Offsite copy

The owner's PC pulls `/var/backups/downtime` with `rsync`, using a read-only SSH key. The script is `deploy/pull-backups.sh`. It runs inside WSL on the owner's PC.

### What the pull checks

The pull exits 1 and prints `ERROR` when:

- No backup file `db-YYYYMMDDTHHMMSSZ.sqlite3` is in the folder.
- The newest backup is older than 26 hours. The script reads the age from the file name, not from the file time.
- The newest backup fails `PRAGMA integrity_check`.
- The `sqlite3` command is missing. The script never skips the check.
- The S3 copy is on and fails.

A failed ping only prints `WARNING`. The exit code stays 0.

### Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `DOWNTIME_HOST` | `app.downtimemarket.com` | Server to pull from. |
| `DOWNTIME_BACKUP_USER` | `deploy` | SSH user. |
| `DOWNTIME_BACKUP_KEY` | `~/.ssh/downtime_backup_pull` | Read-only SSH key. |
| `DOWNTIME_BACKUP_DEST` | `/mnt/e/downtimemarket/backups` | Local folder. |
| `DOWNTIME_BACKUP_KEEP_DAYS` | `90` | Local copies older than this are removed. |
| `DOWNTIME_BACKUP_MAX_AGE_HOURS` | `26` | The run fails when the newest backup is older. |
| `DOWNTIME_BACKUP_S3_URI` | empty | Off. Set it to copy the newest backup, for example `s3://my-bucket/downtime/`. |
| `DOWNTIME_BACKUP_S3_ENDPOINT` | empty | Endpoint of S3-compatible storage. |
| `DOWNTIME_BACKUP_PING_URL` | empty | Off. Set it to ping a monitor after full success. |
| `DOWNTIME_BACKUP_ENV` | `~/.config/downtime/pull-backups.env` | Settings file. |

A scheduled run does not see your shell settings. Put the settings in the settings file. Values in the file win over the environment.

Install `sqlite3` in WSL:

```bash
sudo apt install sqlite3
```

Create the folder:

```bash
mkdir -p ~/.config/downtime
```

Create the file:

```bash
touch ~/.config/downtime/pull-backups.env
```

Keep it private:

```bash
chmod 600 ~/.config/downtime/pull-backups.env
```

Example file body:

```bash
DOWNTIME_BACKUP_S3_URI="s3://my-bucket/downtime/"
DOWNTIME_BACKUP_S3_ENDPOINT="https://s3.us-west-004.backblazeb2.com"
DOWNTIME_BACKUP_PING_URL="https://hc-ping.com/your-uuid"
```

### Copy to S3-compatible storage (optional)

1. Create a bucket at Backblaze B2 or Cloudflare R2.
2. Create an access key limited to that bucket.
3. Install the AWS CLI in WSL:

```bash
sudo snap install aws-cli --classic
```

4. Store the key. For R2, use the region `auto`.

```bash
aws configure
```

5. Set `DOWNTIME_BACKUP_S3_URI` in the settings file. A missing trailing `/` is added. Each night then keeps its own object.
6. Set `DOWNTIME_BACKUP_S3_ENDPOINT`:
   - Backblaze B2: `https://s3.<region>.backblazeb2.com`
   - Cloudflare R2: `https://<account id>.r2.cloudflarestorage.com`
7. Add a bucket lifecycle rule that deletes objects after 90 days. The script never deletes remote copies.

### Ping a monitor (optional)

1. Create a check at healthchecks.io with a period of 1 day and a grace time of 2 hours.
2. Copy the ping URL into `DOWNTIME_BACKUP_PING_URL` in the settings file.
3. The monitor sends an alert when a ping does not arrive. The script pings only after every check and the S3 copy succeed.

### Test it

```bash
bash deploy/pull-backups.sh
```

A good run ends with a line like this:

```text
2026-12-16T03:10:00Z OK. Newest backup: db-20261216T030000Z.sqlite3
```

## 8. Troubleshooting

```bash
journalctl -u downtime
```
```bash
journalctl -u downtime-mail
```
```bash
systemctl status downtime-mail
```
```bash
journalctl -u downtime-cleanup
```
```bash
systemctl status caddy
```
```bash
caddy validate --config /etc/caddy/Caddyfile
```
```bash
tail -n 50 /var/log/downtime-backup.log
```

- 400 Bad Request: `DJANGO_ALLOWED_HOSTS` does not match the host name (check `/etc/downtime.env`).
- Mail worker stopped: systemd restarts it after 5 seconds. Read `journalctl -u downtime-mail` for the cause.
- Cleanup failed: `systemctl status downtime-cleanup` shows failed. The journal names the failed step. The other steps still ran. Fix the cause, then `sudo systemctl start downtime-cleanup`.
- Redirect loop: the proxy header is missing — Caddy must set `X-Forwarded-Proto: https` (Django trusts it and redirects plain HTTP to HTTPS).
- If gunicorn will not start, check `/etc/downtime.env` and `sudo systemctl status downtime`.
- 403 from Caddy on the live site: the peer is not a Cloudflare address. Turn the proxy on, or roll back (section 11). 525 or 526: the origin TLS certificate is wrong. A challenge page on MCP, OAuth or a calendar feed: the skip rule is missing.
- Demo problems: see section 10. Use `journalctl -u downtime-demo` and `sudo systemctl status downtime-demo`.

### Slow requests

The server writes one WARNING line for each request that takes longer than the limit. A faster request writes nothing.

```bash
journalctl -u downtime | grep slow_request
```

Example: `slow_request method=GET route=join/<str:token>/ status=200 ms=1234 queries=56`

- `method`: the HTTP method.
- `route`: the URL pattern, not the real path. A token in a path never shows. `unresolved` means no pattern matched, such as a 404.
- `status`: the HTTP status code.
- `ms`: the time in milliseconds. A streaming response counts until the response object returns, not until the body ends.
- `queries`: the number of database queries.

The line never holds the query string, the user, the club or a header.

To change the limit, set `SLOW_REQUEST_MS` in `/etc/downtime.env` (default 1000), then `sudo systemctl restart downtime`. `0` turns the log off.

## 9. Sending email

DigitalOcean blocks outgoing mail on ports 25, 465, and 587 on all Droplets and recommends a third-party email service ([DigitalOcean docs](https://docs.digitalocean.com/support/why-is-smtp-blocked/)); the account's support replies say the block can't be lifted. Some providers offer another port, such as 2525, or an HTTPS API, which are not blocked ([Ghost's guide](https://docs.ghost.org/faq/digitalocean-smtp-blocked)).

**Decision (updated 2026-11-21): send email through Resend's HTTPS API.** This replaces the earlier "no email for now" decision. The uses are a welcome link for new accounts, password reset links, and session reminders with RSVP links (stories E1-E9). Email is never required: admins can still hand out temporary passwords and reset passwords by hand. The Resend key goes in `/etc/downtime.env` as `RESEND_API_KEY`, with `EMAIL_FROM` on a domain verified in Resend. The key never goes in code or logs.

Do not run your own mail server on the Droplet.

### Email: Configuration

Add these to `/etc/downtime.env`:

```
RESEND_API_KEY=re_...           # From Resend dashboard
RESEND_WEBHOOK_SECRET=whsec_... # From Resend webhook settings
EMAIL_FROM="Your Club <noreply@yourdomain.com>"
```

`RESEND_API_KEY` enables sending. Without it, email is disabled (or uses console backend in DEBUG).
`RESEND_WEBHOOK_SECRET` is required for the bounce/complaint webhook.
`EMAIL_FROM` must use a domain verified in Resend.

### Email: Running mail jobs

One long-running process, `mail_worker`, runs under systemd as `downtime-mail`. Once a minute it runs one cycle. On SIGTERM it finishes the current cycle and exits. systemd restarts it if it stops. A failed cycle is logged and the loop goes on. `deploy.sh` restarts it after each deploy.

```bash
sudo cp deploy/downtime-mail.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now downtime-mail
```

Each cycle runs the same steps as `run_mail_jobs`:
1. Sends due queued emails (`send_queued_email`)
2. Runs all registered mail jobs (reminders, etc.)
3. Records each job run in the `JobRun` table

### Archived clubs

The `purge_archived_clubs` job runs with the mail worker. It deletes each club that was archived 30 or more days ago. It never deletes user accounts.

Run `uv run python manage.py purge_archived_clubs` for a dry run. It lists the clubs and row counts and deletes nothing. Add `--apply` to delete.

Nightly backups keep data for 14 days (section 6). You can restore a purged club from a backup only within 14 days.

### Email: Manual commands

```bash
# Send queued emails now
uv run python manage.py send_queued_email

# Run all mail jobs (sending + registered jobs)
uv run python manage.py run_mail_jobs

# Send a test email to verify configuration
uv run python manage.py send_test_email you@example.com
```

### Email: Retry behavior

- Failed sends are retried 3 times with exponential backoff: 1 min, 5 min, 30 min
- After 3 failures, the message is marked `failed` with a plain-text reason in `last_error`
- Email payloads (body content) are deleted after successful send or final failure
- Expired payloads (older than 24 hours) are deleted by `send_queued_email`

### Email: Security

- The API key is never logged, printed, or stored in the database
- `last_error` contains only a short error code and message (max 200 chars), never the key
- Webhook endpoint validates Svix signatures using `RESEND_WEBHOOK_SECRET`


## 10. Demo instance

The demo runs the same release as the live site, through `/srv/app`. The deploy restarts it after a good deploy and after an automatic return. It is a second service at `https://demo.downtimemarket.com`. It has its own Linux user, its own SQLite file, and its own gunicorn on `127.0.0.1:8001`. It cannot read the live database, the live env file, or the network beyond localhost. Merge and deploy all demo changes first.

### Install

1. Check that the venv does not point into `/home`, and that the demo user can read the app. Make the user first (step 2), then run these:

```bash
readlink -f /srv/app/.venv/bin/python
```
```bash
sudo -u downtime-demo test -r /srv/app/manage.py && echo readable
```

2. Make the system user and the data directories.

```bash
sudo adduser --system --group --no-create-home downtime-demo
```
```bash
sudo install -d -m 750 -o downtime-demo -g downtime-demo /var/lib/downtime-demo /var/lib/downtime-demo/cache
```

3. Install the env file, then edit it. Set a new secret key that differs from the live key.

```bash
sudo install -m 640 -o root -g downtime-demo /srv/app/deploy/downtime-demo.env.example /etc/downtime-demo.env
```
```bash
sudo nano /etc/downtime-demo.env
```

4. Let `deploy` restart the demo. Paste one line: `deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart downtime-demo`

```bash
sudo visudo -f /etc/sudoers.d/downtime-demo
```

5. DNS. In Cloudflare, add a proxied (orange cloud) record for `demo`. Set SSL/TLS to Full (strict). Leave "Always Use HTTPS" off until Caddy has its first certificate, or make sure `/.well-known/acme-challenge/` is not redirected.

6. Add the rate limit plugin to Caddy, and check it.

```bash
sudo caddy add-package github.com/mholt/caddy-ratelimit
```
```bash
caddy list-modules | grep rate_limit
```
```bash
sudo apt-mark hold caddy
```

An apt upgrade replaces the Caddy binary and removes the plugin. Caddy then rejects the whole config, and the live site goes down too. To upgrade Caddy: run `sudo apt-mark unhold caddy`, upgrade, run `sudo caddy add-package github.com/mholt/caddy-ratelimit` again, check `caddy list-modules | grep rate_limit`, then hold the package again.

7. Copy the Caddy files. Validate before you reload. A failed validate leaves the old config running.

```bash
sudo cp /srv/app/deploy/Caddyfile /srv/app/deploy/cloudflare-ips.caddy /etc/caddy/
```
```bash
caddy validate --config /etc/caddy/Caddyfile
```
```bash
sudo systemctl reload caddy
```

8. Install the units. The first start migrates the demo database.

```bash
sudo cp /srv/app/deploy/downtime-demo.service /srv/app/deploy/downtime-demo-maintain.service /srv/app/deploy/downtime-demo-maintain.timer /etc/systemd/system/
```
```bash
sudo systemctl daemon-reload
```
```bash
sudo systemctl enable --now downtime-demo
```
```bash
sudo systemctl start downtime-demo-maintain
```
```bash
sudo systemctl enable --now downtime-demo-maintain.timer
```

From now on, `deploy.sh` restarts the demo after each live deploy while `/etc/downtime-demo.env` exists. A demo failure prints a warning and does not fail the live deploy.

### Check

```bash
curl -s -H "Host: demo.downtimemarket.com" -H "X-Forwarded-Proto: https" http://127.0.0.1:8001/healthz
```
```bash
systemctl list-timers | grep demo
```

Then open `https://demo.downtimemarket.com`. A request that does not come from Cloudflare gets 403.

### Logs

```bash
journalctl -u downtime-demo
```
The demo logs slow requests the same way: `journalctl -u downtime-demo | grep slow_request`.
```bash
journalctl -u downtime-demo-maintain
```

### Refresh the Cloudflare ranges

Get the new lists from `https://www.cloudflare.com/ips-v4` and `https://www.cloudflare.com/ips-v6`. Put them in `deploy/cloudflare-ips.caddy`, merge, copy the file to `/etc/caddy/`, then run `caddy validate` and reload Caddy.

### Turn the demo off

```bash
sudo systemctl disable --now downtime-demo-maintain.timer downtime-demo
```
```bash
sudo mv /etc/downtime-demo.env /root/downtime-demo.env.off
```

Moving the env file matters: `deploy.sh` keys on it. Then remove the `demo.downtimemarket.com` block from `/etc/caddy/Caddyfile` (or replace its body with `respond 503`), validate, and reload Caddy. To delete the data, run `sudo rm -r /var/lib/downtime-demo`.

## 11. Cloudflare proxy for the live site

This section puts `https://app.downtimemarket.com` behind the Cloudflare proxy. Cloudflare then absorbs floods and bots, and serves static files from its edge. The app block in `deploy/Caddyfile` then refuses any peer outside Cloudflare's ranges. It passes the `CF-Connecting-IP` header to Django as `X-Forwarded-For`, so the per-IP rate limits still see the real visitor. `RATELIMIT_TRUST_XFF=1` is already set.

Do the steps in order. Install the new Caddyfile only after the proxy is on. If you install it while the DNS record is grey, every visitor gets 403.

### Before you start

- Section 10 steps 6 and 7 are done: the rate limit plugin is built into Caddy, and `/etc/caddy/cloudflare-ips.caddy` exists.
- A release that contains this change is deployed. That puts the new `deploy/Caddyfile` in `/srv/app/deploy/`.
- Keep `fail2ban` to the `sshd` jail. An HTTP jail would ban Cloudflare's IPs.

```bash
sudo fail2ban-client status
```

### 1. Note the server IP

Do this while the record is still "DNS only". Use the A record, and the AAAA record if one exists.

```bash
dig +short A app.downtimemarket.com
```
```bash
dig +short AAAA app.downtimemarket.com
```

### 2. Point the deploy secrets at the IP

SSH does not pass through the Cloudflare proxy. Without this step, releases fail once the proxy is on. Replace `<server-ip>` with the IPv4 address.

```bash
gh secret set DEPLOY_HOST --repo bernvaughn/west-marches-game-tracker-app --body "<server-ip>"
```
```bash
ssh-keyscan -t ed25519 <server-ip> | gh secret set DEPLOY_KNOWN_HOSTS --repo bernvaughn/west-marches-game-tracker-app
```

Check the key. The two fingerprints must match.

```bash
ssh-keyscan -t ed25519 <server-ip> | ssh-keygen -lf -
```
```bash
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Test a release. Read the current tag, then deploy that same tag again.

```bash
ssh deploy@<server-ip> cat /var/lib/downtime/last-deployed-tag
```
```bash
gh workflow run deploy.yml --repo bernvaughn/west-marches-game-tracker-app -f tag=<tag>
```
```bash
gh run watch --repo bernvaughn/west-marches-game-tracker-app
```

Also set `HostName <server-ip>` in the `ssh dm` entry of `~/.ssh/config`. Everywhere this file says `<host>`, use the server IP from now on.

### 3. Cloudflare settings

Set these in the Cloudflare dashboard for `downtimemarket.com`, before you turn the proxy on.

1. **SSL/TLS > Overview:** choose **Full (strict)**. Caddy holds a valid Let's Encrypt certificate, so strict mode works.
2. **SSL/TLS > Edge Certificates:** keep **Always Use HTTPS** off, or keep any redirect rule away from `/.well-known/acme-challenge/*`. Caddy renews its certificate over that path.
3. **Security > Bots:** turn **Bot Fight Mode** off. On the Free plan, no rule can skip it. It blocks MCP, OAuth, calendar feed and webhook clients, which cannot solve a challenge. Turn **Block AI bots** off too, because MCP clients can use AI user agents.
4. **Security > Settings:** do not use the **I'm Under Attack** security level.
5. **Security > WAF > Custom rules:** make a rule named `App machine clients`. Put it **first** in the order. Set the action to **Skip**. Tick all remaining custom rules, all rate limiting rules, all managed rules, and the legacy features Browser Integrity Check, Security Level and User Agent Blocking. Use this expression (edit as expression):

```text
(http.host eq "app.downtimemarket.com" and (http.request.uri.path eq "/mcp" or starts_with(http.request.uri.path, "/mcp/") or starts_with(http.request.uri.path, "/oauth/") or starts_with(http.request.uri.path, "/.well-known/") or starts_with(http.request.uri.path, "/sessions/feed/") or http.request.uri.path eq "/mail/webhook/resend/" or http.request.uri.path eq "/healthz"))
```

   If the rule already exists, edit its expression. Club MCP URLs (`/mcp/<club-slug>`) need the `/mcp/` clause.
6. **Caching > Configuration:** set **Caching Level** to **Standard**. Django versions static URLs with `?v=<hash>`, and Standard keeps the query string in the cache key. Never choose "Ignore query string": it serves stale CSS and JS for a year. Set **Browser Cache TTL** to **Respect Existing Headers**.
7. **Caching > Cache Rules:** make a rule named `No HTML cache`. Use this expression, and set the action to **Bypass cache**. Never add a "Cache Everything" rule.

```text
(http.host eq "app.downtimemarket.com" and not starts_with(http.request.uri.path, "/static/"))
```

8. **Speed > Optimization** and **Scrape Shield:** turn **Rocket Loader**, **Email Address Obfuscation** and automatic **Web Analytics** injection off. The site's Content Security Policy is `script-src 'self'`, and these features inject scripts.

### 4. Turn the proxy on

In **DNS**, edit the `app` A record (and the AAAA record if it exists). Switch **Proxy status** to **Proxied** (orange cloud). Then do step 5 at once. Until you do, Django's rate limits key on Cloudflare's IPs.

### 5. Install the Caddyfile

On the server, as the admin account:

```bash
sudo cp /srv/app/deploy/Caddyfile /srv/app/deploy/cloudflare-ips.caddy /etc/caddy/
```
```bash
caddy validate --config /etc/caddy/Caddyfile
```
```bash
sudo systemctl reload caddy
```

### 6. Check

From your own computer. Replace `<server-ip>`.

The DNS answer must show Cloudflare addresses, not the server.

```bash
dig +short app.downtimemarket.com
```

The headers must include `server: cloudflare` and `cf-ray`.

```bash
curl -sI https://app.downtimemarket.com/healthz
```

A direct connection to the server must give 403.

```bash
curl -s -o /dev/null -w "%{http_code}\n" --resolve app.downtimemarket.com:443:<server-ip> https://app.downtimemarket.com/healthz
```

Copy a static URL with `?v=` from the page source. Run this twice. The second answer must show `cf-cache-status: HIT` and `cache-control: public, max-age=31536000, immutable`.

```bash
curl -sI "https://app.downtimemarket.com/static/<path>?v=<hash>"
```

An HTML page must never show `cf-cache-status: HIT`. Expect `DYNAMIC` or `BYPASS`.

```bash
curl -sI https://app.downtimemarket.com/accounts/login/
```

The OAuth metadata must be JSON, not a challenge page.

```bash
curl -s https://app.downtimemarket.com/.well-known/oauth-authorization-server
```

An unauthenticated MCP call must give 401. A 403 or a challenge page means the skip rule is wrong.

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST https://app.downtimemarket.com/mcp
curl -s -o /dev/null -w "%{http_code}\n" -X POST https://app.downtimemarket.com/mcp/<club-slug>
```

The second call gives 401 for a real club slug and 404 for an unknown one.

Open a calendar feed URL from the app. It must give 200 with `content-type: text/calendar`.

```bash
curl -s -o /dev/null -w "%{http_code} %{content_type}\n" "<calendar-feed-url>"
```

Last, run the release test from step 2 again.

### 7. Roll back

1. In the app block of `/etc/caddy/Caddyfile`, delete the line `respond @not_cloudflare 403` **and** the line `header_up X-Forwarded-For ...`. Delete both. Without the proxy, `CF-Connecting-IP` is missing, so every visitor would share one rate limit key. A direct peer could also forge it.

```bash
caddy validate --config /etc/caddy/Caddyfile
```
```bash
sudo systemctl reload caddy
```

2. In Cloudflare **DNS**, set the `app` record back to **DNS only** (grey cloud).
3. Leave the deploy secrets on the server IP. SSH works either way.

To switch the proxy on again, repeat steps 4 and 5.

### Refresh the ranges

The Cloudflare ranges file serves both the live site and the demo. See "Refresh the Cloudflare ranges" in section 10.

## 12. Site admin two-factor sign-in

Site admins sign in with an authenticator app. The app asks for it after the password.

1. At the first sign-in, a site admin sets up an app. The page then shows 10 recovery codes once.
2. Each recovery code works once. Site settings, "Make new recovery codes", replaces them.
3. If an admin loses the app and the codes, run the reset command over ssh. Use the same `cd /srv/app` and env lines as section 3:
```bash
.venv/bin/python manage.py reset_two_factor <email>
```
4. The command removes every device of that account. The owner sets up an app again at the next page load.

## Changelog stamp

After `uv sync`, `deploy.sh` runs `python -m core.changelog stamp --tag <tag>`. It writes the gitignored `changelog/stamped.json`. That file gives each entry file the first release tag that added it. A failed stamp prints a warning and the deploy goes on. New entries then show as "Not released yet" until the next deploy.
