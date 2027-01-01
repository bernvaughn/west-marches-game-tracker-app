# Data model outline (draft)

A plain-language outline of the records each app keeps and how they connect, built from the stories in `docs/stories/`. Names are tentative. No code is implied.

## How the pieces connect

```mermaid
erDiagram
    CLUB ||--o{ MEMBERSHIP : has
    USER ||--o{ MEMBERSHIP : joins
    CLUB ||--o{ ITEM : catalogues
    MEMBERSHIP ||--o{ CHARACTER : owns
    CHARACTER ||--o{ INVENTORY_ENTRY : carries
    ITEM ||--o{ INVENTORY_ENTRY : "held as"
    CHARACTER ||--o{ LEDGER_ENTRY : "has history"
    LEDGER_ENTRY ||--|{ LEDGER_LINE : contains
    ITEM ||--o{ LEDGER_LINE : "appears in"
    SHOP ||--o{ SHOP_STOCK : stocks
    ITEM ||--o{ SHOP_STOCK : "stocked as"
    ROTATION }o--o{ SHOP : opens
    QUEST ||--o{ QUEST_REQUIREMENT : requires
    QUEST ||--o{ QUEST_REWARD : gives
    QUEST ||--o{ QUEST_COMPLETION : "completed as"
    CHARACTER ||--o{ QUEST_COMPLETION : completes
    HEX_MAP ||--o{ TILE : contains
    TILE ||--o{ LOCATION : holds
    LOCATION ||--o{ ENCOUNTER : "happens at"
    CLUB ||--o{ XP_LEVEL : sets
    CHARACTER ||--o{ MAP_REQUEST : asks
    CHARACTER ||--o{ DOWNTIME_POINT_ENTRY : holds
    CLUB ||--o{ DOWNTIME_ACTION : offers
    DOWNTIME_ACTION ||--o{ DOWNTIME_ENTRY : "rewards with"
    DOWNTIME_ENTRY ||--o{ DOWNTIME_ENTRY_ITEM : gives
    CHARACTER ||--o{ DOWNTIME_RESULT : gets
    DOWNTIME_ACTION ||--o{ ADVENTURE_PROMPT : has
    ADVENTURE_PROMPT ||--o{ ADVENTURE_CHOICE : offers
    ADVENTURE_CHOICE |o--o| ADVENTURE_PROMPT : "leads to"
    ADVENTURE_CHOICE |o--o| ADVENTURE_OUTCOME : "ends in"
    DOWNTIME_ACTION ||--o{ ADVENTURE_OUTCOME : owns
    ADVENTURE_OUTCOME |o--o{ DOWNTIME_ENTRY : groups
    DOWNTIME_ACTION ||--o{ ADVENTURE_RUN : tracks
    ADVENTURE_RUN ||--o{ ADVENTURE_RUN_STEP : records
    ADVENTURE_RUN |o--o| DOWNTIME_RESULT : finishes
    CHARACTER }o--o{ DOWNTIME_POINT_REQUEST : "asked for"
    CHARACTER ||--o{ LOCATION_CREDIT : makes
    LOCATION ||--o{ LOCATION_CREDIT : "progress on"
    HEX_MAP ||--o{ TILE_VISIT : records
    CHARACTER ||--o{ TILE_VISIT : makes
    MEMBERSHIP ||--o{ MESSAGE : sends
    CLUB ||--o{ PLAY_SESSION : schedules
    PLAY_SESSION ||--o{ SESSION_RSVP : receives
    CHARACTER ||--o{ SESSION_ATTENDANCE : makes
    PLAY_SESSION ||--o{ SESSION_AWARD : awards
    CHARACTER ||--o{ MESSAGE : "may be about"
    CLUB ||--o{ EMAIL_MESSAGE : "mails"
    USER ||--o{ EMAIL_MESSAGE : receives
    EMAIL_MESSAGE ||--|| EMAIL_PAYLOAD : carries
    MEMBERSHIP ||--o{ EMAIL_PREFERENCE : prefers
    CLUB ||--o| CLUB_MAIL_SETTINGS : configures
    USER ||--o{ ONE_TIME_TOKEN : holds
    CLUB ||--o{ ONE_TIME_TOKEN : "scopes"
    USER ||--o{ NOTICE_SENT : deduplicates
    DO_NOT_EMAIL ||--o{ EMAIL_MESSAGE : suppresses
```

Reading it: a person (user) joins clubs through memberships, and a membership owns characters. Everything else hangs off a club, a character, or the item catalogue.

## Rules that apply everywhere

- **Every record belongs to a club.** Every lookup is limited to the current club, which is what keeps clubs from seeing each other's data (U12).
- **Coins are whole numbers of copper.** They are shown as copper, silver, gold, and platinum, with no platinum under 10,000 gp (U32).
- **The ledger is the history and the source of truth.** A character's inventory and coin total are the sum of their ledger lines. The app may keep running totals for speed, but the ledger wins if they disagree. Ledger entries are never edited or deleted; a mistake is fixed with a new entry.
- **Holds are not a separate record.** The code returns held_coins=0 and held_items={}, so nothing is held; everything owned is available. The lock on selling, transferring, turning in, and consuming still applies (U16).
- **Dates on manual changes default to today** and can be changed (U14).

## What a new club is seeded with

The site admin "new club" form creates a club and seeds it in one transaction.

### Seeded

