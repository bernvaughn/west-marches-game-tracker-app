## Round 13: Starting Equipment Admin/GM Stories

Stories for club admins and game masters to manage starting equipment templates and approve magic item requests.

**U102 Manage Starting Equipment Templates.** As a club admin, I want to create and manage starting equipment templates for my club, so I can customize what gear new characters receive. *(starting_equipment)*
- Admins create, edit, and delete templates for their club.

**U103 Configure Class-Based Equipment.** As a club admin, I want to configure class-based starting equipment (items, coins, choice groups) for each class and level range, so characters get class-appropriate gear. *(starting_equipment, items)*
- One class entry per class and level range; lines list items, quantities, coins, and choice groups. Class matching is case-insensitive (US4).

**U104 Configure Background-Based Equipment.** As a club admin, I want to configure background-based starting equipment, so characters get background-appropriate gear. *(starting_equipment, items)*
- One background entry per club-scoped Background option per template; entries link by FK only (no free-text snapshot).

**U105 Configure Level-Based Coins.** As a club admin, I want to configure level-based starting coins per the 2024 DMG table, so higher-level characters start with appropriate wealth. *(starting_equipment)*
- LevelCoins table per template, levels 2-20, from the 2024 DMG "Starting Equipment at Higher Levels" table.

**U106 Mark Magic Starting Options.** (Retired) As a club admin, I want to mark specific magic items as available for starting equipment requests, so players can request them. *(starting_equipment, items)*
- Retired. The "Not allowed as starting equipment" flag (U193) replaces the marked-options list.
- `MagicItemStartingOption` table stays read-only in the Django admin and is never read by the app; no rows are lost.

**U107 Approve or Decline Magic Requests.** As a club admin, I want to approve or decline magic starting item requests from the inbox, so I control which magic items enter play. *(starting_equipment, accounts, ledger)*
- Rewritten as U192. Club admin only; a GM sees the message but gets no decide button.
- Approve opens the item form pre-filled, rarity locked, grants into the slot in one transaction.
- Decline needs a note and reopens the slot.
- Stale check refuses if the slot is already filled.
- Picks need no approval.
- Legacy `StartingEquipmentRequest` rows still resolve through the old decide views.

**U108 Set Active Template.** As a club admin, I want to set one template as active per club, so there's a single source of truth for starting equipment. *(starting_equipment)*
- Exactly one template per club is active; activating a template clears the active flag on the club's other templates.

**U112 Template Highlights Missing Class/Background Entries.** As a club admin, I want the template detail page to warn which active class and background options in my club lack a template entry, so I can prepare an inactive template before switching. *(starting_equipment)*
- The template detail lists active classes and backgrounds with no entry for this template.
- Archived class/background options are not warned about.
- The warning names the template so an admin can stage gear on an inactive template first.

**U113 Character Sheet Explains Missing Gear.** As a player, I want my character sheet to explain why some starting gear was not granted (custom class/background, no entry for the option, level not covered), so I know what to ask an admin about. *(player_characters, starting_equipment)*
- Creating or claiming starting equipment flashes each applicable reason code as a warning.
- The character sheet lists the missing-gear reasons when any apply; it omits the section when nothing is missing.


### Containers

**U109 Open a pack like a loot box.** As a player, I want to open a container item (such as a Diplomat's Pack) from my inventory and see a random set of items added to my inventory, so packs feel like loot boxes. *(items, player_characters, ledger)*
- Only the owner, a game master, or a club admin can open a container. The container is consumed (quantity −1).
- A container with neither slots nor a coin range cannot be opened.
- The server rolls the container's slots (if any): each slot has a chance (1–100%), then a weighted "pick one" from its options, then a quantity in the option's range. If the container has a coin range, the server rolls one coin amount (see U198).
- One `opened` ledger entry is written: container −1, each rolled item +qty (merged by item), and an optional coin line when the roll is above 0 cp. A `ContainerOpening` record stores the per-slot result and the rolled `coins_cp` for replay.
- A second open on the same container instance fails (no quantity left). Concurrency is handled by row locking.
- Nested containers are allowed (max depth 3, no cycles). A rolled container lands in inventory unopened.

**U110 Preview container contents with unknowns masked.** As a player, I want to see what might come out of a container before I open or buy it, with surprises shown as `???`, so I can decide whether it's worth it. *(items, shops, quests, starting_equipment)*
- The preview shows one row per slot: fixed items, ranges (1–4), percentage chances, and "One of" tables with weights.
- Slots flagged `unknown` show `???` with no item name, quantity, or options to players. Game masters and club admins see the real contents.
- The preview is used on the item details modal, inventory, shop buy cards, quest rewards, starting equipment, and award forms.
- All player-facing previews go through `loot_preview(viewer_can_see_unknown=False)`. Code never reads slots directly for players.

**U111 Configure container contents (admin).** As a club admin, I want to add, edit, and remove slots and options on an item, so I can model packs, treasure chests, and mystery boxes. *(items)*
- Only club admins can toggle `is_container` and manage slots.
- Form validates: chance 1–100, qty_min ≤ qty_max, weight ≥ 1, at least one slot or a coin range, at least one option per slot, no cycles, max nesting depth 3, no retired items in options. Coin range validation: both ends or neither; max ≥ min; max ≥ 1; step ≥ 1; step only with a range; at least one multiple of step in range.
- Slots are ordered by `position`; options within a slot are weighted.

**U112 Seed 5e packs as containers.** As a club admin, I want a management command to turn existing 5e packs (Diplomat's Pack, Explorer's Pack, etc.) into containers with fixed slots, so characters who already own them can open them. *(items)*
- `manage.py seed_pack_containers --club <slug> [--dry-run]` is idempotent: a second run adds nothing.
- Only configures packs already in the club's catalogue; never creates pack items.
- Reuses content items by case-insensitive name; creates missing ones with 2024 PHB values.
- Skips packs that already have slots (admin edits preserved). Touches only the named club.
- No ledger writes, no inventory changes. `--dry-run` rolls back.
- Every seeded pack passes `validate_container_config`.

**U113 Agent sees container loot with unknowns masked.** As a game master's agent, I want `search_items` to return `is_container` and, for containers, `loot` rows from `loot_preview(..., False)`, so the agent can describe containers without leaking secrets. *(agent_access, items)*
- Container rows include `is_container: true` and `loot` array with masked unknowns (`???`, `unknown: true`, no item id or name).
- Non-container rows have `is_container: false` and no `loot` key.
- Other clubs' containers never appear.

**U114 Report bugs and suggest features.** As a player, I want to report bugs and suggest features for the app itself, so the people who run the app can hear about problems and ideas. *(accounts, site-wide)*
- Any logged-in user can send a bug report or feature request from any page, via a link in the footer.
- The report goes to the site admins, not to the player's club admins. Messages to club admins stay on the Message model.
- The form says plainly that it is for app problems and feature ideas, not for asking club admins for loot, corrections, or rulings.
- Reports are recorded with the page they came from and can be triaged (open, handled, closed) on the site-admin list at /site/feedback/.
- Sending is rate limited per user.

