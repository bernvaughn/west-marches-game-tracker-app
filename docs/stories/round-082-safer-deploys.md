## Round 82: safer deploys (2026-12-16)

**U497 A code rollback still works after new columns.** As the site owner, I want every new required column to have a database default, so that I can roll the code back to the last release and the older code can still add rows. *(accounts, player_characters, deploy)*
- Every new NOT NULL column has a `db_default`. A test fails on a new NOT NULL column without one.
- The older release can still add a user, a club and a character.

**U498 A failed deploy returns to the last release by itself.** As the site owner, I want a failed deploy to switch back to the last release, so that a bad release does not leave the site down. *(deploy)*
- A failed migration leaves the old release live.
- A failed `/healthz` or login page check switches back to the previous release and exits 1.
- The database is never restored by itself.

**U499 A stale or damaged backup makes the backup pull fail.** As the site owner, I want the backup pull to fail when the newest backup is old or damaged, so that I learn about a broken backup at once. *(deploy)*
- It fails when there is no backup, or the newest is older than 26 hours (from the file name).
- It fails when the integrity check fails or `sqlite3` is missing.

**U500 The owner can copy backups to S3-compatible storage and ping a monitor.** As the site owner, I want backups copied off the server and a monitor pinged, so that I keep a copy and know when a run did not happen. *(deploy)*
- It is off unless `DOWNTIME_BACKUP_S3_URI` is set. A failed upload fails the run.
- The ping runs after full success only. A failed ping only warns.

**U501 Every pull request checks the migration from the last release.** As the site owner, I want CI to migrate a database from the last release, so that a bad migration shows before a release. *(ci)*
- CI migrates a seeded database from the last release tag with the PR code.
- The old code then writes a user, a club and a character to it.

**U502 Browser tests run every night.** As the site owner, I want the browser tests to run every night, so that a broken page shows within a day. *(ci)*
- They run at 04:00 UTC and by hand, never on pull requests.
- A failed run emails the owner.

**U503 The screenshot script reaches every page it lists.** As the site owner, I want the screenshot script to load every page it lists, so that screenshots are complete. *(scripts)*
- Every listed page loads at 390 px.
- A test fails on any `FAIL` line.

**U504 The owner sees which catch-up commands each club still needs.** As the site owner, I want a report of the catch-up commands each club still needs, so that no club misses one. *(core, deploy)*
- `catch_up_report` lists the missing commands per club.
- A writing run records itself. A dry run does not.
- Each deploy prints the report.

