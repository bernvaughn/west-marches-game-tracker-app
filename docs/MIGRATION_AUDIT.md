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
| `character_build.0004_move_perception_bonus` | 2026-12-19 | bug filed | Calls live app code. See bug [01a28c70-1fea-7ec2-abbd-0610aeabd978](https://app.codeherder.com/vaughnjbernards-account/vaughnjbernards-workspace/-/tasks/01a28c70-1fea-7ec2-abbd-0610aeabd978). |
| `character_options.0007_remove_srd_subclass_sentence` | 2026-12-19 | hardened | Helper copied into the migration. Test: `test_migration_0007_0009_old_rows.py`. |
| `character_options.0009_species_edition_tags` | 2026-12-19 | hardened | Helper copied into the migration. Same test. |
| `character_options.0011_option_is_srd` | 2026-12-19 | ok | |
| `items.0023_lowercase_item_tag_names` | 2026-12-19 | ok | |
| `items.0024_item_tag_names_use_spaces` | 2026-12-19 | ok | |
| `items.0027_mark_srd_items` | 2026-12-19 | ok | |

Week 2 (2026-12-21) covers one new data migration since v1.9.0, plus 4 re-audited or schema
migrations. No migration file changed.

| Migration | Date | Result | Note |
| --- | --- | --- | --- |
| `player_characters.0027_character_portrait_keys` | 2026-12-21 | ok | Uses `apps.get_model` only. Safe to run twice. Has a reverse. Test: `test_portrait_key_migration.py`. |
| `character_build.0004_move_perception_bonus` | 2026-12-21 | hardened | It called live app code before #1677 and no longer does. New test: `test_migration_0004_branches.py`. |
| `character_build.0008_remove_characterchoice_character_build_choice_at_most_one_value_and_more` | 2026-12-21 | ok | New check is the old one plus `weapon IS NULL`. Old rows have a null `weapon`. |
| `items.0028_item_weapon_fields` | 2026-12-21 | ok | New columns default to blank or null and pass both checks. Test: `test_weapon_migration.py`. |
| `spells.0003_featurespell_option` | 2026-12-21 | ok | Old rows have a null `option` and stay unique on (feature, spell). |

Week 3 (2026-12-28) covers three data migrations added after v1.9.0. All are ok and have existing tests.

| Migration | Date | Result | Note |
| --- | --- | --- | --- |
| `character_options.0030_fill_default_summaries` | 2026-12-28 | ok | `character_options/tests/test_migration_0030_old_rows.py` |
| `play_sessions.0016_move_sessions_onto_tables` | 2026-12-28 | ok | `play_sessions/tests/test_tables_data_migration.py` |
| `player_characters.0030_character_starting_level` | 2026-12-28 | ok | `starting_equipment/tests/test_magic_starting_level.py` |

The 51 schema migrations were scanned; no risk was found.

The next audit starts from migrations added after commit `65a6c30`.
