## Round 41: magic starting items, the exclude flag, and the inventory lock (2026-12-06)

The 2024 DMG "Starting Equipment at Higher Levels" table gives magic items by level, but the app grants none of them - only coins and regular gear. This round adds stories for magic starting items: an entitlement table per template, a "Magic items" step with slots, picking or requesting items, an exclude flag on items, claim tracking, and an inventory lock that lasts until both claims are done. Coins stay out of scope. The coin bag stories own them.

**U188 Magic item entitlement table.** As a club admin, I want each starting equipment template to list the magic items a character gets by level, so a level 12 character receives the items the 2024 DMG table promises. *(starting_equipment, items)*
- A template has one entitlement row per level band and rarity, with a count.
- Bands: 2 to 4, 5 to 10, 11 to 16, 17 to 20.
- The seeded table: 2 to 4 gets 1 Common. 5 to 10 gets 1 Common and 1 Uncommon. 11 to 16 gets 2 Common, 3 Uncommon, and 1 Rare. 17 to 20 gets 2 Common, 4 Uncommon, 3 Rare, and 1 Very Rare.
- Level 1 gets none.
- Admins can edit the rows per template.
- The table mirrors the level coins table (D4). It stores counts only. Coins are handled by the coin bag stories (a separate docs task). Do not write coin amounts here.

Open questions:
- **Existing templates.** Do existing templates get the seeded rows from a data migration, or from the `seed_starting_equipment` command? Options: a migration; the seed command; both (migration for existing templates, command for new ones).

**U189 Magic items step and slots.** As a player, I want a "Magic items" step after I claim my regular starting equipment, so I can fill each slot I am entitled to. *(player_characters, starting_equipment)*
- The step appears after the regular claim and any choice groups (D3).
- It has one slot per entitled item, labelled by rarity and position, for example "Uncommon, 1 of 1".
- A slot record stores: character, rarity, position, state (open, picked, or requested), item, and request link.
- Slots are made when the player first opens the step, from the character's level at that time. They stay fixed after that. A later level-up or table edit does not change them.
- Level 1, or no entitlement rows: no slots, and the step is done.
- No active template: see the lock story (U195).

**U190 Pick an existing item.** As a player, I want to pick a catalogue item for a slot, so it is granted at once without waiting for an admin. *(player_characters, starting_equipment, items)*
- The picker lists catalogue items of the slot's rarity only.
- An item is pickable when its rarity matches the slot, it is not retired, it is not hidden if the catalogue has that flag, and it is not flagged "Not allowed as starting equipment" (U193).
- A pick is granted at once with one ledger entry (kind award, note "Magic starting item"). It needs no approval, because the entitlement table is the rule.
- The server checks rarity, flag, that the slot is open, and the per-rarity counts.
- A row lock on the slot means two clicks at once still give one item.
- The granted item shows in the character sheet history.
- "Magic item" means the rarity band, not `magic_type` (U185 uses `magic_type`). A magic-rarity item with no type is still pickable.