| Area | Details |
| --- | --- |
| XP table | Default bands from `map/xp.py` (`copy_default_xp_table`). |
| Character options | Default species (12, with Goliath), classes (12), backgrounds (16) from `character_options/defaults.py`, seeded by `seed_default_options` in `character_options/services.py`. Species carry usual height and weight ranges and backgrounds carry idea prompts. `seed_background_prompts --all --apply` brings existing clubs up to date. |
| Club admin | First admin from the form. The app sets a temporary password and `must_change_password`. The temporary password expires after 7 days (`temporary_password_expires_at`). |
| Items | Default item catalogue (190 items) from the starting-equipment data and the General Store gear list. Includes 8 stacked gear items (ammunition and small consumables sold in unit bundles). Item weights from the SRD and gear lists are set on catalogue and General Store items. |
| SRD features | 24 subclasses, 19 feats, and class, species and background features with their effects and numbers, from `seed_srd_features`, with SRD marks on feature options. `seed_srd_features --all --apply` brings existing clubs up to date. |
| SRD spells | The 339 spells of the SRD 5.2.1 (edition 2024, marked SRD) with full text, scaling text and classes, from `seed_srd_spells` in `spells/srd_seed.py` (data in `spells/srd/srd_5_2_1.json`). The SRD Spellcasting and Pact Magic features carry the `spellcasting` effect. Existing clubs get the spells from `seed_srd_spells --club <slug> --apply` and the effect from `seed_srd_features`. |
| SRD spell grants | The SRD 5.2.1 spell grants of species and subclass features (Elf, Gnome and Tiefling lineages, four subclasses, and the four land choices of Circle of the Land Spells) as `FeatureSpell` rows, from `seed_srd_feature_spells` in `spells/srd_seed.py`. A slot with any grant is left as the club has it. Existing clubs get them from `seed_srd_feature_spells --club <slug> --apply`. |
| Starting equipment | Active template named "2024 D&D Default" (and an inactive "2014 D&D Default"). Holds class entries, background entries, and level rows (levels 2-20) that grant a coin bag, 0 flat coins. Each "X or Y" option of the 2024 PHB is a choice group (see below). |
| Starting packs | The seven standard packs (Explorer's, Priest's, Dungeoneer's, Burglar's, Scholar's, Diplomat's, Entertainer's) are containers with their PHB contents as fixed slots. A character can open them. |
| Shops | General Store run by Mabel Packwell (halfling grocer), sells at 100%/buys at 75%, stocks all Adventuring Gear plus ammunition, unlimited quantity, in "Always open" rotation at street position 0. Stacked ammunition is stocked as bundle lines whose bundle size matches the item's unit size. |
| Item tags | 32 tags in all: the ten SRD item tags (weapon, sword, martial, light, metal, armor, medium, heavy, shield, ammunition) and the enchantment tags, with the seeded SRD items tagged (for example Longsword gets weapon, martial, sword, metal). |
| SRD armor | Base AC, Dexterity rule and AC bonus on SRD armor and shields (for example Chain Mail 16, Shield +2), from `seed_srd_armor`. SRD items carry the SRD mark. |
| SRD weapons | Damage dice, damage type and mastery on SRD weapons (for example Longsword 1d8), from `seed_srd_weapons`. |
| Common magic items | The SRD Common magic items in the catalogue (for example Potion of Healing), from `seed_srd_common_magic`. Catalogue only. |
| Session settings | 5 attendance points per session (`NEW_CLUB_AWARD_POINTS`), and 1 point each for the appearance and personality describe bonuses. |
| Starter content | Not part of `seed_new_club`. `seed_starter_content` (`accounts/starter_content.py`) adds example downtime actions, a quest, a map, a rumor and a goal after it, by plan, with a review page. |
| Shop departments | The General Store departments, from `seed_general_store_departments`. |
| Enchantments | 13 example enchantments and their required tags, seeded via `seed_club_enchantments` in `club_seeding.py`. Idempotent; a second run creates nothing new. |

### Not seeded

The demo club gets the same definitions through `seed_demo`. Characters, shops other than the General Store, ledger entries, messages, demo users, play sessions, player-written items, club mail settings, club goals, rumours (starter content aside), loot parcels, invite links, wish lists, level picks, session wrap-ups, reward requests and newsletter issues. The GM creates these. Other (non-ammunition) stacked items are not seeded for a new club either; the GM converts them on the convert page or with `uv run python manage.py convert_to_stacked --club <slug>`.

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
- `seed_enchantments --club <slug> --apply` seeds the example enchantments and any missing tags on an existing club. Dry run without `--apply`; idempotent.

### Choice groups in the default template

- Each "X or Y" in the 2024 PHB is one choice group. All its options are `is_choice=True` lines with the same `choice_group` slug (for example `weapon`, `armor`, `ranged`, `focus`, `pack`, `instrument`).
- The default option ("X") is the first line of the group. It is never also a fixed line.
- All 12 classes have choice groups. The backgrounds Artisan (`tools`), Entertainer (`instrument`) and Soldier (`gaming_set`) have one group each. Other backgrounds have no "or" and get no group.
- One option is one line. Compound options are simplified: "light crossbow + 20 bolts" keeps the crossbow in the group and the ammo is a fixed line. "Any martial/simple weapon" is a short list of named catalogue items.

## By app

### core

- **ClubExport** (club-scoped, `club_path = "club"`): a request for a full export of one club, and the ZIP once built. Club (cascade), requested_by (nullable, set null), status (pending, running, ready, failed, expired), created, started_at, finished_at, expires_at, size_bytes, error (plain text), content (the ZIP, or null). The file lives in the database because a deploy switches the release folder. A partial unique constraint allows one pending or running export per club. The mail job `club_exports` (`mail/hooks_club_export.py`) calls `core.club_export.run_pending`: it builds one pending export, sets `ready` with `expires_at` seven days on, fails a running export older than one hour, and sets every ready export past `expires_at` to `expired` with its content cleared. A ZIP over 50 MB fails. `core.club_export.POLICY` lists every club model: exported (with any left-out fields) or left out whole. A test fails when a club model has no entry. The ZIP holds `manifest.json`, `people.json` (user id to display name) and `data/<app>.<model>.json`. It holds no password, email, token or row of another club.

### accounts

- **User**: a login (email, password, display name, and a flag that the person must choose a new password at next sign-in, and `email_unconfirmed_since`, set while an invite sign-up must confirm its email; NULL means nothing to confirm, U585). Accounts are created by club admins (U20) and passwords reset by them when they administer every club the person belongs to (U21); the app sends no email. One person has one user, even with characters in several clubs. The site admin is a flag on the user. `plan` is free, plus, max or unlimited (default free). Numbers and features live in `config/plans.py`; the rules live in `accounts/plan_limits.py`. `seed_demo` makes the site admin the Unlimited owner of the demo club; `--no-site-admin` leaves it ownerless.
- **Club**: a name. `owner` is the account whose plan sets the club's limits (null means Unlimited; protected from deletion). `archived_at` marks an archived club; `delete_on` is computed as `archived_at` plus 30 days. The migration makes the lowest-pk active superuser the Unlimited owner of every club without a demo sandbox, and does nothing with no superuser. The unit that separates data. See [What a new club is seeded with](#what-a-new-club-is-seeded-with).
- **Club transfer**: an offer to hand a club to another owner. It keeps a name and slug snapshot, from, to and creating user, `expires_at` (7 days after creation), a status (pending, accepted, declined, cancelled, expired) and `decided_at`. The club key is set to null if the club is deleted, so the log survives.
- **Membership**: a user in a club, with two separate yes/no permissions, club admin and game master. Everyone with a membership is also a player and can own characters.
- **Nav pin**: one link a GM or club admin pinned on the club home (U572). Belongs to a membership, names a nav `url_name` (max 100), and has a `position`. Unique on (`membership`, `url_name`); capped at 12 per membership by the views. Pins are per membership, so a GM's pins in one club never show in another, and a pin to a link the person can no longer see stays in the database but is hidden.
- **Club poster settings**: one-to-one with Club (U587). `stats` is a JSON list of the stat keys the invite poster shows, and `tagline` (the club's one line, up to 120 characters), `examples` (JSON: keys `downtime`, `quests`, `shops`; each value is `"auto"`, `"hide"` or a row id) and `updated_at`. No row means the default stats.
- **Whitelist entry**: an email address allowed to join a club (U1). Belongs to one club; the same email can be whitelisted in several.
- **Message**: from a membership to the club's admins, free text, with an optional character it is about (the sender's selected character, U27), and a handled/closed flag set by an admin (U13). A club admin can write one optional reply when marking it handled or closed (`reply`, `replied_by`, `replied_at`); the player gets a notice. Grants made from a message (U30) are ordinary ledger entries, visits, credit, or found marks that point back at the message, so the message can list what was granted from it.
- **Site feedback**: a site-level bug report or feature request from any logged-in user, sent to site admins rather than club admins (U114). Records who sent it, the club they were in when they sent it (if any), bug or feature kind, the free-text body, the page they came from, and an open/handled/closed status. Round 115 adds `dev_link` (a link to the development task), `status_note`, `status_changed_at`, `status_changed_by` (user) and `status_changed_by_token` (site feedback token) for the last change. **Site feedback status change** keeps one row per change: feedback, from and to status, note, link, who (user or token) and when (A97, U710). Its `changed_by_label` reads "agent token <label>" or the user's display name, never an email.

A player's email is shown only to club admins (U17). Email is optional and never carries passwords; it only delivers one-time links.
- **Club** adds `timezone` (IANA string, default from settings).
- **Feature flags**: one per-club on/off toggle for each of the eleven togglable features — shops, quests, downtime, map, sessions, stats, newsletter, pets, graveyard (The Fallen), multiclassing (it owns no page: it only allows adding a new class on level up and on the Classes page, and characters keep the classes they have when it is off), and club goals (goals pages, giving and goal buildings in town). All default on, so existing clubs do not change. Characters, inventory, and the item catalogue are always on and have no toggle. Data for an off feature is kept and restored when the flag is switched back on. Stored as `Club.disabled_features` (JSON list of off feature keys, default `[]`; missing key means on). Registry in `accounts/features.py`. See Round 45 in docs/USER_STORIES.md.
- **Pet sale percentage**: a club setting for the percentage a pet sells for (0–100, default 50). Stored on `Club.pet_sale_percent`. Applied at the moment of sale.
- **Starting level**: a club setting for the level new characters start at (1–20, default 1), plus a switch that requires it. Stored on `Club.starting_level` and `Club.require_starting_level`. Applies only when a character is created; existing characters keep their level.

### items

- **Item**: belongs to a club. **`is_srd`** marks a seeded SRD item; **`srd_edited`** (sticky) is set when a person or agent changes a seeded field of one. Name, description, tags and other details, a value in copper (I1), and an optional emoji symbol shown before the name (U44). Items already held or in the ledger are retired rather than deleted. A "unique" item is just an item a shop stocks one of or a game master gives out once; nothing is tracked individually. New clubs start with the default catalogue (190 items). **`is_container`** (bool, default false) marks an item as openable. **`no_starting_equipment`** (bool, default false, label "Not allowed as starting equipment"); hides the item from the magic starting pick list; set by admin or via MCP item proposals.
- **Coin range fields**: **`coins_min_cp`** (int, nullable), **`coins_max_cp`** (int, nullable), **`coins_round_cp`** (int, nullable) define a coin range for a container item. All amounts are in copper. A container with a coin range rolls one amount when opened. DB CHECK constraints (migration 0012): both ends or neither; `max >= min`; `max >= 1`; `step >= 1`; step only with a range. "At least one multiple of step in range" is enforced by `validate_coin_range`, not by a DB constraint. "Only on a container" is enforced in forms and MCP, not in the DB; toggling `is_container` off clears the range.
- **Leaves-behind fields**: **`leaves_behind`** (FK self, PROTECT, null, blank, `related_name="left_behind_by"`) names the empty item this item leaves behind when consumed (a potion leaves an empty vial); **`leaves_behind_qty`** (positive int, default 1) is how many per consumed unit. CHECK `item_leaves_behind_qty_1_99` (1–99) and CHECK `item_not_leave_itself`. Model `clean()` (via `items/leaves_behind.py`) also refuses a target from another club, a retired target (unless the stored link already is that target), and any loop. One consume runs one hop, so A→B→C is allowed. Generated (enchanted) items inherit both fields from the base. The player Consume action adds the empty item (`qty × units`) in the same ledger entry when the "keep" box is ticked; GM/admin consume is unchanged.
- **Stacked item fields**: **`is_stacked`** (bool, default false) marks an item that is sold in bundles but used one unit at a time; an item is a container or stacked, never both. **`unit_name`** (char, 40, blank) names the unit, such as `sheet`, `ft`, or `arrow`; unit names are never pluralised. **`value_units`** (positive int, default 1) is the number of units that `value_cp` covers (1 for normal items). **`weight_units`** (positive int, default 1) is the number of units that `weight_hundredth_lb` covers (1 for normal items). For stacked items, `weight_hundredth_lb` is the weight of `weight_units` units (e.g., 200 for 2 lb per 1,000 ball bearings). CHECK rules: a stacked item cannot be a container; `value_units` is at least 1; `weight_units` is at least 1; a stacked item must have a non-blank `unit_name`; non-stacked items keep `weight_units = 1`.
- **Armor fields**: **`armor_base_ac`** (small int, null, 1 to 30), **`armor_dex`** (`full`, `max2`, `none` or blank) and **`ac_bonus`** (small int, null, −10 to +10, not 0, for a shield, ring or magic plus). CHECK rules: the Dexterity rule is set exactly when base AC is set. `items/armor.py` holds the shared check (`armor_errors`).
- **Weapon fields**: `weapon_category`, `damage_dice`, `damage_type`, `versatile_dice`, `weapon_properties`, `range_normal_ft`, `range_long_ft` and `mastery`. Weapon stats require a category. Both ranges must be blank or set with the long range at least as large as the normal range. `items/weapons.py` holds validation and display helpers.
- **Container slot**: belongs to a container item. `chance_pct` (1–100), `unknown` (bool, masks the slot as `???` before opening), `position` (order). At least one slot or a coin range is required.
- **Container slot option**: one row per possible outcome in a slot. `item` (FK Item, PROTECT), `qty_min`, `qty_max` (range, min≤max), `weight` (≥1). One option = fixed entry; several = weighted "pick one" table. Roll order: chance check, then weighted pick, then uniform quantity in [min, max].
- **Container opening**: links one `opened` ledger entry to the container item, the character, and a JSON `result` (per-slot outcomes in slot order). Write-once; drives the replay and result page. The opening stores the rolled coins in **`coins_cp`** (int, default 0). Old rows hold 0. The ledger entry may carry one item-less coin line (a `Line` with `item=None`, `quantity=0`, `coins=N`) when `N > 0`. The `result` list stays slot outcomes only.
- **Item tag color** (U361): `ItemTag.color` (char, 10, blank) is a palette key. Blank means the stable default color for the name. A tag belongs to one club, so colors are per club.
- **Enchantment** (U207-U211): belongs to a club; the name pattern is unique per club, ignoring case. **`name_pattern`** (char, 200) names the generated item and must contain `{base}` exactly once. **`flat_cp`** (positive int, default 0) is the flat price added per unit of the base (U209). **`rarity`** (char, magic bands only, blank) is the generated item's rarity; blank means no rarity. **`description`**, **`gm_details`** (text, blank) are appended after the base's text. **`no_starting_equipment`** and **`cannot_be_removed`** (bools, default false); `cannot_be_removed` has no Item column — callers read `item.enchantment.cannot_be_removed`. **`choice_label`** (char, 100, blank, required when choices exist) and **`choices`** (JSON list of unique non-blank strings, default `[]`); a choice shows in the name as " (Choice)". **`retired`** (bool, default false) stops new use (U213); held generated items stay. Tag sets, all M2M to the club's `ItemTag`: **`tags_added`**, **`tags_removed`**, and the eligibility conditions **`require_all`**, **`require_any`**, **`require_none`** (empty lists mean no limit, U208).
- **Agent proposals** (A52 to A57, built): MCP agents can read tags and enchantments and propose changes through four kinds: `enchantment_create`, `enchantment_update`, `enchantment_retire` and `enchanted_item_create`. `item_create` and `item_update` also take `tags`. Every generated item is made through `items.enchanting`. Agents cannot create tag names. No tool enchants or strips an item a character holds. See Proposed line and Proposed change in the agent_access section.
- **Generated item** (U210-U212): an ordinary `Item` with **`base_item`** (FK self, PROTECT, null), **`enchantment`** (FK Enchantment, PROTECT, null) and **`enchantment_choice`** (char, 200, blank). A generated item is `base_item` set; there is no per-copy inventory, the ledger stays item plus quantity. CHECK `item_base_and_enchantment_together`: base and enchantment are both set or both null. Partial UNIQUE `item_generated_unique` on (base_item, enchantment, enchantment_choice) where base is set, so two requests at once give one row. Generated fields come from `items/enchanting.py`, the single entry point: name from the pattern plus " (Choice)", `value_cp` = base value plus `flat_cp` times `base.value_units`, rarity and flags from the enchantment, text base then enchantment, tags = base tags plus `tags_added` minus `tags_removed`, weight and stacked fields copied from the base. `sync_generated_items` (update on edit) rewrites all generated rows from their parts inside one transaction; held items stay and eligibility is not re-checked. **`sync_warning`** (text, blank) holds a visible warning from the last sync, such as a name clash that forced keeping the old name; it is cleared on the next clean sync.
- **Spell scroll import** (U313): a club admin can import one `Item` per SRD 5.2.1 spell for chosen spell levels (cantrips to 3 preselected), via `items/views/spell_scrolls.py` and `items/spell_scrolls.py`. Each scroll is named "Spell Scroll: <spell>", described by level and school only, is magic type scroll, is rarity and price by level (SRD scribing cost doubled), is "Not allowed as starting equipment", and is tagged "spell scroll", its spell level and its school (tags reused by lower-case name, including retired). Re-running adds only missing scrolls and never overwrites an edited item; added and skipped counts are reported. The SRD 5.2.1 CC-BY-4.0 attribution is a named constant (`SRD_ATTRIBUTION`) and is shown on the import page.

### character_options

- **Species**: a club-scoped species option (name unique per club, case-insensitive). Is-active flag; sort order. `is_srd` and `srd_edited` (as for Subclass).
- **Character class**: a club-scoped class option (name unique per club, case-insensitive). Is-active flag; sort order. `is_srd` and `srd_edited` (as for Subclass).
- **Background**: a club-scoped background option (name unique per club, case-insensitive). Is-active flag; sort order. `is_srd` and `srd_edited` (as for Subclass).
- Each option belongs to one club and has no default text snapshot; starting-equipment entries link to options by FK only (U97, U98, D1, D2, U104).
- **Subclass**: a club-scoped option that extends the same base as the others. It belongs to one character class (name unique per class, case-insensitive; the base per-club constraint is replaced). Description (4000), `is_srd` and `srd_edited` (set once a club changes the seeded name or description of an SRD row; a reseed never clears it). `spell_list_class` is an optional FK to another class of the club (set null on delete); when set, the casting source uses that class's spell list for picks, as an Eldritch Knight uses the Wizard list. Card text: `plain_line` (160), `rule_label` (40) and `good_first_pick` (flag), also on Feat and Feature option.
- **Feat**: a club-scoped option (name unique per club, case-insensitive). Category (origin, general, fighting style, epic boon, other), prerequisite (200), repeatable flag, description (4000), `is_srd` and `srd_edited` (as for Subclass; effects count too). Card text as for Subclass.
- **Option feature** (`OptionFeature`): a feature of a species, class, subclass or background. A check constraint requires exactly one of the four source FKs. It has its own `club` FK. Name (80) is unique per source, case-insensitive. Level 1 to 20, description (4000), sort order, active and SRD flags, and `srd_edited` (set when a club changes a seeded text, level, number or effects field). `grants_skills`, `grants_saves` and `grants_tools` are JSON lists of keys. `choice_kind` (blank, skill, expertise, feat, option, subclass), `choice_count` (0 to 10) and `choice_from` (skill keys or feat categories) describe a choice the player makes. A subclass choice is only on a class feature, and a class has at most one active one. `plain_line` (160) and `recommended_pick` (80, an option name, matched in any case) feed the option cards. The name avoids `Feature`, because `accounts.features` means club feature toggles.
- **Feature option** (`FeatureOption`): one named option (name 80, description 1000) a player can pick when a feature has choice kind option. Name unique per feature, case-insensitive. Card text: `plain_line`, `rule_label`, `good_first_pick`.
- **`OptionFeature.class_role`** (class features only): `any` (default), `first` (only when the class is the first class) or `added` (only when the class was added by multiclassing). `rules.validate_feature` checks it. The data step marks the SRD "Core <Class> Traits" features as `first`.
- **`OptionFeature` number fields** (all optional; blank means the feature behaves as before): `uses_kind` (`fixed`, `proficiency`, `ability` or `table`; `table` reads the first level table column at the class level, 0 to 30 or Unlimited), `uses_count` (1 to 20 when fixed, else 0), `uses_ability` (an ability key when `uses_kind` is `ability`), `recharge` (`short`, `long`, `short_or_long`, `short_one` or `dawn`) and `level_table` (`{}`, or `{"columns": [...], "rows": [{"level": n, "values": [...]}]}` with 1 to 12 columns, 1 to 20 rows, column names up to 30 characters, values up to 20 characters, levels 1 to 20 rising). `rules.feature_field_errors` checks them. `resource` names a class pool (Rage, Sorcery Points and so on, see `rules.RESOURCES`), needs uses and shows in the uses line.
- **Effects** (`effects` JSON list on `Feat`, `OptionFeature` and `FeatureOption`, default empty): at most 8 per item. Each effect has `id`, `target` (ability, ac, ac_base, max_hp, passive_perception, initiative, skill, save), `key`, `amount` (fixed, per_level, per_class_level, proficiency, ability_mod, proficient, expertise, advantage, flat_base), `value` (-20 to 20; advantage takes value 0, is valid on initiative only and adds no number: it marks the roll with advantage), `ability`, `cap` (ability only, 1 to 30) and `condition` (always, armor, no_armor, no_shield, no_armor_no_shield). A `choice` key adds `choose` (`count` 1 to 6, `from`, `same_max`). A feature with a choice kind cannot hold a choice. `character_options/effects.py` owns the vocabulary, `effect_errors`, `normalize` and `describe`; `register_target` adds targets. `Feat.clean`, `FeatureOption.clean` and `rules.validate_feature` check them.
- Fixed values (18 skills with abilities, saves, choice kinds, feat categories, limits) and `validate_feature` live in `character_options/rules.py`. The admin form and the MCP kinds call it.
- SRD data shape: frozen dataclasses and `iter_srd_modules()` in `character_options/srd/`. A module exposes any of `CLASSES`, `SPECIES`, `BACKGROUNDS`, `FEATS`. A shape test checks every module.
- A recorded pick or pick history blocks deleting an option, subclass, feat, feature or choice option (`services.pick_usage`, `delete_blockers`). Archive it instead. Features with no picks delete with their source.

### character_ac

- **Worn item**: an owned item the player marked "Apply to AC" as `armor`, `shield` or `bonus`. Unique on character and item. A character has at most one armor and one shield. The mark stays when the item leaves the sheet, but only held items count (`character_ac/worn.py`).
- **Unworn gear dismissal**: a player said "I'm not wearing it" for a held armour or shield item. Unique on character and item. It hides the notice for that item only (`character_ac/unworn.py`).
- **Character AC**: one row for each character with the method, `hand` (default) or `worked`. No row means hand. Links to `accounts.Membership`.
- **AC change**: append-only history (worked, hand, worn, removed) with the item and role. Links to `accounts.Membership`.
- `ac_base` effects (target "AC without armor") have no base of their own. The AC provider reads them with `Context.entries`. The `flat_base` amount takes an integer from 1 to 20 and works only on `ac_base`. It replaces 10 + Dexterity. The sheet picks the highest eligible base and adds any shield bonus.

### character_build

- **Character choice**: one pick of a character for a feature slot. Unique on character, feature and slot. At most one value is set: a skill key, a feat, a feature option or a subclass. A parts-only row has none: it stores parts for a feature with no choice kind, at slot 0. The feature and each picked value are PROTECT. Note (200), chosen by and chosen at. `parts` (JSON, default `{}`) maps an effect id to the keys the player chose. `pre_automation` is True on every pick made before effects switched on, so its effects never add to a hand-entered number.
- **Character choice change**: append-only history of picks (like `CharacterStatusChange`). Action (made, changed, cleared), old and new value as text, note, by and at. Its character and feature FKs are PROTECT.
- **Number adjustment**: one hand-set plus or minus on one sheet number (target and key). Unique on character, target and key. Amount is not 0 (limit 99 either way) and the note is 1 to 200 characters. Links to `accounts.Membership`. **Number adjustment change** is its append-only history (set, changed, cleared) with old and new amount. `character_build/numbers.py` works out each sheet number from its base, the effects and the adjustment. The passive Perception base is computed: 10 plus the worked Perception skill (label "10 + Perception", blank when Wisdom is blank). Data migration `character_build/0004` holds its own frozen copy of the rules it needs and reads only historical models: a stored Perception bonus that the worked value lacks became a passive Perception adjustment with the note "Perception bonus entered by hand" and no `by`, so no displayed number moved.
- **Deferred choice**: a pending slot the player put off (U364). Unique on character, feature and slot. Cascades with the character and feature. Not pick history: `build.py` ignores it, so deferring never changes the build. `record_pick` deletes the slot's row. Subclass and feat slots are pending even when the club has no option yet (U365).
- **Proficiency mark**: a manual skill or saving-throw proficiency, for what the app does not model. Unique on character, kind and key. Level is proficient or expertise. A save is proficient only. Note (200).

### player_characters

- **Character**: belongs to a club and is owned by a membership. Name and an optional level from 1 (U52, not tied to XP). The sheet (U2, U69) adds optional class, species, alignment, pronouns, a description, the six ability scores (1 to 30, blank until the player chooses a score; the modifier is worked out as (score - 10) // 2 and a blank shows a dash with no modifier), armor class (0 to 40), a Perception bonus (may be negative; stored but no number reads it since U713: passive Perception is worked out from the Perception skill), and XP. Handing a character to another player changes the owner (U18).
  - **`died_on`** (date, nullable): the date the character died. If set, the character is dead.
  - **`death_note`** (text, blank): optional note about the death.
  - **`archived_at`** (datetime, nullable): when the character was archived. If set, the character is archived.
  - **`starting_items_marked_done_by`** (Membership FK, nullable): who marked the character's starting items done. **`starting_items_marked_done_at`** (datetime, nullable): when. Both null means no mark. The mark overrides the claims. It does not rewrite them.
  - Dead and archived are independent states; each can be set without the other.
  - Properties: `is_dead` (`died_on` is set), `is_archived` (`archived_at` is set), `is_active` (not archived).
  - Queryset methods: `not_archived()`, `living()` (not dead), `dead()`. Lookups by id still find archived characters.
- **Character added class** (`CharacterAddedClass`): a class a character added after its first class. Fields: `character` (FK, cascade), `character_class` (FK, PROTECT), `levels` (1 to 20), `position`, `added_at`. Unique on character and class. The first class stays on `class_option` and `char_class`; its level is `Character.level` minus the added levels, so the sum always equals the total and no data migration is needed. The first class always keeps 1 level or more.
- **Character level change** (`CharacterLevelChange`, append-only): one row per level or class change. Fields: `character` (FK, PROTECT), `kind` (level up, corrected, edited), the class that gained (FK, set null, plus its name), `total_before`, `total_after`, `classes_before`, `classes_after` (text such as `Fighter 3 / Wizard 2`), `by`, `at`, `note` (200).
  - `Character.class_summary` gives `Fighter 3 / Wizard 2`, and exactly `char_class` for a character with no added class.
  - `player_characters/classes.py` is the only writer of both tables (`level_up`, `set_class_levels`, `record_edit`) and the reader of class rows (`class_rows`, `prefetch_classes`). Writes lock the character and write one history row. The admin inlines are the one exception and skip the history.
- **Inventory entry**: a character, an item, and a quantity. Visible only to the owner, game masters, and club admins (U19).
- **Junk mark**: a character, an item, and a quantity the player set aside to sell (U47). One per character and item. The quantity is capped at the number owned when read, so it needs no cleanup when items leave. It never touches the ledger.

- **Character status change** (append-only): one row per state change on a character. Fields: `character` (FK), `kind` (died, revived, archived, unarchived), `by` (Membership, nullable), `at` (datetime), `note` (text), `date` (date). Uses `AppendOnlyModel` so rows cannot be updated or deleted. Ordered by `-at, -id`. Index on `(character, at)`.
  - The single guard for all state checks is `player_characters/life.py`: `can_buy`, `can_sell`, `can_act`, `buy_block_reason`, `sell_block_reason`, `require_can_buy`, `require_can_sell`, `require_can_act`, plus service functions `mark_dead`, `undo_death`, `archive`, `unarchive` that write one history row each in a transaction. The lock helper is `inventory_lock_reason(character)` (order: archived, dead, lock). It has `inventory_lock_url(character)`, `InventoryLocked(LifeError)` with `.url`, and `require_unlocked`. `buy_block_reason` and `sell_block_reason` call it. `act_block_reason` and `can_act` stay life-only, so claims, map and downtime stay open.
- **Pet**: a character, name, kind, symbol, description, boon text, value in copper, is_active, shown_to_others, status (owned/removed/sold), sale_coins_cp, sale_percent, sale_entry. A character has many pets; at most one active owned pet. Model `pets.Pet`, club-scoped via `character__club`. Pets are now built and fully implemented.
- **Pet history entry**: append-only log of awarded, copied, renamed, edited, activated, deactivated, shown, hidden, reassigned, removed, sold. Stores who, when, old/new values. Model `pets.PetHistory` (append-only), club-scoped via `pet__character__club`.
- **Club goal** (`goals.ClubGoal`): a club-set goal with name, building, `street_position` (shares the street position space), coins and downtime points needed, and status (open, finished, closed). **Goal item need** (`GoalItemNeed`) lists the items it needs, one row per item.
- **Goal gift** (`GoalGift`) and **goal gift item** (`GoalGiftItem`): append-only record of what a character gave. **Goal reward** (`GoalReward`): what a finished goal opened, with exactly one target (shop, quest, downtime action or map location), once per goal. All club-scoped through the goal.

### starting_equipment

- **Template**: belongs to a club, name, is-active flag. One active template per club at a time.
- **Class entry** and **background entry**: link a template to a character class / background option by FK only. Min/max level range; coins granted. The old `char_class` / `background` text columns are gone, so an entry either matches a real club option or it does not exist at all (no free-text snapshot).
- **Choice groups**: a line with `is_choice=True` belongs to a `choice_group`. The player gets one option per group. The default pick is the first line (lowest id) of the group. Lines with `is_choice=False` are always granted.
- **Magic entitlement**: `MagicEntitlement` rows per template: `min_level`, `max_level`, `rarity` (common, uncommon, rare, very rare), `count`. Seeded from `DMG_MAGIC_TABLE` (levels 2-20); migration 0007 seeds existing templates. Level 1 or no rows gives nothing. Counts only, no coins.
- **Magic starting slot**: `MagicStartingSlot` per character: `rarity`, `position` (1-based), `state` (open, picked, requested), nullable `item` FK, nullable `request` FK. Unique per character, rarity, position.
- **Magic item request**: `MagicItemRequest` per slot: `name`, `description`, `magic_type` (optional), `status` (pending, approved, declined), `decided_by`, `decided_at`, `decision_note`, `message` FK (kind `magic_item_request`). No item FK. One pending request per slot.
- **Slot life**: open -> picked / requested; requested -> picked on approve, -> open on decline.
- **`magic_claim_done`** rule: true when slots exist and none is open, or when the table gives nothing at the character's level.
- **`starting_items_done(character)`**: true when an admin marked it done (`starting_items_marked_done_by`/`_at` set), or when the regular claim is done (`starting_equipment_claimed` or `would_grant` is false) and the magic step is done (`magic_claim_done`). A mark overrides both claims.
- **Legacy**: `MagicItemStartingOption` (read-only in admin, unused by app) and `StartingEquipmentRequest` (kept for old pending requests).
- **Claim flow**: applying starting equipment returns an entry plus additive reason codes (`no_template`, `empty_template`, `class_missing`, `class_custom`, `class_no_entry`, `class_level_not_covered`, `background_missing`, `background_custom`, `background_no_entry`). Granting anything marks the character claimed; unmatched or custom values surface as warnings instead of blocking the grant. The claim grants all fixed lines plus one picked option per choice group. After a character is saved, the player is sent to a choices page (`starting_equipment:choices`) to pick one option per group when the template has choice groups for the class/background; templates without choice groups grant the default pick immediately. The claimed flag (`starting_equipment_claimed`) tracks whether the single `Starting equipment` ledger entry has been granted, so reloading cannot grant twice. A player who leaves can finish later from the character sheet via the "Choose starting equipment" link.
- Background entries are unique per template + background option per club.
- **Agent proposals** (Round 43, built): MCP agents can read the tables (`list_starting_equipment`) and propose changes through eight change kinds — `starting_class_entry`, `starting_class_entry_remove`, `starting_background_entry`, `starting_background_entry_remove`, `starting_level_grant`, `starting_level_remove`, `starting_magic_entitlement`, `starting_magic_remove` — via the seven `propose_starting_*` tools plus the read tool. A proposal replaces a whole entry (class, background, level band, or magic band). At approval a stale check refuses if the entry differs from the snapshot taken at proposal; undo restores the previous entry or removes a created one, refused if it changed since approval. The template is resolved at proposal time and stored on the proposal. No migration: existing models carry everything.

### ledger

- **Ledger entry**: a character, a date, a note ("traded to a character", "awarded by a game master"), and who made it (a person or the system). Notes whether it was recorded through an agent batch. Records what kind of event it was: award, purchase, sale, quest turn-in, quest reward, consumed, manual adjustment, or **opened** (container open).
- **Ledger line**: part of an entry. Either an item with a signed quantity, or a signed amount of coins. A purchase is one entry with a coin line and an item line. An `opened` entry has the container at `-1` and each rolled item at `+qty` (merged by item). For a stacked item the quantity counts units.

### shops

- **Shop**: belongs to a club. Name, description, shopkeeper's name and description, a default sell percentage, a default buy percentage (S1), and its look: a preset colour, a symbol, and a preset shopkeeper silhouette (U10, U36). `is_starter` (U1420) marks the General Store that a new club is seeded with; Keep or saving the edit form clears it. Clubs that exist have no mark (no backfill).
- **Shop buy mode and buy list** (U318): `Shop.buy_mode` is `everything` (default), `whitelist` or `stocked`. **Shop buy entry**: a shop, an item of the same club, and an optional buy percentage; unique per shop and item. Kept apart from stock. In Whitelist mode only listed items are bought, at the entry %, else the stock override, else the shop default. Stocked only buys items with a stock row, even sold out. Changing the mode deletes nothing. `shops/buy_rules.py` decides; `sell()` raises `NotBought`.
- **Shop buy tag entry** (U319): a shop, a club item tag, and an optional buy percentage; unique per shop and tag. In Whitelist mode the shop buys every item with the tag, including items tagged later. The % is the item entry %, else the highest matching tag %, else the stock override, else the shop default. A retired tag matches nothing; its entry is kept. Deleting a tag deletes its entries.
- **Shop stock**: a shop, an item, a quantity in stock (empty means unlimited), and optional sell and buy percentage overrides for that item in that shop (U9, S1). **`bundle_units`** (positive int, default 1) is the number of units in one bundle line. Stock lives here and carries over between rotations. Only items with a stock row are purchasable. A shop can still buy items it has no stock row for, using its default buy percentage, and that does not create a stock row. The unique key is now `(shop, item, bundle_units)`, so one shop can stock the same item in several bundle sizes, each with its own stock.
- **Rotation**: a name, an open date, and an optional close date (S2). An empty close date means always open, which is how always-open shops (U5) work. Links to the shops that are open in it; a shop can be in several rotations.
- **Enchantment line** (`ShopEnchantment`): a shop, an enchantment, a quantity (empty means unlimited), and optional sell and buy percentage overrides (U218, U219). Unique per (shop, enchantment). A shop with lines and no stock is an enchanter. Lines follow the shop's rotations and copy stock (U220). Live lines (enchantment not retired) count with stock rows for the street sold-out ribbon (U187).

- **Shop department**: a shop, an item tag from the same club, and a `position` (positive small int, 1 is the highest rank). Unique per shop on both the tag and the position, so a tag appears at most once and each position is taken once. At most 12 departments per shop (`MAX_DEPARTMENTS`). A retired tag stays in the list but is skipped when grouping items onto shelves (U259-U261). Copying stock between shops copies stock and enchantment lines, never departments. New and existing shops start with an empty list (U267).

- **Town**: the street view combines shops, open quests (U241), live downtime actions (U240), the cartographer (U247), the graveyard (U248), and player stalls in one ordered list. Each kind has a `building` field chosen from a shared list of building types (U244, U245). The cartographer and graveyard are fixed entries while their features are on; they cannot be deleted or duplicated. Player stalls stay at the end. Feature toggles (Round 45) hide buildings and filter chips for disabled features. The stored shape is the build story's choice. See Round 46 in docs/USER_STORIES.md.
- **Shelves and departments**: a shop has an ordered list of department tags, stored as **Shop department** rows (see above; U259). An item goes in the highest-ranked department whose tag it has; the rest go in "General", shown last (U260, U261). The view choice (shelves or table) is remembered per device, not stored on the account (U256). See Round 47 in docs/USER_STORIES.md.

There is no separate purchase record. A purchase or sale changes the stock and writes a ledger entry that points at the shop.

### quests

- **Quest**: belongs to a club. Name, description, start date, end date, a limit on total completions in the club, and a limit on completions per character (Q1-Q3). Empty limits mean no limit.
- **Quest requirement**: an item and a quantity a player must turn in. All requirements must be met in one turn-in, and the items are always used up.
- **Quest reward**: an item and quantity, or an amount of coins, and downtime_points (downtime points, default 0). A quest can have several.
- **Quest completion**: a quest, a character, and a date, plus held_downtime_points (downtime points held while downtime is off, default 0; a club admin pays or clears them at switch-on). The limits are counted from these. Completing one writes ledger entries for the turn-in and the reward.

### downtime

- **Downtime point entry**: a character, a change in points (positive or negative), a note, a date, a kind (award, remove, spend, request), who made it, and a free-text source such as "result:12". Append-only. The balance is the sum of the changes and never goes below zero.
- **Downtime action**: belongs to a club. Name, description, a cost in points (at least 1), and a start and end date, with the same live rules as quests.
- **Downtime entry**: one possible reward of an action. A label, a weight (at least 1) that sets its chance, an amount of coins, and an order.
- **Downtime entry item**: an item and a quantity (at least 1) that an entry gives.
- **Downtime result**: a character, the action they spent points on, and the entry that came up.
- **Downtime point request**: a club, the member who asked, the characters, the points (at least 1), a note, a status (pending, approved, declined), and who decided and when.

**Adventure extension (Round 48)**

- `AdventurePrompt` stores the action, text, order, and root flag. Each action has at most one root.
- `AdventureChoice` stores the prompt, label, optional hint, and order. Exactly one of its one-to-one targets, `next_prompt` or `outcome`, is set.
- A choice can require one item, one item tag, or one ability with a minimum score from 1 to 30. The database checks that the fields match the gate kind.
- `AdventureOutcome` belongs to an action. Its weighted rows are `DowntimeEntry` records with an `outcome` link and a `shown` flag that defaults to true. Plain entries have no outcome link.
- `AdventureRun` stores the character, action, current prompt, finished result, and timestamps. Only one run without a result can exist per character and action.
- `AdventureRunStep` stores a unique order within the run, references to the prompt and choice, and snapshots of their text and label.
- `DowntimeResult.path` stores the prompt and choice snapshots as JSON. It defaults to an empty list.
- An adventure allows at most four prompts on a path and six choices per prompt. Each prompt needs an ungated choice, and each path ends in a nonempty outcome table.


### agent_access

- **Agent connection**: a user, a club, an agent label, when it was approved, last used, and revoked. Created when a game master signs in and approves an agent (A1). It holds the sign-in grant the agent uses and can be limited to one club where that person is a game master. A fixed personal token for agent software that cannot sign in is the same record with a hashed secret shown once.
- **Proposed batch**: a club, the connection and user that sent it, a date, a key that prevents duplicates when the same batch is sent twice, a status (pending, confirmed, discarded, reversed), and the source notes if the agent sends them (A3, A4).
- **Proposed line**: a batch, a character, either an item with a quantity or an amount of copper, and a note. It points at a catalogue item or a proposed new item. Applying a confirmed batch writes one ledger entry per line, marked as recorded through an agent (A4). Round 44 adds two nullable columns for an enchanted line (A55): `enchantment` (FK Enchantment, PROTECT) and `enchantment_choice` (char 100, blank), migration `0010_proposedline_enchantment_and_more`. An enchanted line keeps its base in `item`; confirm makes the generated item through `items.enchanting`.
- **Proposed item**: a club, and the details of a new catalogue item waiting for a game master or club admin to approve (A5). It cannot be awarded until approved.
- **Proposed change**: a club, the connection that made it, a kind, a JSON payload, and a status (pending, approved, rejected, reversed). Round 32 adds six fields: `edited_payload` (the admin's edited version), `decision_note` (the admin's reason), `parent` (self-FK to bundle child proposals), `temp_id` (a bundle-local reference id), `revision` (edit counter), and `changed_at` (when the agent last edited it). Token audit log gains actions `edit`, `change`, and `feature_request`. An admin's edits live in `edited_payload`; `effective_payload` returns the edit when present, otherwise the original `payload`, which is never overwritten. A `bundle` change kind groups child proposals (items and one downtime action) linked by temp id; they are approved, rejected or undone together (A20). Round 44 adds four kinds: `enchantment_create`, `enchantment_update`, `enchantment_retire` and `enchanted_item_create`. A new `enchantment` temp id family exists; `enchanted_item_create` joins the `item` family. A bundle's flat keys run in this order: `character_options`, `item_retires`, `item_updates`, `items`, `enchantment_retires`, `enchantment_updates`, `enchantments`, `enchanted_items`, `shops`, `stock`, `rotation`, `action`, `quest`, `starting_entries`. A ref to a later child is refused as a forward ref. Enchantment lines in `shop_stock_update` ref an enchantment by `enchantment_ref`.
- **Site feedback token** (round 115, A95): a site-level token for the development agent. It belongs to no club and is separate from Agent connection. A label, the site admin who created it, a sha256 hash (the secret starts with `wmsf_` and is shown once), a prefix, created, expires (90 days by default, `SITE_FEEDBACK_TOKEN_EXPIRY_DAYS`), last used, and revoked at and by. It is live only while not revoked, not expired, and its creator is an active superuser.
- **Site feedback token audit**: a token, an action (create, call, revoke, expire), the tool name for a call, a user, a time and JSON metadata (A98).
- Reversal writes new ledger entries that undo the batch; it never edits old ones (A6).
- Coming soon: proposed map changes in the same shape (A7).

### map

- **Hex map**: belongs to a club. A name, an archived flag, and no size limit (M1, M2). Safe town sits at position 0,0.
- **Tile**: a map, a position, an optional color, and an optional terrain (M20). Only tiles that have a location or encounter are stored; a tile is also stored when it is the safe town or has a terrain, even with no location. Every other position is drawn blank. A tile's location count is counted from its locations (M3).
- **Location**: a tile, a name, a color, a symbol, player notes, GM notes, and a target level (M3-M5, M11). A tile can have several.
- **XP level**: per club, one row per target level band (CR 1-2 to CR 19-20) with the XP for discovering and for exploring. Filled from the default table and editable by a club admin (M13).
- **Encounter**: a location, a date, and a description of what happened (M6). Can be added during play or later.
- **Location credit**: a location, a kind (discovered or explored), a date, and a list of characters. A location has at most one of each kind. Discovery credit goes to the first group, explored credit to one group that may be different. Later characters are never added automatically; a game master or club admin can add or remove characters to correct it (M14). Credited characters also get a visit to the tile. The map marks unexplored locations among those the viewer can see and shows credited characters to everyone who can see the location (M15). A party is not stored: it is just the list of characters chosen when something is recorded.
- **Request**: a character (or several), what is asked for (tile visit, location discovered, location explored, or location found), a status (requested, approved, declined), and a date. Approving creates the visit or adds the characters to the location's credited group or found marks. Nothing is declined automatically (M12).
- **Found mark**: a location and a character that has found it without XP credit, set by a game master or club admin, or granted from a request (M12, M16). A character has found a location if it is in either credited group or has a found mark.
- **Selected character**: per person and club, the character they act as (U24). Pages that act on a character default to it.
- **Tile visit**: a map, a position, and a character that has been there (M7). It stores the position rather than the tile so empty tiles can be visited too.
- **What each person sees.** Game masters and club admins see everything, including GM notes, and can print either the full map or a players' view for a group of characters they pick (M10). A player sees the tiles visited by the characters they pick, and on those tiles the locations those characters have found, with their player notes and encounters, but never GM notes. A location on those tiles that has discovery credit but that the picked characters have not found shows as an unnamed placeholder; undiscovered locations are not shown (M8, M9, M16). The pick starts as the player's selected character (U24).

### play_sessions

- **SessionSeries**: a recurring series of play sessions (weekly or every two weeks). Belongs to a club; created by a membership (GM). Rule is `weekly` or `every_two_weeks`. Only a grouping so "cancel the rest" works.
- **PlaySession**: a single scheduled play session. Club, title, starts_at (aware UTC), ends_at (nullable), location, notes, recap (shown to players), gm_notes (GM only), cancelled (bool), series (nullable FK to SessionSeries), created/updated. Ordering by starts_at. Index on (club, starts_at). Check constraint: ends_at >= starts_at.
- **PlayerRSVP**: a member's RSVP to a session. It records the answer (yes, maybe or no), who answered, and when. Each session and member pair is unique. The nullable `points_paid_at` marks when the RSVP qualified for points, including awards held while downtime was off.
- **SessionAttendance**: a character's attendance at a session. Session, character, played (bool), confirmed_by (User), confirmed_at. Unique per session and character.
- **AttendanceChange**: append-only history of attendance corrections. Session, character, old_played (nullable), new_played, changed_by (User), changed_at (auto). Extends AppendOnlyModel; update/delete raise error.
- **SessionAward**: downtime points awarded for attending a session. Session, character, points (positive small int), and held_points (nullable positive small int: target points held while downtime is off, paid or cleared by a club admin at switch-on). Unique per session and character. Used to compute difference on corrections.
- **SessionRsvpAward** records paid points and any held points per session and character. When downtime comes back on, a club admin pays or clears the hold. A paid hold goes into the downtime ledger as an RSVP award. A cleared hold leaves a `ClearedHeldPoints` record.
- **SessionSettings** stores per-club settings for play sessions. The relation to Club is one-to-one. New clubs start with 5 attendance points (`award_points`, 0–10). Existing values stay in place. Clubs without a row still default to 0. The RSVP award (`rsvp_points`, 0–10) defaults to 1. Settings also include default_location (200 chars, blank = none; read when a new session form opens or `create_sessions` gets no location), feed_token (64-char, blank until calendar feed creates it). Conditional unique constraint on feed_token where not blank.

All models are club-scoped with `club_path` set and use `ClubScopedManager`. Child tables (RSVP, Attendance, AttendanceChange, Award) use `club_path = "session__club"`.

### rewards

- **RewardRequest**: a player's ask for what a character earned in one session (nullable session means items earned before joining the app). One-to-one with an `accounts.Message` of kind `reward_request`, which holds the plain-text summary and the open, closed status. Records what was asked: loot, coins, XP, downtime points.
- **RewardRequestLine**: one item in a request. A catalogue item or free text, with a quantity.
- **RewardGrant**: what the GM gave for a request. At most one active grant per request; an undo sets `undone_at`. Links the ledger entries and point entries it wrote.
- **RewardMark**: a player's "nothing to record" for one reward (loot, XP or points) of one character in one session.
- **OutsideRewardsDismissal**: a character's owner hid the "items earned before the app" prompt. One per character.
- **SelfXP**: Append-only record of a player's signed XP change. The kind is `added` (linked to the latest played session when available) or `corrected` (no session).

Reward states (Open, Requested, Awarded, Nothing) are not stored. `rewards/states.py` works them out from attendance, wrap-ups, awards, ledger entries, grants, requests and marks. Sessions that start before the `SESSION_REWARDS_START` setting are not tracked. All models are club-scoped.

**Demo:** `rewards/demo.py` `seed(club)` runs last in `seed_demo`. It adds the played session "The Drowned Mill", one open request from Aria Windrunner and one request from Borin Stonefist that the demo GM granted through `grant_request`. Aria's XP stays Open, so her to-do row shows. A second run changes nothing.

### newsletter

- **NewsletterIssue** belongs to a club and a play session. Each session has at most one issue of each kind (pre and post). Status is draft or published. The `selection` JSON stores dropped suggestion keys and custom lines. The nullable `frozen` JSON stores the versioned reader document at publication. Corrections update that document and preserve `published_at`, `published_by` and `emailed_at`. The `emailed_at` timestamp records when publication queued email. The model also records `created` and `updated`.

### mail

- **EmailMessage**: an email queued for delivery. Club (nullable), user (nullable), kind, to_address, subject, status (queued, sending, sent, failed, bounced, complained), provider_id, attempts, last_error, next_attempt_at, created, sent_at. Never stores a body or a link; those live in EmailPayload and are deleted after send or final failure. The `newsletter` kind sends the optional issue email. The `newsletter_reminder` kind prompts GMs and club admins to publish. The `join_confirm` and `join_approved` kinds (U585, U586) are never feature-gated.
- **EmailPayload**: one-to-one with EmailMessage. text, html, reply_to, expires_at. Deleted once the message is sent or failed for good.
- **DoNotEmail**: an address that must never receive email. address (lower case, unique), reason (bounce, complaint, manual), created.
- **OneTimeToken**: a single-use, expiring token. purpose (welcome, password_reset, rsvp, unsubscribe, email_change, join_confirm), user, club (nullable), token_hash (unique, SHA-256), expires_at, used_at, extra (JSON). Only the hash is stored; the raw token is returned once on issue.
- **EmailPreference**: per-membership preference for a kind (reminder, notice, newsletter). Unique per (membership, kind). No row means default (on for reminders, notices, and newsletter).
- **ClubMailSettings**: one-to-one with Club. contact_email (blank), reminder_days (JSON list, default [3]).
- **NoticeSent**: deduplication table for notices (reminders, cancel, change, newsletter_reminder). kind, key (string), user. Unique on (kind, key, user). Key holds ids and start time as text, never a link. The newsletter reminder key is the session ID as text.
- **JobRun**: tracks job executions. name (unique), last_run_at, ok (bool), note. The `newsletter_reminders_since` row stores the release cutoff in `last_run_at`.

### player_items

- **PlayerItem**: a player-written inventory entry. Belongs to a club and a character. Fields: `name` (max 80), `name_key` (lowercased, collapsed spaces, indexed), `quantity` (positive integer, at least 1), `note` (text, blank), `review` (open, left_as_is, resolved), `resolved_by_change` (nullable FK to PlayerItemChange). A character can have at most 50 PlayerItem rows. The `name_key` is computed on save from `name` for grouping and search.
- **PlayerItemChange** (append-only): history of every add, edit, remove, promote, merge, or match. Extends `AppendOnlyModel` so rows cannot be updated or deleted. Fields: `club`, `character`, `kind` (added, edited, removed, promoted, merged, matched), `old_name`, `new_name`, `quantity`, `item` (nullable FK to items.Item), `by` (nullable FK to User), `at`, `note`. Ordered by `-at, -id`.
- **PlayerNotice**: a notice for a membership (player) about item resolution. Fields: `membership` (FK), `club`, `character` (nullable), `kind` (item_promoted, item_merged, item_matched, generic), `text`, `created`, `dismissed_at` (nullable). A notice can be dismissed once; dismissing is idempotent.

All three models are club-scoped via `club_path` and `ClubScopedManager` (or `AppendOnlyManager` for PlayerItemChange).

### achievements

- **CharacterAchievement**: one earned achievement. Club-scoped. Fields: `club`, `character`, `key` (blank for a GM-given one), `title`, `note` (GM-given only), `earned_on` (date), `given_by` (nullable Membership), `backfilled` (filled in silently, no notice), `created`. A unique constraint on (`character`, `key`) applies when `key` is not blank. Index on (`club`, `earned_on`). A rule row is never taken away; only a GM-given row can be removed.
- **AchievementState**: one per character. `known_rules` is a JSON list of the rule keys the character was checked against. A rule key missing from it, or a missing state, makes `sync` store the achievement as backfilled. A new Character gets a state with every current rule key.

Rules live in `achievements/rules/*.py` and register at import time. `achievements.services.sync` runs once per character per transaction, on commit, after a rule trigger record is saved.

## Demo sandboxes

Used only when `DJANGO_DEMO_MODE=1` (app `sandbox`).

- `DemoSandbox`: one row per sandbox club. `slot` is unique and limited to 1..10, so the
  slot column is the hard cap. A row with `claimed_at` empty is a spare.
- `DemoIpClaim`: one row per claim, keyed by a hashed IP. It outlives the sandbox.
- Pool: `demo_prepare` calls `prepare_spare()` until `DEMO_SPARE_SANDBOXES` unclaimed
  rows exist or no slot is free.
- Rename rule: the seed runs under club `demo` and the `*@example.com` logins inside one
  transaction. It then renames at once to club `s<slot>-<token>` and
  `<role>-<token>@sandbox.invalid`. No club `demo` survives. Users have unusable
  passwords and there is no site admin.
- The seeded agent connection gets a random token hash and is revoked.

## Settled since the first draft

1. Memberships are created when an email is whitelisted, so characters can be assigned before first sign-in.
2. Shops can buy items they do not sell, but only items they stock are purchasable.
3. Always-open shops are in a rotation with no close date.
4. Quests have no partial turn-ins.
5. Turned-in quest items are always used up.
6. No individually tracked items; a unique item is a catalogue item with a quantity of 1.
7. Messages are only marked handled or closed.
8. Map visits are per character.
9. The game master's players-only map is for a group of characters they pick.
10. Each location has one credited discovery group (the first) and one credited explored group (may differ); a game master or club admin can correct either, and everyone sees the credited characters. A party is just a list of characters, not a stored record.
11. Players can request visits, discovered, or explored credit, and a game master or club admin grants them.

## Still open

Nothing right now.

## Character stats (U174-U185)

Character stats (U174-U185) read existing data; no new models or stored statistics.

## Decisions: containers

1. Any item can become a container via `is_container`; no separate type.
2. Slot chance is 1–100; quantity is a range with min≤max.
3. Weighted "pick one" via multiple slot options; weight ≥ 1.
4. Unknown slots show `???` to players; GMs/admins see contents via `loot_preview(viewer_can_see_unknown=True)`.
5. Nesting allowed, no cycles, max depth 3 (A in B in C). Opening is one level only.
6. `opened` ledger kind: container −1, rolled items +qty (merged). One entry per open.
7. Opening only from inventory (owner, GM, or club admin). Not from shops.
8. Server-only roll; result stored in `ContainerOpening.result` and ledger lines. No reroll.
9. Player-facing previews always go through `loot_preview()`; never read slots directly.
10. Existing packs migrated by idempotent `seed_pack_containers` command; no ledger rewrite.
11. Agent/MCP output calls `loot_preview(..., viewer_can_see_unknown=False)`. Unknown items never leak.
12. Residual: an unknown slot's content item is a normal catalogue item; its name may appear elsewhere (shops, catalogue) without revealing it is in a box.
13. Default starting equipment seeding configures the seven standard packs as containers on every run (`items/pack_seeding.py`). The `seed_pack_containers` command uses the same service.
14. Coin range: a container may have `coins_min_cp`, `coins_max_cp`, and optional `coins_round_cp` (all in copper). A container with no slots but a coin range is openable.
15. Roll rule: with no step, `randint(min, max)`. With a step, uniform over multiples from the first at or above `min` to the last at or below `max`. A fixed amount without a step draws nothing.
16. Coin line: an `opened` entry gains a coin line (`item=None`, `quantity=0`, `coins=N`) only when the roll is above 0 cp. The `coins_cp` column on `ContainerOpening` stores the amount for replay.
17. Seeding: the demo bag is seeded; four starting equipment coin bag items per club (value 0, container, coin range from `coin_bags.py`). Level rows 2-20 grant a bag, level 1 has none. `--force` resets `coins_cp` and `coin_bag`.

## Decisions: stacked items

1. Pool model: one inventory row per character and stacked item; quantity counts units and combining is automatic (no split or combine button).
2. Bundle size lives on the shop line (`ShopStock.bundle_units`), not on the item, so one shop can stock several bundle sizes with separate stock.
3. Buying uses `bundle_price`: `ceil(value_cp * bundle_units * sell_pct / (100 * value_units))`, integer math, no 1 cp minimum.
4. Selling uses `sale_price`: `floor(value_cp * units * buy_pct / (100 * value_units))`, integer math once from the total units sold, never per unit; a 0 cp sale is refused by slices (the function itself returns 0).
5. Unit names are plural when the count is not one: "bundle of 10 sheets", "40 ft of Rope", "1 sheet of Parchment", "5 sheets of Parchment"; when the item name holds the unit the label leaves it out: "105 Arrows", "bundle of 100".
6. `value_cp` keeps its name: it is the value that `value_units` units cover (1 for normal items).
7. `bundle_price` uses ceil with no 1 cp minimum; `percent_price` for normal items is unchanged and keeps its 1 cp minimum.
8. Non-stacked items keep `bundle_units = 1` on shop lines; a non-stacked item with `bundle_units > 1` is not enforced in the DB (forms/services enforce it).
9. CHECK `bundle_units >= 1` added on ShopStock; unique constraint renamed `unique_shop_item_bundle`.

## Decisions: bundles with shops and stock (A31)

1. A bundle can hold `shop_create` and `shop_stock_update` children alongside `item_create` and `downtime_action_create`.
2. Stock lines reference items by `item_ref` (temp id of an `item_create` child) or `item_id` (catalogue id).
3. A `shop_stock_update` child references its shop by `shop_ref` (temp id of a `shop_create` child) or `shop_id` (existing shop id).
4. Apply order is items, then shops, then stock, then the action. This ensures refs resolve.
5. Temp ids are scoped by family (`item` or `shop`), so an item and a shop can share the same temp id number.
6. Bundle stock children accept only `add` lines. `change` and `remove` stay with `propose_shop_stock`.
7. Refs are type-checked: `item_ref` must point to an `item_create` child, `shop_ref` to a `shop_create` child.
8. A position with both an id and a ref (e.g., `item_id` and `item_ref`) is refused.
9. Plain `propose_shop_stock` is unchanged and rejects `shop_ref`/`item_ref`.
10. Undo order: stock, then shops, then items, then action. Undo refuses if the shop, an item, or a stock line changed or was used since approval.

## Decisions: character build (Round 55)

1. **Multiclass seam.** `character_build.build.class_levels(character)` (built in C2) is the only map from a character to its classes and levels. Today it returns one row from `class_option` and the total level. Nothing else reads `character.class_option` for features, so multiclass adds rows there and nowhere else.
2. **Protect, then archive.** Picks and history keep PROTECT links to features and picked values. A used option, subclass, feat or feature cannot be deleted. It is archived with `is_active`, and its stored picks stay.
3. **Own club link.** `OptionFeature` has its own `club` FK, because one `club_path` cannot cover four source FKs.

## Decisions: ability score methods (Round 122)

- `Character.ability_method` says how the six stored scores were made: `roll`, `array`, `point_buy` or `free`. Blank means entered by hand.
- A blank method keeps a hand base: only picks made after the switch add to it. A set method gives a computed base, and every effect adds. The Numbers panel names the method on the base line.
- `ClubAbilityRules` (one per club, created on first save) holds the four method switches, the point buy budget and the roll formula. Without a row, the defaults apply.
- `AbilityRoll` and `AbilityScoreChange` are append-only, with PROTECT on the character. A roll is kept for good. Undo writes an `undone` row and never touches a roll.
- `NewCharacterRoll` keeps a roll made on the new-character form, before the character exists. A member has one open roll (`character` is null). The character takes it through `claim_new_roll`, which copies it to an `AbilityRoll`. CASCADE is safe because the character keeps its own copy.
- The rules live in `core/dice.py`, `character_build/ability_methods.py` and `character_build/ability_scores.py`.

## Decisions: hit points by level (Round 123)

- `CharacterClass.hit_die` is 6, 8, 10, 12 or blank. A blank die gives no hit points to choose.
- `HitPointLevel` holds the hit points of one class level (`hand`, `fixed`, `rolled` or `set`). It is unique on character, class and class level. Level 1 of the first class has no row. It gives the full die.
- A character with `max_hp` set and no rows has a hand-entered number. Levels after it get rows and add on top.
- `HitPointChange` is append-only, with PROTECT on the character. It keeps every set, clear, removal and hand-number replacement. The hand rows keep the old and new max HP.
- `HitPointRule` (one per club, optional) holds the club rule: `fixed`, `roll` or `both`. Without a row the rule is `both`.
- `character_build/hit_points.py` reads the rows. Class level writers in `player_characters/classes.py` call registered level hooks in the same transaction.

## Decisions: spells (Round 124)

- `spells.Spell` is a club record on the `CharacterOption` base. Only the name and the level (0 to 9) are required. It is unique on club, name in any case, and edition. `is_srd` and `srd_edited` work like the same fields on `Feat`.
- The save ability is `Spell.save_ability`, not `save`, because `save` would hide `Model.save()`.
- `damage_dice` has its own check, `spells.models.damage_dice_error`: 1 to 40 dice of d4 to d20 and a bonus up to 99. `core.dice.parse` caps a roll at 30, so it refuses `8d6`.
- `scaling_table` has the shape and checks of a feature `level_table`. `classes` is a many-to-many to the club's classes. A form calls `clean_classes`, because `clean` cannot see it.
- `FeatureSpell` links a subclass or species feature, or one of its options, to a spell. The grant starts at a class level for subclasses or a character level for species. Species grants are always prepared. Always-prepared grants use no picks. Expanded-list grants add spells the player can pick. The grant protects the spell from deletion.
- `CharacterSpell` is a pick: unique on character, spell and source key. `CharacterSpellChange` is append-only, with PROTECT on the character and SET_NULL on the spell. It keeps the spell name.
- A casting source comes from an effect on target `spellcasting` (key the ability, amount the caster type). A class or subclass feature gives key `class-<class pk>`, a feat `feat-<pk>`, any other source `feature-<pk>`. The first effect for a key wins.
- Spell numbers (`spell_attack`, `spell_dc`, `cantrips_known`, `spells_prepared`) have one key for each source. `spell_slots` has keys `1` to `9` and `pact_slots` has the blank key. An effect with a blank key counts on every key. An adjustment on a per-source key may name any source key.
- Multiclass slots: full levels add, half levels add and halve once (2024 rounds up, 2014 rounds down), third levels add and divide by 3, rounded down. Pact Magic has its own `PACT_SLOTS` table.

## Decisions: spell swaps

- `spells.SpellSwapOffer` is one swap a character earned by gaining a class level. It is unique on character, source key, class level and pool. `state` is `open`, `used` or `skipped`. A closed offer keeps `closed_by`, `closed_at`, `removed_name` and `added_name`.
- `swaps.on_level_change` is the level hook. It runs in the level-up transaction and opens one offer for each class level gained. A correction opens none. It opens an offer for a pool only when the character has a pick in that list.
- `swaps.pools` is the rule table. 2024 third casters get `any`. Pact Magic and other full casters get `cantrip` and `spell`, except Cleric and Druid (`cantrip`) and Wizard (none). Half casters get none. A 2014 class gets `spell` only with a "Spells Known" column. A feat or species source gets none.
- `swaps.swap` locks the character and the offer, and swaps one pick for a spell of the same list. The 24 hour rule does not apply. It writes two `CharacterSpellChange` rows and closes the offer. It changes no count. An Arcane Trickster cannot swap out Mage Hand.
- The owner, a GM or a club admin may swap or skip (`pick_service.may_choose`).

## Decisions: play tracking (Round 125)

- `play_tracker.PlayCopy` is one play copy of a character's sheet. `snapshot` holds the tracker (header, reference numbers and boxes) as it was at start, with `version: 1`. `state` holds HP, temp HP, death saves and the spent count per box key. `character` is PROTECT.
- A delete is soft: `deleted_at` is set, notes and conditions are blanked, and the row stays. The daily cap of five copies counts deleted rows. Use `PlayCopy.objects.live()` to skip them.
- `started_by` and `PlayCopyChange.by` are nullable memberships (PROTECT), because a site admin can view a copy without a membership.
- `play_tracker.PlayCopyChange` is append-only. It keeps `before` and `after` state for each tap, rest and undo. An `undo` row points to the change it takes back through `undoes`. Notes and conditions write no change rows.
- Every state change goes through `play_tracker.services.apply_change` or `undo_last`. Both lock the copy row and refuse a deleted copy or a character that cannot act.
- `play_tracker.tracker.tracker_for` is the one reader for the table sheet and the play copy. Box keys are `hd-d<n>`, `slot-<n>`, `pact`, `feature-<pk>` and `item-<pk>`. `feat-<pk>` is reserved: a chosen feat has no uses today.
- Both models are in the club export.
