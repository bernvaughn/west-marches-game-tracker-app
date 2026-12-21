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

Week 2 (2026-12-21) covers the 3 data migrations added since v1.9.0.

| Migration | Date | Result | Note |
| --- | --- | --- | --- |
| `character_build.0005_add_armor_options` | 2026-12-21 | ok | |
| `character_options.0010_additional_features` | 2026-12-21 | hardened | Helper copied into the migration. |
| `items.0028_additional_item_tags` | 2026-12-21 | ok | |
