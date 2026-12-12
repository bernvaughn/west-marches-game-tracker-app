### Seeded

| Area | Details |
| --- | --- |
| XP table | Default bands from `map/xp.py` (`copy_default_xp_table`). |
| Character options | Default species (11), classes (12), backgrounds (16) from `character_options/defaults.py`, seeded by `seed_default_options` in `character_options/services.py`. |
| Club admin | First admin from the form. The app sets a temporary password and `must_change_password`. |
| Items | Default item catalogue (171 items) from the starting-equipment data and the General Store gear list. Includes 8 stacked gear items (ammunition and small consumables sold in unit bundles). Item weights from the SRD and gear lists are set on catalogue and General Store items. |
| Starting equipment | Active template named "2024 D&D Default". Holds class entries, background entries, and level rows (levels 2-20) that grant a coin bag, 0 flat coins. Each "X or Y" option of the 2024 PHB is a choice group (see below). |
| Starting packs | The seven standard packs (Explorer's, Priest's, Dungeoneer's, Burglar's, Scholar's, Diplomat's, Entertainer's) are containers with their PHB contents as fixed slots. A character can open them. |
| Shops | General Store run by Mabel Packwell (halfling grocer), sells at 100%/buys at 75%, stocks all Adventuring Gear plus ammunition, unlimited quantity, in "Always open" rotation at street position 0. Stacked ammunition is stocked as bundle lines whose bundle size matches the item's unit size. |
| Item tags | The ten SRD item tags (weapon, sword, martial, light, metal, armor, medium, heavy, shield, ammunition), with the seeded SRD items tagged (for example Longsword gets weapon, martial, sword, metal). |
| **Enchantments** | Example enchantments and their required tags, seeded via `seed_club_enchantments` in `club_seeding.py`. Idempotent; a second run creates nothing new. |

### Not seeded

Characters, quests, hex maps and locations, downtime actions, ledger entries, messages, demo users, play sessions, player-written items, club mail settings. The GM creates these. Other (non-ammunition) stacked items are not seeded for a new club either; the GM converts them on the convert page or with `uv run python manage.py convert_to_stacked --club <slug>`.

### Rules

- Seeding runs in the club-creation transaction. A failure rolls back the whole club.
- Every seeder is idempotent. It never overwrites edited rows.
- Existing clubs are not backfilled. They can run `uv run python manage.py seed_starting_equipment --club <slug>` to get the current catalogue and template, then `uv run python manage.py convert_seeded_bundles --club <slug> --apply` to convert seeded bundle items to stacked items (dry run without `--apply`).
- The sibling `uv run python manage.py rename_seeded_items --club <slug>` command brings an existing club's item names up to the current seed (dry run by default; add `--apply`). It ships in a sibling story; see docs/DEPLOY.md.
- A plain run leaves an existing template unchanged. It still adds missing catalogue items and configures packs that have no slots.
- `--force` upgrades an existing template. It resets entry coins and makes each entry's lines match the default data in order. It deletes stale lines, for example an old fixed line that is now a choice default. A forced run on a template that already matches writes no lines.
- `seed_pack_containers --club <slug>` configures the packs only. It skips a pack that already has slots.
- `seed_general_store --club <slug>` adds the General Store to an existing club. It never runs automatically; a deleted shop does not return on its own.
- `seed_item_weights --club <slug> --apply` backfills SRD and gear-list weights onto seeded items whose weight is blank for an existing club. Use `--all` instead of `--club <slug>` to backfill every club. Dry run without `--apply`; never overwrites an admin-set weight. Idempotent.
- `seed_item_tags --club <slug> --apply` creates the ten SRD item tags and tags the seeded SRD items on an existing club. Dry run without `--apply`; never removes or renames an admin tag. Idempotent.
- `convert_seeded_bundles --club <slug> --apply` converts the seeded bundle items (such as Arrows (20) and Crossbow Bolts) to stacked items, with units. Run it once per club after the stacked-ammunition release.
- `rename_seeded_items --club <slug> [--apply]` brings the club's seeded item names up to the current seed. It merges duplicates, splits map case and updates the slots in the Diplomat's Pack. Dry run by default; add `--apply` to write.
- Coin range: a container may have `coins_min_cp`, `coins_max_cp`, and optional `coins_round_cp` (all in copper). A container with no slots but a coin range is openable.
- Roll rule: with no step, `randint(min, max)`. With a step, uniform over multiples from the first at or above `min` to the last at or below `max`. A fixed amount without a step draws nothing.
- Coin line: an `opened` entry gains a coin line (`item=None`, `quantity=0`, `coins=N`) only when the roll is above 0 cp. The `coins_cp` column on `ContainerOpening` stores the amount for replay.
- Seeding: the demo bag is seeded; four starting equipment coin bag items per club (value 0, container, coin range from `coin_bags.py`). Level rows 2-20 grant a bag, level 1 has none. `--force` resets `coins_cp` and `coin_bag`.

## Still open

Nothing right now.

## Character stats (U174-U185)

Character stats (U174-U185) read existing data; no new models or stored statistics.