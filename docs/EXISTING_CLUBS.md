# Updating existing clubs

A new club is seeded when the site admin creates it. A club that already exists does not get seed data that was added later. Management commands bring an existing club up to date. This page lists them.

Keep this page current: when a story adds seed data or changes what a new club gets, it adds a command here (or extends one) and lists it below.

## Running a command

Locally:

```bash
DJANGO_DEBUG=1 uv run python manage.py <command> --club <club-slug>
```

On the server, use the same wrapper as the other commands in [DEPLOY.md](DEPLOY.md#3-first-deploy-and-first-admin):

```bash
ssh dm "sudo -u deploy bash -c 'cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py <command> --club <club-slug>'"
```

Every command acts on one club (`--club <slug>`) unless the table says it has `--all`. Run `manage.py <command> --help` for the exact options.

## Dry runs and writes

The commands are not all the same, so check this column before you run one:

| Command | Without a flag | To write |
| --- | --- | --- |
| `seed_item_weights` | Dry run | `--apply` |
| `convert_seeded_bundles` | Dry run | `--apply` |
| `rename_seeded_items` | Dry run | `--apply` |
| `convert_to_stacked` | **Writes** | Use `--dry-run` to preview |
| `seed_pack_containers` | **Writes** | Use `--dry-run` to preview |
| `seed_starting_equipment` | **Writes** | No preview. See the warning on `--force`. |
| `seed_general_store` | **Writes** | No preview |

The seed and convert commands are safe to run twice, and a second run changes nothing. `convert_to_stacked` refuses an item that is already stacked.

## The commands

### `seed_starting_equipment --club <slug> [--name <name>] [--force]`

Creates the "2024 D&D Default" starting equipment template, the starting items and the level coins for the club. A plain run leaves an existing template alone. It still configures the packs.

`--force` upgrades an existing template to the current choice groups. **It replaces admin edits to that template's lines and coins.** Use it only on a template nobody has customised.

### `seed_pack_containers --club <slug> [--dry-run]`

Turns the seven standard starting packs into containers with their PHB contents, so a character can open them. It only configures packs that are already in the club's item catalogue, and skips packs that already have contents.

### `seed_general_store --club <slug>`

Adds the General Store, run by Mabel Packwell, stocked with the basic adventuring gear.

### `seed_item_weights (--club <slug> | --all) [--apply]`

Fills in the SRD weight on seeded items whose weight is blank. It never changes a weight that is already set, including one an admin set. `--all` covers every club.

### `convert_seeded_bundles --club <slug> [--apply]`

Converts the seeded bundle items (such as Arrows (20) and Crossbow Bolts) to stacked items, with units. Run it once per club after the stacked-ammunition release.

### `rename_seeded_items --club <slug> [--apply]`

Brings the club's seeded item names up to the current seed. It merges duplicates, splits map case and updates the slots in the Diplomat's Pack.

### `convert_to_stacked --club <slug> --item <item> --unit-name <unit> [--factor N] [--dry-run]`

Converts one item to a stacked item. It is not a seed command. Use it for an item the GM wants counted in units, such as sheets, feet or arrows. Owned quantities are multiplied by `--factor` once, shop lines become bundle lines of that size, and junk marks scale. It is all or nothing: if it refuses, it writes nothing.

## Suggested order for a club that is far behind

1. `seed_starting_equipment --club <slug>` (the template, items and packs)
2. `rename_seeded_items --club <slug>`, then again with `--apply`
3. `convert_seeded_bundles --club <slug>`, then again with `--apply`
4. `seed_general_store --club <slug>`
5. `seed_item_weights --club <slug>`, then again with `--apply`

Preview each dry run before you apply it.

## Not for existing clubs

- `seed_demo` creates the local demo club with known logins and a known agent token. Never run it on a hosted site.
- The mail and prune commands (`send_queued_email`, `run_mail_jobs`, `prune_email`, `prune_notices`) are operations, not seeding. See [DEPLOY.md](DEPLOY.md#9-sending-email).
