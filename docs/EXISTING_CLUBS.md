# Updating existing clubs

A new club is seeded when the site admin creates it. A club that already exists does not get seed data that was added later. Management commands bring an existing club up to date. This page lists them.

Keep this page current: when a story adds seed data or changes what a new club gets, it adds a command here (or extends one) and lists it below.

## Which clubs need what

New clubs are seeded with the data below from the date shown. A club created **on or after** that date already has it and does not need the catch-up command. A club created before it does.

Dates are the day the change merged to `main` (UTC), taken from the pull request. A club only has the new seed data if the site was deployed with that change before the club was created, so if your deploy came later, use your deploy date instead.

| Seed data | New clubs have it from | Catch-up command | Key |
| --- | --- | --- | --- |
| Item catalogue and the default starting equipment template | 2026-11-20 ([#380](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/380)) | `seed_starting_equipment` | `starting_equipment` |
| Choice groups in the template and openable starting packs | 2026-11-20 ([#407](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/407)) | `seed_starting_equipment --force`, `seed_pack_containers` | `starting_choice_groups`, `pack_containers` |
| General Store (Mabel Packwell) | 2026-11-20 ([#411](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/411)) | `seed_general_store` | `general_store` |
| Stacked ammunition and bundle lines in the General Store | 2026-11-21 ([#439](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/439)) | `convert_seeded_bundles` | `stacked_bundles` |
| Clearer "Variant (Kind)" item names | 2026-11-22 ([#488](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/488)) | `rename_seeded_items` | `item_names` |
| SRD weights on 15 gear items only | 2026-11-24 ([#550](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/550)) | `seed_item_weights` | `item_weights_gear` |
| SRD weights on every seeded item that has one | 2026-12-06 ([#852](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/852)) | `seed_item_weights` | `item_weights_all` |
| Coin bags for starting equipment level rows | 2026-12-10 ([#953](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/953)) | `seed_coin_bags` | `coin_bags` |
| Item tags (ten SRD tags and tagged SRD items) | 2026-12-11 ([#964](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/964)) | `seed_item_tags` | `item_tags` |
| Bundle weights for stacked items and corrected ammunition and gear weights | 2026-12-11 ([#912](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/912)) | `seed_item_weights --all --apply` | `bundle_weights` |
| SRD weights fixed on seven items and filled on sixteen more | 2026-12-18 (U154) | `seed_item_weights --all --apply` | `srd_item_weights` |
| Owner's example enchantments | 2026-12-12 ([#1005](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/1005)) | `seed_enchantments` | `enchantments` |
| SRD 5.2.1 class, subclass, species, background and feat features | 2026-12-14 (U333) | `seed_srd_features --all --apply` | `srd_features` |
| SRD multiclass traits; Core Traits marked first class only | 2026-12-15 (U355) | `seed_srd_features --all --apply` | `srd_multiclass` |
| Goliath species and its SRD features | 2026-12-15 (U334) | `seed_srd_features --all --apply` | `goliath` |
| SRD 5.1 (2014) option set, used only under 2014 rules | 2026-12-15 (U372) | `seed_srd_features --all --apply` | `srd_2014` |
| Level-table uses and pool keys on SRD class pools | 2026-12-20 (U795) | `seed_srd_features --all --apply` | `srd_class_pools` |
| One use back on a short rest for SRD 2024 Rage, Channel Divinity and Wild Shape | 2026-12-20 (U797) | `seed_srd_features --all --apply` | `srd_short_one_recharge` |
| Plain lines and rule labels on SRD fighting styles and origin feats | 2026-12-23 (U943) | `seed_srd_features --all --apply` | `srd_help_text` |
| Good first pick on the SRD Human Versatile and Epic Boon choices | 2026-12-23 (U945) | `seed_srd_features --all --apply` | `srd_recommended_picks` |
| Ranged attack bonus on SRD Archery | 2026-12-24 (U837) | `seed_srd_features --all --apply` | `srd_archery` |
| Weapon training on 2024 SRD class Core Traits | 2026-12-24 (U837) | `seed_srd_features --all --apply` | `srd_weapon_training_2024` |
| Armor and shield training on 2024 SRD class Core Traits, Protector, Warden and multiclass traits | 2026-12-26 (U1661) | `seed_srd_features --all --apply` | `srd_armor_training_2024` |
| Armor and shield training on 2014 SRD class Proficiencies, Life Domain and multiclass traits | 2026-12-26 (U1661) | `seed_srd_features --all --apply` | `srd_armor_training_2014` |
| Eldritch Invocation picks by level on the SRD Warlock (both editions); a warlock above level 1 gets open invocation picks | 2026-12-24 (U1105) | `seed_srd_features --all --apply` | `srd_invocation_counts` |
| Tool proficiency on the SRD Acolyte, Criminal, Sage and Soldier backgrounds. A Soldier character gets one open tool pick (a gaming set) | 2026-12-24 (U1089) | `seed_srd_features --all --apply` | `srd_background_tools` |
| Jack of All Trades on the SRD Bard in both editions | 2026-12-27 (U1765) | `seed_srd_features --all --apply` | `srd_jack_of_all_trades` |
| Resistance, speed and skill effects on SRD rows whose text states them: Tiefling and Dwarf resistance, Barbarian Fast Movement, Monk Unarmored Movement, Ranger Roving and the Skilled feat | 2026-12-26 (U1664) | `seed_srd_features --all --apply` | `srd_permanent_rules` |
| Both editions give Dragonborn damage resistance from Draconic Ancestry. The command keeps and reports options the club edited. | 2026-12-27 (U1664) | `seed_srd_features --all --apply` | `srd_draconic_resistance` |
| Four 2024 SRD subclass features (Intimidating Presence, Holy Nimbus, Dragon Wings, Hurl Through Hell) get their restore cost. Elemental Affinity gives resistance. The command keeps edited rows. | 2026-12-29 (B1) | `seed_srd_features --all --apply` | `srd_restore_costs` |
| Mark options whose names match the SRD choices on an SRD feature in either edition. | 2026-12-29 (U2377) | `seed_srd_features --all --apply` | `srd_option_marks` |
| SRD feature uses, recharge and level tables | 2026-12-16 (U453) | `seed_srd_features --all --apply` | `srd_feature_numbers` |
| SRD feat, feature and option effects; the 2014 Ability Score Improvement feat | 2026-12-18 (U633) | `seed_srd_features --all --apply` | `srd_effects` |
| Advantage on initiative for SRD Feral Instinct (2014, 2024) and Remarkable Athlete (2024) | 2026-12-18 (U715) | `seed_srd_features --all --apply` | `srd_initiative_advantage` |
| SRD armor and shield AC numbers | 2026-12-18 (U732) | `seed_item_armor --all --apply` | `srd_item_armor` |
| SRD weapon damage, properties, range and category | 2026-12-20 (U836) | `seed_item_weapons --all --apply` | `srd_item_weapons` |
| The 17 SRD weapons that no starting kit holds (Glaive, Halberd, Maul and more). It creates only names the club lacks and ignores the plan item limit | 2026-12-24 (U1099) | `seed_item_weapons --all --apply` | `srd_weapon_catalogue` |
| AC formulas for SRD Unarmored Defense (both editions) and Draconic Resilience (both editions) | 2026-12-18 (U732) | `seed_srd_features --all --apply` | `srd_ac_formulas` |
| Hit die on the twelve SRD classes | 2026-12-18 (U740) | `seed_srd_features --all --apply` | `srd_hit_dice` |
| Walking speed on SRD species | 2026-12-20 (U831) | `seed_srd_features --all --apply` | `srd_species_speeds` |
| Size on SRD species | 2026-12-21 (U846) | `seed_srd_features --all --apply` | `srd_species_sizes` |
| Usual height and weight on species | 2026-12-31 ([#2415](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/2415)) | `seed_srd_features --all --apply` | `srd_species_appearance` |
| Weapon mastery choices on SRD Weapon Mastery features | 2026-12-21 (U857) | `seed_srd_features --all --apply` | `srd_weapon_mastery` |
| Weapon training on SRD multiclass traits (both editions) and 2014 Dwarven Combat Training and High Elf weapon training | 2026-12-24 (U837) | `seed_srd_features --all --apply` | `srd_multiclass_weapon_training` |
| Weapon training on the 2014 SRD class Proficiencies features | 2026-12-24 (U837) | `seed_srd_features --all --apply` | `srd_weapon_training_2014` |
| SRD 5.2.1 spells with their full text and classes | 2026-12-19 (U750) | `seed_srd_spells --all --apply` | `srd_spells` |
| SRD spell grants on species and subclass features (Elf, Gnome and Tiefling lineages, four subclasses) and the four land choices of Circle of the Land Spells | 2026-12-25 (U1552, U1553) | `seed_srd_feature_spells --all --apply` (run after `seed_srd_spells --all --apply`) | `srd_feature_spells` |
| Spellcasting ability and caster type on the SRD Spellcasting and Pact Magic features (both editions) | 2026-12-19 (U751) | `seed_srd_features --all --apply` | `srd_spellcasting` |
| 2024 starting kits; the old kits kept as the inactive "2014 D&D Default" | 2026-12-15 (U366) | `seed_rules_edition_templates --all --apply` | `rules_edition_templates` |
| SRD prices for 10 tools, instruments and gaming sets; the 2014 template keeps only the SRD Acolyte kit | 2026-12-18 (U366) | `fix_srd_prices_and_2014_kits --all --apply` (run after `seed_rules_edition_templates --all --apply`) | `srd_prices_2014_kits` |
| SRD Quarterstaff price (2 SP), 13 missing SRD tools and instruments, and the full Bard and Monk kit choices | 2026-12-22 (U366, U367) | `fix_srd_quarterstaff_and_tools --all --apply` (run after `seed_rules_edition_templates --all --apply`) | `srd_quarterstaff_tools` |
| SRD 5.1 lines on the 2014 Warlock, Ranger, Rogue and Acolyte kits | 2026-12-22 (U366) | `fix_srd_2014_kit_lines --all --apply` (run after `seed_rules_edition_templates --all --apply` and `fix_srd_prices_and_2014_kits --all --apply`) | `srd_2014_kit_lines` |
| Full SRD kit options on the 2014 Fighter, Paladin, Cleric, Sorcerer, Warlock and Rogue; kit B on the 2024 Fighter | 2026-12-23 (U881) | `fix_srd_kit_options --all --apply` (run after `fix_srd_2014_kit_lines --all --apply`) | `srd_kit_options` |
| American spelling ("armor") in the 2014 starting equipment template description | 2026-12-25 (U366) | `fix_american_spelling --all --apply` | `american_spelling_2014_kit` |
| SRD 5.2.1 pack contents; the Bell costs 1 GP | 2026-12-18 (U112) | `fix_srd_pack_contents --all --apply` (run after `rename_seeded_items --apply`) | `srd_pack_contents` |
| Gold instead of the starting kit on the 2024 template | 2026-12-15 (U395) | `seed_gold_options --all --apply` | `gold_options` |
| Idea prompts for personality traits, ideals, bonds and flaws on the 16 default backgrounds | 2026-12-31 ([#2423](https://github.com/bernvaughn/west-marches-game-tracker-app/pull/2423)) | `seed_background_prompts --all --apply` | `background_prompts` |
| Subclass choice on custom classes such as Pugilist | 2026-12-16 (U410) | `seed_subclass_choices --all --apply` (run after `seed_srd_features --all --apply`) | `subclass_choices` |
| General Store departments | 2026-12-15 (U373) | `seed_shop_departments --all --apply` | `shop_departments` |
| SRD Common magic items: Potion of Healing, Potion of Climbing, Bead of Nourishment | 2026-12-24 (U1265) | `seed_srd_common_magic --all --apply` | `srd_common_magic` |
| Club owner (every real club has one) | 2026-12-15 (U375) | `assign_club_owners --owner <email> --apply` | `club_owner` |

Clubs created between 2026-11-24 and 2026-12-05 have weights on only 15 items, so they still need `seed_item_weights`.

## See what each club still needs

Each club can have a record of the catch-up commands it has had. The report lists what is missing:

```bash
DJANGO_DEBUG=1 uv run python manage.py catch_up_report
```

For each club with something missing, it prints the club slug. Under it, it prints each missing item and the exact command to run. `--club <slug>` reports on one club. The report writes nothing, skips demo sandbox clubs and always exits 0. The deploy script prints the report after each successful deploy.

A club is not reported for an entry when it was created on or after the entry's date, when the record has the key, or when the club passes its own check (for example, a club that has an owner).

Each catch-up command records its own writing run. A dry run records nothing.

### Enter the history once with `catch_up_mark`

The record starts empty. For each command you already ran on the server, enter it once with the key from the table. Start with a dry run. It lists the clubs it would mark:

```bash
manage.py catch_up_mark <key> --all
```

Then write the records:

```bash
manage.py catch_up_mark <key> --all --apply
```

Use `--club <slug>` instead of `--all` for one club. `catch_up_mark` marks only clubs that still need the key. It records `source=manual`. It refuses an unknown key and lists the valid ones. Run the report again to check the result.

## Running a command

Locally:

```bash
DJANGO_DEBUG=1 uv run python manage.py <command> --club <club-slug>
```

On the server, use the same wrapper as the other commands in [DEPLOY.md](DEPLOY.md#3-first-deploy-and-first-admin):

```bash
ssh dtm "sudo -u deploy bash -c 'cd /srv/app && set -a && . /etc/downtime.env && set +a && .venv/bin/python manage.py <command> --club <club-slug>'"
```

Every command acts on one club (`--club <slug>`) unless the table says it has `--all`. Run `manage.py <command> --help` for the exact options.

## Dry runs and writes

The commands are not all the same, so check this column before you run one:

| Command | Without a flag | To write |
| --- | --- | --- |
| `seed_item_weights` | Dry run | `--apply` |
| `seed_coin_bags` | Dry run | `--apply` |
| `fix_srd_prices_and_2014_kits` | Dry run | `--apply` |
| `fix_american_spelling` | Dry run | `--apply` |
| `fix_srd_quarterstaff_and_tools` | Dry run | `--apply` |
| `fix_srd_2014_kit_lines` | Dry run | `--apply` |
| `fix_srd_kit_options` | Dry run | `--apply` |
| `fix_srd_pack_contents` | Dry run | `--apply` |
| `seed_rules_edition_templates` | Dry run | `--apply` |
| `seed_item_tags` | Dry run | `--apply` |
| `seed_enchantments` | Dry run | `--apply` |
| `seed_srd_features` | Dry run | `--apply` |
| `seed_srd_spells` | Dry run | `--apply` |
| `seed_srd_feature_spells` | Dry run | `--apply` |
| `seed_item_armor` | Dry run | `--apply` |
| `seed_item_weapons` | Dry run | `--apply` |
| `seed_gold_options` | Dry run | `--apply` |
| `seed_srd_common_magic` | Dry run | `--apply` |
| `seed_background_prompts` | Dry run | `--apply` |
| `seed_subclass_choices` | Dry run | `--apply` |
| `seed_shop_departments` | Dry run | `--apply` |
| `assign_club_owners` | Dry run | `--apply` |
| `convert_seeded_bundles` | Dry run | `--apply` |
| `rename_seeded_items` | Dry run | `--apply` |
| `convert_to_stacked` | **Writes** | Use `--dry-run` to preview |
| `seed_pack_containers` | **Writes** | Use `--dry-run` to preview |
| `seed_starting_equipment` | **Writes** | No preview. See the warning on `--force`. |
| `seed_general_store` | **Writes** | No preview |

The seed and convert commands are safe to run twice, and a second run changes nothing. `convert_to_stacked` refuses an item that is already stacked.

## The commands

### `seed_starting_equipment --club <slug> [--name <name>] [--force]`

Needed for clubs created before 2026-11-20. For the choice groups, clubs created before 2026-11-20 need `--force`.

Creates the "2024 D&D Default" (active) and "2014 D&D Default" (inactive) starting equipment templates, the starting items and the level coins for a club that has none. A plain run leaves an existing template alone and never adds a template to a club that already has "2024 D&D Default"; use `seed_rules_edition_templates` for that. It still configures the packs. `--name` seeds one template.

`--force` upgrades an existing template to the current choice groups. **It replaces admin edits to that template's lines and coins.** Use it only on a template nobody has customised. Run `seed_rules_edition_templates` before any `--force` on a club seeded before 2026-12-15, or `--force` writes 2024 kits over the old kits.

### `seed_rules_edition_templates (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-15.

Moves a club seeded the old way to two templates. It renames the old "2024 D&D Default" to "2014 D&D Default" and makes it inactive. It creates a new active "2024 D&D Default" with the SRD 5.2.1 kits, level coins and magic entitlements. It copies unchanged every entry whose class or background has no 2024 kit (for example Pugilist), and the magic item options. It never edits or deletes the old entries. If an admin's own template is active, it stays active and the new 2024 template starts inactive.

A club is skipped, and nothing is written, if the old template description was edited or "2024 D&D Default" does not exist. A later run only adds missing 2024 entries. It never changes which template is active and never overwrites an entry. Safe to run twice. Dry run by default; `--apply` writes.

### `seed_pack_containers --club <slug> [--dry-run]`

Needed for clubs created before 2026-11-20.

Turns the seven standard starting packs into containers with their SRD 5.2.1 contents, so a character can open them. It only configures packs that are already in the club's item catalogue, and skips packs that already have contents.

### `seed_general_store --club <slug>`

Needed for clubs created before 2026-11-20.

Adds the General Store, run by Mabel Packwell, stocked with the basic adventuring gear.

### `seed_item_weights (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-18. Clubs from 2026-11-24 only have 15 weights, so they need it too.

Fills in the SRD weight on seeded items whose weight is blank. It also corrects known stale stacked-item weights (Ball Bearings, Caltrops, Spikes Iron, Crossbow Bolts, Arrows) that were seeded with per-unit weights and weight_units=1. It also corrects Waterskin, Manacles, Pole, Pot Iron, Ram Portable and Bullseye Lantern, and clears the Emblem weight, but only while the row still holds the old seeded value. It never changes a weight that an admin set, other than the listed stale values. `--all` covers every club.

### `fix_srd_prices_and_2014_kits (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-18. Run it after `seed_rules_edition_templates`, because that command makes the 2014 template.

Sets the SRD price on ten items: seven artisan's tools, the Lyre, Dice and Playing Cards. It changes an item only when it still holds the old seeded price. On the "2014 D&D Default" template it removes the lines of the 15 non-SRD background kits (it keeps their coins), but only for a kit that still matches the old seeded lines. It changes the Acolyte incense from 5 to 1, and updates the template description if it is still the old text. It never deletes items, so the old non-SRD items stay in the catalogue. Dry run by default; `--apply` writes. `--all` covers every club.

### `fix_american_spelling (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-25.

Changes the description of the "2014 D&D Default" starting equipment template from "armour" to "armor". It changes the text only when it still equals one of the two old site defaults. A description that the club edited stays, and the command reports it as kept. Dry run by default; `--apply` writes. `--all` covers every club.

### `fix_srd_quarterstaff_and_tools (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-22. Run it after `seed_rules_edition_templates`, because that command makes the 2014 template.

Sets the Quarterstaff price from 2 GP to 2 SP, but only while it still holds the old seeded 200 cp. It creates the 13 SRD tools and instruments that were missing: 7 artisan's tools, 5 instruments and Poisoner's Kit. It appends the new choices to the Bard and Monk entries of "2024 D&D Default" and the Bard entry of "2014 D&D Default" (which also gets the Drum). It does this only when the entry's lines still equal the old seeded lines, and it lists every entry it keeps. The first line stays the default. Dry run by default; `--apply` writes. `--all` covers every club.

### `fix_srd_2014_kit_lines (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-22. Run it after `seed_rules_edition_templates` and `fix_srd_prices_and_2014_kits`. A club that skipped the second command still has Incense 5, so its Acolyte is kept.

Adds the SRD 5.1 lines that the "2014 D&D Default" template missed: a simple weapon choice for the Warlock (Quarterstaff, Mace, Spear, Handaxe, Sickle), a Quiver for the Ranger and the Rogue, and a Pouch for the Acolyte. It does this only when the entry's lines still equal the old seeded lines, and it lists every entry it keeps. Coins do not change. Dry run by default; `--apply` writes. `--all` covers every club.

### `fix_srd_kit_options (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-23. Run it after `fix_srd_2014_kit_lines --all --apply`, because it expects the lines that command adds.

A kit choice option can now hold several lines. This command gives the "2014 D&D Default" Fighter, Paladin, Cleric, Sorcerer, Warlock and Rogue entries the full SRD 5.1 options (for example Leather Armor, Longbow and 20 Arrows as one option, and a Light Crossbow with 20 Bolts). It also gives the "2024 D&D Default" Fighter kit A or kit B, each with its own gold, and moves the entry coins onto the kit lines. It rewrites an entry only when its lines still equal the old seeded lines, and it lists every entry it keeps. Dry run by default; `--apply` writes. `--all` covers every club.

### `fix_srd_pack_contents (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-18. Run it after `rename_seeded_items`, because a club that skipped that command has old item names in its pack slots.

Rebuilds the seven packs with the SRD 5.2.1 contents. It rebuilds a pack only when its slots still equal the old seeded slots. It keeps a pack that a club edited, that has no slots, or that needs an item the club retired or holds as a plain item instead of a stack. It lists every pack it keeps and why. It also sets the Bell price from 1 SP to 1 GP while it still holds the old price. It never deletes items, so the old pack-only items stay in the catalogue. Dry run by default; `--apply` writes. `--all` covers every club.

### `seed_coin_bags (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-10.

Gives existing clubs coin bag items for their starting equipment level rows, converting rows that still hold the old seeded flat coins. Creates the four bag items (value 0, container, coin range) if missing, then sets `coins_cp=0` and the bag on matching level rows. Dry run by default; `--apply` writes. `--all` covers every club. Ledger and inventories are never touched.

### `seed_item_tags (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-11.

Creates the ten SRD item tags (weapon, sword, martial, light, metal, armor, medium, heavy, shield, ammunition) on the club if any are missing, then tags the seeded SRD items by exact name (for example, Longsword gets weapon, martial, sword, metal). Items are tagged only when they have no tags, so an admin's tags are never removed or renamed. Retired items, missing items, and ambiguous names are skipped. Dry run by default; `--apply` writes. `--all` covers every club.

### `seed_enchantments (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-12.

Seeds the owner's example enchantments (the U216 table) and any tags they need, such as `+1`, `mithral`, `flame tongue`, and `cursed`. It matches by lower-case name and never renames or removes an admin's enchantment or tag. Dry run by default; `--apply` writes. Exactly one of `--club` or `--all` is required. Idempotent: a second run creates nothing new.

The U216 table lists `{base} +1` four times (weapon, armor, shield, ammunition), and the same for +2 and +3. Enchantment patterns are unique per club (ignoring case), so the seeder creates **one row per bonus** whose `require_any` is "one of weapon, armor, shield, ammunition". That keeps the eligibility the same as the table. The remaining ten rows are the named enchantments.

Default rarity and flat amount (1 gp = 100 cp) for each seeded row. These are club-editable defaults; the seeder never overwrites an existing row:

| Name pattern | Rarity | Flat amount |
| --- | --- | --- |
| `{base} +1` | uncommon | 400 gp |
| `{base} +2` | rare | 1,500 gp |
| `{base} +3` | very rare | 6,000 gp |
| `Mithral {base}` | uncommon | 500 gp |
| `Adamantine {base}` | uncommon | 500 gp |
| `{base} of Warning` | uncommon | 500 gp |
| `{base} of Wounding` | rare | 2,000 gp |
| `{base} of Vicious` | rare | 2,000 gp |
| `{base} of Giant Slaying` | rare | 2,000 gp |
| `{base} of Dragon Slaying` | rare | 2,000 gp |
| `Flame Tongue {base}` | rare | 2,000 gp |
| `{base} of Resistance` | rare | 2,000 gp |
| `{base} of the Berserker` | rare | 2,000 gp |

### `convert_seeded_bundles --club <slug> [--apply]`

Needed for clubs created before 2026-11-21.

Converts the seeded bundle items (such as Arrows (20) and Crossbow Bolts) to stacked items, with units. Run it once per club after the stacked-ammunition release.

### `rename_seeded_items --club <slug> [--apply]`

Needed for clubs created before 2026-11-22.

Brings the club's seeded item names up to the current seed. It merges duplicates, splits map case and updates the slots in the Diplomat's Pack.

### `convert_to_stacked --club <slug> --item <item> --unit-name <unit> [--factor N] [--dry-run]`

Converts one item to a stacked item. It is not a seed command. Use it for an item the GM wants counted in units, such as sheets, feet or arrows. Owned quantities are multiplied by `--factor` once, shop lines become bundle lines of that size, and junk marks scale. It is all or nothing: if it refuses, it writes nothing.

### `seed_srd_features (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-31.

Adds SRD 5.2.1 features, subclasses and feats. It matches the club's classes, species and backgrounds by name, ignoring case and including archived ones. It adds only what is missing. It never edits an existing entry, with one exception: it changes `class_role` from `any` to `first` on SRD Core Traits. It never creates a class or background. Its one species exception is Goliath: it creates a missing Goliath species (a club that already has one, in any case or archived, keeps it). To drop a species, archive it instead of deleting it, or the next `--apply` brings Goliath back. A renamed option (for example "Fighter" renamed to "Warrior") gets nothing and shows in the "No matching option" list. It also fills blank `effects` on SRD feats, features and options of the same edition, and adds the 2014 "Ability Score Improvement" feat. It never overwrites an effects list a club set. It also fills a blank hit die on classes with an SRD name, in both editions, and never changes a die a club set. It also fills a blank walking speed on species with an SRD name, by the row's edition or the club's, and never changes a speed a club set. It also fills an empty size list on species with an SRD name the same way, and never changes a list a club set. An admin who empties an SRD row's list gets the SRD list back on the next run, as with the number fields. It also fills a blank weapon mastery choice on an unedited SRD feature of the same edition and never changes a choice a club set. Dry run by default; `--apply` writes. Idempotent.

Run `seed_srd_features --all --apply` once after the multiclass traits deploy (U355). It adds the "Multiclass <Class> Traits" features and marks each SRD "Core <Class> Traits" as first class only.

### `seed_srd_spells (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-19.

Adds the 339 spells of the SRD 5.2.1 (edition 2024, marked SRD) with their full text, scaling text and classes. It adds only the spells the club lacks, matched by name in any case, archived ones included. On an SRD spell the club did not edit, it fills blank fields and links classes when the spell has none. It never overwrites a club's value. It skips a spell that the club wrote itself and lists each edited SRD spell it kept. A class the club renamed gets no link and shows in the "No matching class" line. Dry run by default; `--apply` writes. Idempotent.

Run `seed_srd_features --all --apply` as well. It gives the SRD Spellcasting and Pact Magic features their spellcasting ability (U751), so the sheet can work out spell numbers.

### `seed_srd_feature_spells (--club <slug> | --all) [--apply] [--force]`

Needed for clubs created before 2026-12-25. Run `seed_srd_spells --all --apply` first, because a grant needs its spell.

Adds the SRD 5.2.1 spell grants of species and subclass features (edition 2024): the Elf, Gnome and Tiefling lineages and four subclass lists. It also adds the four land choices of Circle of the Land Spells, each with its grants. It adds grants only to a slot that has none. A slot is one feature with no option, or one option. It never changes or removes a grant a club has. A feature, option or spell the club renamed shows in the "No matching" lines and gets nothing. Dry run by default; `--apply` writes.

A club that already has the `srd_feature_spells` catch-up row is skipped, because a re-run would bring back a slot the club emptied. Use `--force` to run it anyway. With `--force` it adds grants only to empty slots.


### `seed_item_armor (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-18.

Fills SRD base AC, Dexterity rule and AC bonus on blank armor and shield items. An item is filled only when its base AC, Dexterity rule and AC bonus are all blank and its name matches an SRD name exactly. Every other matching item is kept. Dry run by default; `--apply` writes.

### `seed_item_weapons (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-24. It also creates the 17 SRD weapons that no starting kit holds.

Fills SRD weapon stats on blank weapon items. An item is filled only when all its weapon fields are blank and its name matches an SRD name exactly. An SRD weapon that no starting kit holds is created when the club has no item of that name. Every other matching item is kept. Dry run by default; `--apply` writes.

### `seed_gold_options (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-15. Run it after `seed_rules_edition_templates --all --apply`, because it skips a club with no "2014 D&D Default" template. A second run refills an amount an admin cleared.

Creates gold options for starting equipment levels on clubs that don't have them. It skips clubs that already have a gold option on their starting equipment level row. Dry run by default; `--apply` writes.


### `seed_background_prompts (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-31.

Fills each blank prompt list on backgrounds that match a default name, ignoring case.
Keeps the club's own text in each list. Safe to run twice.

Dry run by default; `--apply` writes.

### `seed_subclass_choices (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-16. Run it after `seed_srd_features --all --apply`.

Adds the feature "<Class> Subclass" (level 3, subclass choice, one pick, the class's edition) to each class that has no subclass choice. A class with any subclass choice, even a turned-off one, is left alone. A class with an SRD name is left for `seed_srd_features`. Safe to run twice.

Dry run by default; `--apply` writes.

### `seed_srd_common_magic (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-24.

Creates the SRD 5.2.1 Common magic items that the club lacks: Potion of Healing, Potion of Climbing and Bead of Nourishment. A name matches in any case and also matches a retired item. An existing item is never changed. The command adds nothing to a shop and changes no downtime action. Safe to run twice.

Dry run by default; `--apply` writes.

### `seed_shop_departments (--club <slug> | --all) [--apply]`

Needed for clubs created before 2026-12-15.

Adds ten departments to the General Store: ammunition, packs and kits, spellcasting focus, alchemy, lighting, tools, containers, clothing, camp and food, and writing. It creates any missing tag, adds the missing departments at the end of the store's list, and tags the seeded items into them. Run `seed_item_tags` first so the SRD tags and the General Store exist. A club with no General Store is skipped.

- It never moves an item that already has a tag used as a department on any shop in the club.
- It never renames, removes or reorders a department, and never un-retires a tag. It skips a retired tag.
- A shop holds 12 departments at most. The command adds none past that and says which it skipped.
- A re-run adds back a seeded department that an admin removed from the store. Keep the tag as a department, or retire the tag, to stop that.

Dry run by default; `--apply` writes. Idempotent: a second run changes nothing.

### `assign_club_owners --owner <email> [--apply]`

Needed for clubs created before 2026-12-15 that have no owner. The plans migration already sets the owner when a superuser exists, so this is a catch-up.

Lists every club with no owner and, with `--apply`, makes the account with that email the owner. It works site-wide and has no `--club`. It skips demo sandbox clubs and never changes a club that has an owner. It ignores plan limits and never changes a plan. Dry run by default. Safe to run twice: a second run finds no clubs.

## Suggested order for a club that is far behind

1. `seed_starting_equipment --club <slug>` (the template, items and packs)
2. `rename_seeded_items --club <slug>`, then again with `--apply`
3. `convert_seeded_bundles --club <slug>`, then again with `--apply`
4. `seed_general_store --club <slug>`
5. `seed_item_weights --club <slug>`, then again with `--apply`
6. `seed_coin_bags --club <slug>`, then again with `--apply`
7. `seed_item_tags --club <slug>`, then again with `--apply`
8. `seed_enchantments --club <slug>`, then again with `--apply`
9. `seed_rules_edition_templates --club <slug>`, then again with `--apply`
10. `fix_srd_prices_and_2014_kits --club <slug>`, then again with `--apply`
11. `fix_srd_quarterstaff_and_tools --club <slug>`, then again with `--apply`
12. `fix_srd_2014_kit_lines --club <slug>`, then again with `--apply`
13. `fix_srd_kit_options --club <slug>`, then again with `--apply`
14. `fix_american_spelling --club <slug>`, then again with `--apply`
15. `fix_srd_pack_contents --club <slug>`, then again with `--apply`
16. `seed_gold_options --club <slug>`, then again with `--apply`
17. `seed_item_armor --club <slug>`, then again with `--apply`
18. `seed_item_weapons --club <slug>`, then again with `--apply`
19. `seed_srd_common_magic --club <slug>`, then again with `--apply`
20. `seed_srd_features --club <slug>`, then again with `--apply`
21. `seed_subclass_choices --club <slug>`, then again with `--apply`
22. `seed_background_prompts --club <slug>`, then again with `--apply`
23. `seed_srd_spells --club <slug>`, then again with `--apply`
24. `seed_srd_feature_spells --club <slug>`, then again with `--apply`
25. `seed_shop_departments --club <slug>`, then again with `--apply`
26. `assign_club_owners --owner <email>`, then again with `--apply` (site-wide, no `--club`)

Preview each dry run before you apply it.

## Not for existing clubs

- `seed_demo` creates the local demo club with known logins and a known agent token. Never run it on a hosted site.
- The mail and prune commands (`send_queued_email`, `run_mail_jobs`, `prune_email`, `prune_notices`) are operations, not seeding. See [DEPLOY.md](DEPLOY.md#9-sending-email).
