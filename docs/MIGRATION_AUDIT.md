# Migration audit

A migration must run on a real production database, not only on an empty one. Each week we
audit data migrations and harden them without changing their result. Results: `ok`,
`hardened`, `bug filed`.

Week 1 (2026-12-19) covers the 9 data migrations added since v1.8.4. Production still runs
v1.8.4, because the v1.9.0 deploy failed. The next audit starts from migrations added after v1.9.0.

| Migration | Date | Result | Note |
| --- | --- | --- | --- |
| `agent_access.0012_hash_stored_oauth` | 2026-12-19 | ok | |
| `character_build.0003_parts_and_adjustments` | 2026-12-19 | ok | |
| `character_build.0004_move_perception_bonus` | 2026-12-19 | hardened | Calls live app code. See bug [01a28c70-1fea-7ec2-abbd-0610aeabd978](https://app.codeherder.com/vaughnjbernards-account/vaughnjbernards-workspace/-/tasks/01a28c70-1fea-7ec2-abbd-0610aeabd978). Hardened in PR #1677; probe confirmed it reads only fields in its ancestor state. Added upgrade test `test_migration_0004_branches.py`. |
| `character_options.0007_remove_srd_subclass_sentence` | 2026-12-19 | hardened | Helper copied into the migration. Test: `test_migration_0007_0009_old_rows.py`. |
| `character_options.0009_species_edition_tags` | 2026-12-19 | hardened | Helper copied into the migration. Same test. |
| `character_options.0011_option_is_srd` | 2026-12-19 | ok | |
| `items.0023_lowercase_item_tag_names` | 2026-12-19 | ok | |
| `items.0024_item_tag_names_use_spaces` | 2026-12-19 | ok | |
| `items.0027_mark_srd_items` | 2026-12-19 | ok | |
| `player_characters.0027_character_portrait_keys` | 2026-12-21 | ok | Uses `apps.get_model` only. `.update()` per key needs no signals. Running it twice does nothing. Has a reverse. Test exists: `player_characters/tests/test_portrait_key_migration.py`. |
| `character_build.0008_at_most_one_value_and_more` | 2026-12-21 | ok | The new check is the old one plus `weapon IS NULL`. Existing rows have a null `weapon`. |
| `items.0028_item_weapon_fields` | 2026-12-21 | ok | The new columns default to blank or null, which pass both checks. Test exists: `items/tests/test_weapon_migration.py`. |
| `spells.0003_featurespell_option` | 2026-12-21 | ok | Old rows have a null `option` and were unique on (feature, spell). |

The other migrations since v1.9.0 are AddField with `db_default` or null, CreateModel, or choices-only AlterField. They need no row. Skip `character_options` 0007 and 0009: they are listed as hardened and unchanged since #1676. `makemigrations --check --dry-run` is clean on main (fca3e83d).

The next audit starts from migrations added after commit `76bcd8dbe72dbc2118932e0321c8d2e386b50c72`.

Do not change any migration, CI file, story file or changelog. A test-and-docs change gets no changelog entry.