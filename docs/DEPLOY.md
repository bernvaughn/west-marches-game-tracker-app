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

The server already exists: Ubuntu 24.04, Caddy installed, a Linux user `deploy` who owns `/srv/app`, `/var/lib/downtime`, and `/var/backups/downtime`, and `/etc/downtime.env` holding the production settings. DNS is a Cloudflare A record for `app.downtimemarket.com`.

An optional demo instance runs beside it (`demo.downtimemarket.com`, gunicorn on `127.0.0.1:8001`, its own SQLite file). See section 10.

Deploy flow (4 lines):
1. Publish a GitHub release with a tag such as `v0.1.0`.
2. The workflow streams `deploy/deploy.sh` from that tag onto the Droplet over SSH.
3. The script backs up the database, checks out the tag, migrates, collects static files, restarts gunicorn, and polls `/healthz`.
4. If the health check fails, the script prints the previous tag; re-run the script with that tag to roll back.

## 2. One-time server setup

What already exists on the server (do not recreate it):
- Ubuntu 24.04 Droplet, UFW allows 22, 80, 443
- Caddy (official apt package), config at `/etc/caddy/Caddyfile`
- User `deploy` owning `/srv/app`, `/var/lib/downtime`, `/var/backups/downtime`
- `uv` at `/home/deploy/.local/bin/uv`; `sqlite3`, `git`, `curl`, `fail2ban` installed
- `/etc/downtime.env` (root:deploy, 640) with `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_PATH`, `RATELIMIT_TRUST_XFF`, `TIME_ZONE`

The whitelist rate limit counts POSTs per club admin. Set these optional variables in `/etc/downtime.env` to override its defaults.

- `RATELIMIT_WHITELIST_ATTEMPTS` defaults to 30 POSTs per window.
- `RATELIMIT_WHITELIST_WINDOW` defaults to 3600 seconds.

Do the setup in this order:
1. Run the first deploy (section 3, first command). It clones the repo into `/srv/app`, installs `/srv/app/.venv`, migrates, and collects static files.
2. That first deploy then fails at its "restart service" step, because the unit file is not installed yet. This is expected. The health check does not run.
3. Install the files below from `/srv/app/deploy/`. All paths are absolute, so the working directory does not matter.
4. Re-run the same deploy command. It now restarts the service, passes the health check, and records the tag.

`deploy` can only run `sudo systemctl restart downtime`. So run the install steps as the owner's admin account, with `sudo`.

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

Install the mail timer unit and timer:
```bash
sudo cp /srv/app/deploy/downtime-mail.service /etc/systemd/system/downtime-mail.service
```
```bash
sudo cp /srv/app/deploy/downtime-mail.timer /etc/systemd/system/downtime-mail.timer
```
```bash
sudo systemctl daemon-reload
```
```bash
sudo systemctl enable --now downtime-mail.timer
```

## 3. First deploy and first admin

Run this from your own clone of the repo, on your PC. It streams your local `deploy/deploy.sh` onto the Droplet and deploys tag `v0.1.0`:
```bash
ssh deploy@<host> 'bash -s -- v0.1.0' < deploy/deploy.sh
```

On the very first run this fails at the restart step. Install the files as section 2 says, then run the same command again.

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

The deploy writes the tag to `/srv/app/VERSION`, and the footer shows it after the service restarts.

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

## 5. Rollback

Re-run the deploy command with the previous tag:

```bash
ssh deploy@<host> 'bash -s -- <previous-tag>' < deploy/deploy.sh
```

The previous tag is printed by a failed deploy, and it is also stored in `/var/lib/downtime/last-deployed-tag` before the next deploy.

Code rollback is safe only for migrations that add things (new tables, columns, or rows). For any other migration, restore the pre-deploy backup instead (section 6). The script takes a backup before every deploy, so that backup is the real safety net.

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

The owner's PC pulls `/var/backups/downtime` with `rsync`, using a read-only SSH key. The script is `deploy/pull-backups.sh`, which runs inside WSL on the owner's PC; read its header comments for its settings.

## 8. Troubleshooting

```bash
journalctl -u downtime
```
```bash
journalctl -u downtime-mail
```
```bash
systemctl list-timers | grep downtime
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
- Redirect loop: the proxy header is missing — Caddy must set `X-Forwarded-Proto: https` (Django trusts it and redirects plain HTTP to HTTPS).
- If gunicorn will not start, check `/etc/downtime.env` and `sudo systemctl status downtime`.
- Demo problems: see section 10. Use `journalctl -u downtime-demo` and `sudo systemctl status downtime-demo`.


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

The app uses a single systemd timer that runs every minute:

```bash
# Install the service and timer
sudo cp deploy/downtime-mail.service /etc/systemd/system/
sudo cp deploy/downtime-mail.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now downtime-mail.timer
```

This runs `run_mail_jobs` which:
1. Sends due queued emails (`send_queued_email`)
2. Runs all registered mail jobs (reminders, etc.)
3. Records each job run in the `JobRun` table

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

The demo runs the same code as a second service at `https://demo.downtimemarket.com`. It has its own Linux user, its own SQLite file, and its own gunicorn on `127.0.0.1:8001`. It cannot read the live database, the live env file, or the network beyond localhost. Merge and deploy all demo changes first.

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

## Changelog stamp

After `uv sync`, `deploy.sh` runs `python -m core.changelog stamp --tag <tag>`. It writes the gitignored `changelog/stamped.json`. That file gives each entry file the first release tag that added it. A failed stamp prints a warning and the deploy goes on. New entries then show as "Not released yet" until the next deploy.