Open questions:
- **Pickable rule.** Is "magic item" the rarity band or `magic_type`? Options: the rarity band (this story's choice); `magic_type`.

**U191 Request a new item.** As a player, I want to request a new magic item for a slot, so I can have an item that is not in the catalogue. *(player_characters, starting_equipment, accounts)*
- The request carries a name and a description, with the same text limits as `propose_item`. It has no item foreign key.
- It goes to the admins' and game masters' inbox.
- The slot shows "waiting on an admin".
- One pending request per slot.
- A pending request counts as done for the lock (U195).

**U192 Admin decision on a magic item request.** As a club admin or game master, I want to decide a magic item request, so the slot is filled or reopened. *(player_characters, starting_equipment, items, accounts, ledger)*
- To approve, the admin adds the item to the catalogue at the slot's rarity. The item form opens pre-filled with the name and description, with rarity locked. The item is then granted into the slot in one transaction.
- To decline, the admin writes a required note. The slot opens again and the player sees the note.
- A stale check refuses if the slot is already filled.
- Who decides: admin only or game master too. U107 says admin or GM. Item creation is admin-only per A25.

Open questions:
- **Decider.** May a game master decide, or only a club admin? Options: club admin only (this story's choice, because item creation is admin-only); admin or GM (as U107).

**U193 "Not allowed as starting equipment" flag.** As a club admin, I want every magic item of a rarity to be pickable unless it is flagged, so I do not maintain an allow list. *(items, starting_equipment, agent_access)*
- Each item has a yes/no field "Not allowed as starting equipment", off by default.
- This retires U106 and the `MagicItemStartingOption` list and its admin screens. Existing rows are not lost.
- The flag goes through every place an item is edited or described:
  - `items/models.py` (the field) and its migration
  - `items/forms.py` (the add and edit forms) and `items/admin.py`
  - `items/templates/items/_details_body.html` (item detail) and `items/templates/items/index.html` (catalogue)
  - `items/picker.py` and `items/templates/items/_picker_results.html` (the pick list hides flagged items)
  - `agent_access/change_kinds/item.py` (field list, snapshot, validation, apply)
  - `agent_access/change_kinds/item_create.py` and `agent_access/change_kinds/item_update.py` (labels, field list)
  - `agent_access/previews.py` (preview)
  - `agent_access/change_kinds/bundle.py` (item children go through item creation)
  - `agent_access/mcp/tools_items.py` (`propose_item`, `propose_item_update` parameters and descriptions)
  - `agent_access/mcp/tools_describe.py` and `agent_access/mcp/limits.py` (`describe_mcp`)
  - `agent_access/mcp/tools_lookup.py` (`search_items` and `get_item` return the flag)
  - review page templates `agent_access/templates/agent_access/changes/preview/item.html`, `agent_access/templates/agent_access/items/detail.html` and `agent_access/templates/agent_access/items/list.html` (labels and help text)
  - `agent_access/demo.py`
  - seeding: `starting_equipment/seeding.py`, `items/demo.py`, `accounts` club seeding
  - `docs/DATA_MODEL.md` (starting_equipment section and Items section)
  - `README.md` (demo lines and the starting_equipment table row)
- Other places that name the old list: `starting_equipment/admin.py`, `starting_equipment/forms.py`, `starting_equipment/views/entries.py`, `starting_equipment/demo.py`, `items/services.py`, `items/services_rename/repoint.py`, tests, and USER_STORIES lines about roles. The build changes these too.

Open questions:
- **Retired allow list rows.** What happens to existing `MagicItemStartingOption` rows? Options: (a) keep the table read-only and ignore it; (b) migrate: set the flag on every magic item that is NOT in the old list; (c) migrate: set the flag on nothing; (d) drop the table after a release. A migration of (b) would flag nearly the whole catalogue for clubs that used the list rarely. Nothing is lost either way.

**U194 Claim tracking and existing characters.** As a player, I want my character to track whether magic starting items are done, so I know when my inventory unlocks. *(player_characters, starting_equipment)*
- Each character tracks its magic claim state. Regular starting equipment uses `Character.starting_equipment_claimed`. Magic items track the same per slot: open, picked (granted), or requested (waiting on an admin).
- The step is complete when every slot is picked or requested. A pending request counts as done for the lock.
- Every existing character starts as "not claimed". No backfill job is needed.
- Both claims use the character's level at claim time, not at creation.
- Existing characters that already claimed regular gear still need the magic step.
- The dashboard "Claim starting equipment" row and the character sheet button get a magic step row and button.
- An admin can see the state on the character admin.
- Admin "mark starting items done" sets a mark that overrides both claim records. It does not rewrite them. Undo removes the mark. (U196).

**U195 Inventory lock.** As a player, I want my inventory locked until I have claimed my starting equipment and my magic starting items, so a new character cannot trade before it is ready. *(player_characters, starting_equipment, shops, quests, items)*
- The lock runs from creation until both claims are complete: regular starting equipment granted (or nothing to grant) and the magic step done (no slot open).
- It blocks: shop buy, player-shop buy and sell, sell, sell junk, quest turn-in, opening any container (including seeded packs such as Explorer's Pack), and consuming an item (player consume). Admin and GM consume still works.
- Admin and GM adjustments and awards still work. The claim steps still work.
- Nothing to claim: follows `would_grant`. Not locked. Admin can still mark done.
- Existing characters are locked too until they claim or request. Dead or archived reasons win first.
- The player sees a clear message with a link to the claim step.
- Removing an enchantment and enchanting are blocked too. Enchanting is not built yet, so the lock covers them when it lands. The builder of enchanting calls `inventory_lock_reason`.
- "Hand over" has no item meaning today (U16 hands a character to a player). There is no item hand-over. "Give items to another character" does not exist.
- The lock uses a new `inventory_lock_reason(character)`, not `can_act` or `act_block_reason`. Those call `buy_block_reason`, and putting the lock there would block the claim itself. `buy_block_reason` and `sell_block_reason` call `inventory_lock_reason`. Server-side checks live in the services, not only in the views. Opening has no life check today, so it needs a new server check.

Decisions (from the epic defaults):
- Nothing to claim: follows `would_grant`. Not locked. Admin can still mark done.
- Mark done: both claims together, one mark, undo allowed.
- Downtime and map: not blocked. They use the act checks, which are life-only.
- Consume: player consume blocked. Admin and GM consume works.
- GM or admin opening a container: blocked for everyone. The admin marks done or adjusts instead.
- Message: "{name} cannot trade yet. Claim your starting equipment first." The magic step says "Claim your magic starting items first." Both carry a link.

**U196 Admin marks starting items done.** As a club admin, I want to mark a character's starting items as done, so a character who cannot finish claiming is never stuck locked. *(player_characters, starting_equipment)*
- A club admin can mark a character's starting items as done, with who and when recorded.
- One mark covers both claims. It overrides them and does not rewrite them. Undo removes the mark.
- Admin and GM adjustments, awards, and the claim steps still work.
- The character sheet shows an "Inventory locked" notice with a claim link while locked; a club admin sees a "Mark starting items done" button in the notice and in the More dropdown. When marked, the sheet shows a "Starting items marked done by {name} on {date}" line and an admin-only "Undo" button.

Decisions:
- Storage: `starting_items_marked_done_by` and `starting_items_marked_done_at` on `Character`. Both null means no mark.
- Undo: allowed. Undo removes the mark.

**What this changes**
- **U97 Automatic Starting Equipment.** Its line "Approved magic item requests are granted as part of the starting equipment" is out of date. Rewrite it to point at the magic step (U189-U192) instead of the old request flow.
- **U100 Request Magic Starting Item.** Replaced by U190 and U191. The old allow-list picker is retired.
- **U101 Magic Request Status.** Rewritten. Status moves to the slot: open, waiting on an admin, or picked, plus the decline note.
- **U106 Mark Magic Starting Options.** Retired. The "Not allowed as starting equipment" flag (U193) replaces the marked-options list.
- **U107 Approve or Decline Magic Requests.** Rewritten. The admin decision becomes U192. It no longer approves a pick, because picks need no approval.
- **U105 Configure Level-Based Coins** and **D4 Level-based coins table.** Kept. Coins are untouched; the coin bag stories own them.
- **D3 Choice groups in data model.** Kept. The magic step comes after the choice groups.

