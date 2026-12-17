## Round 43: agents propose starting equipment tables (2026-12-06)

The owner wants MCP proposals for all starting tables: "Allow MCP proposals for all starting tables, so I could propose changes to Barbarian starting equipment, or initial gold by level." This round builds on the magic starting items round (U188) and the coin bag round (U202). It adds a read tool, upsert and remove kinds for class entries and background entries, upsert and remove for level grants and magic entitlement rows, template targeting, and the review page. Built (A42 to A51).

**Rules for every kind in this round**
- Whole-entry replace. One proposal replaces a whole entry, like "replace all" in A36 and A37. The agent sends the full content: class, level range, base coins, and every line for a class entry; background, coins, and every line for a background entry; the band, flat coins, and bag item for a level grant; the band and every rarity count for magic entitlement rows.
- Stale check. At approval, refuse if the entry differs from the snapshot taken at proposal (A17, A18, A39). For a new entry, refuse if one now exists.
- Undo. Undo restores the previous entry, or removes a created one (A13, A18). Refuse with a reason if the entry changed since approval.
- Items by id. Lines reference items by id, like `propose_shop_stock`. A bundle temp id is allowed (A20, A31), so a bundle can propose a new item and use it in a line. Retired items are refused. Quantity is 1 or more.
- Coins in copper. Coin amounts are stored in copper and shown with the unit and conversion (A35): 1 pp = 10 gp = 100 sp = 1000 cp, for example 500 cp is "5 gp".
- Approver and lifecycle. A club admin approves (A25). Idempotency key, pending cap, and audit log work as for other kinds: propose, approve, reject, undo.
- Unknown class or background. Refuse an entry for a class or background the club does not have, or that is archived, with a plain message naming it. The admin adds it first on the Character options page. Creating, renaming, deleting, or activating templates stays admin-only (U102, U108). Adding classes or backgrounds is a later enhancement.

**A42 Read the starting equipment tables.** As a game master's agent, I want to read the starting equipment tables of a template, so I can see an entry before I propose a change. *(agent_access, starting_equipment)*
- `list_starting_equipment(template="")` is read only and club scoped. With no template name, it returns the club's active template.
- It returns the template name and `is_active`.
- It returns the names of all the club's templates.
- It returns class entries: id, class, level range, base coins, and lines (item id, name, quantity, choice group).
- It returns background entries.
- Level grants show flat coins and bag item.
- It returns magic entitlement rows and the club's active class and background names.
- An unknown template name is refused, and the refusal lists the club's template names.

**A43 Propose a class entry.** As a game master's agent, I want to propose a class entry, whole, so I can set Barbarian starting equipment for a level range. *(agent_access, starting_equipment)*
- Fields: class, `min_level` and `max_level` (1 to 20, min <= max), `coins_cp` for base coins, and the full `lines` (item id, quantity, optional `choice_group`; blank means fixed).
- Match an existing entry by class and exact level range, or by `entry_id` from A42 (so the range can change). The proposal replaces the whole entry.
- Overlap with another range of the same class is refused, naming both ranges.
- A choice group needs two or more lines (D3).

**A44 Remove a class entry.** As a game master's agent, I want to remove a class entry, so I can take Barbarian gear out of a level band. *(agent_access, starting_equipment)*
- Identify the entry by `entry_id`. Undo restores the class, range, coins, and lines.

**A45 Propose a background entry.** As a game master's agent, I want to propose a background entry, whole, so I can set a background's starting gear and coins. *(agent_access, starting_equipment)*
- Fields: background, `coins_cp`, and the full `lines` (item id, quantity, optional `choice_group`).
- One entry per background per template. The proposal replaces the whole entry.

**A46 Remove a background entry.** As a game master's agent, I want to remove a background entry, so I can take a background's starting gear out of a template. *(agent_access, starting_equipment)*
- Identify the entry by `entry_id`. Undo restores the background, coins, and lines.

**A47 Propose level grants.** As a game master's agent, I want to propose a level grant, so a level band gives flat coins, a coin bag item, or both. *(agent_access, starting_equipment)*
- Fields: level band, flat `coins_cp`, and an optional coin bag item (U202). The bag item can be new in the bundle, with a coin range (A41).
- Band overlap is refused, naming both bands.
- Remove a level row: `table` is `coins` or `magic`, and the band identifies the row.

**A48 Propose magic item entitlement rows.** As a game master's agent, I want to propose magic entitlement rows for a level band, so a level 12 character gets the magic items the table promises. *(agent_access, starting_equipment)*
- Upsert the full set of rarity counts for a band (U188). Bands: 2 to 4, 5 to 10, 11 to 16, 17 to 20. Level 1 gets none.
- A proposal replaces one band's full rarity list.

**A49 Choose the template.** As a game master's agent, I want to target an inactive template by name, so I can draft changes for next season without touching the live table. *(agent_access, starting_equipment)*
- The optional `template` name defaults to the club's active template. It is resolved at proposal time and stored.
- Out of scope here: create, rename, delete, or activate templates stays admin-only (U102, U108). Adding classes or backgrounds is a later enhancement.

**A50 Review page.** As a club admin, I want to see before and after for a starting equipment proposal, so I can check it before I approve. *(agent_access, starting_equipment)*
- Before and after show as lists through `loot_preview` / `loot_rows` (U110), with choice groups visible and coins formatted.
- When the target is not the active template, the page says: "This is not the active template. It is not live."
- The page also says if the active template changed after the proposal.
- Fixed line: "This change affects future claims only. It never changes a character who already claimed."
- Admin edits (A23) apply.

**A51 Everything the new kinds touch.** As a developer, I want the cascade written down, so the build does not miss a file. *(agent_access, starting_equipment, docs)*
- `describe_mcp` (A30, `tools_describe.py`, `limits.py`).
- Propose tool descriptions, with units: coins in copper.
- Review page labels and help text (`agent_access/field_help.py`, preview templates), and `previews.py`.
- `bundle.py` children: starting entries alongside other children in one bundle.
- `validate` (A24, `tools_validate.py`).
- `demo.py`.
- `docs/DATA_MODEL.md` (starting_equipment section).
- `README.md` (MCP tool list).
- Suggested tool names: `propose_starting_class_entry`, `propose_starting_class_entry_remove`, `propose_starting_background_entry`, `propose_starting_background_entry_remove`, `propose_starting_level_grant`, `propose_starting_magic_entitlement`, `propose_starting_level_remove`. The build may pick other names.

**What this changes**
- **A13 / A18 Undo.** Undo restores the previous entry or removes a created one, with the same stale-entry refusals.
- **A20 Bundles.** Starting entries are bundle children. A bundle can propose a new item (coin bag or gear) and use it in a line in the same bundle.
- **A24 Validate.** `validate` checks starting entries before the admin sees them.
- **A30 `describe_mcp`.** The new tools and their fields appear in the MCP description.
- **U103 / U104 / U105.** Class entries, background entries, and level grants are now also editable by agent, not only by admin on the Character options page.
- **U188 / U202.** Magic entitlement rows and level coin bag grants are now editable by agent.

**Out of scope**
- Creating, renaming, deleting, or activating templates stays admin-only (U102, U108).
- Adding classes or backgrounds is a later enhancement. A missing class or background is refused with a plain message naming it.
- Editing one line of an entry is a later enhancement. The agent sends the whole entry.
- The review page design and screenshots are decided in review.

**Decisions**
- Tool names: `propose_starting_class_entry`, `propose_starting_class_entry_remove`, `propose_starting_background_entry`, `propose_starting_background_entry_remove`, `propose_starting_level_grant`, `propose_starting_level_remove(table="coins"|"magic")`, `propose_starting_magic_entitlement`, `propose_starting_magic_remove`, plus the read tool `list_starting_equipment`.
- Template resolution: the optional `template` name (case-insensitive) defaults to the club's active template. It is resolved at proposal time and stored on the proposal as `template_id`/`template_name`/`active_template_id`. An unknown name is refused, listing the club's templates.
- Level storage: one row per level (2-20) in `StartingEquipmentLevelCoins`. A grant covers whole bands only and never cuts a band; rows group into bands of equal coins and bag.
- Overlap rule: a level-grant or class range that overlaps an existing band of the same class is refused, naming both bands.
- Magic bands: four fixed bands (2-4, 5-10, 11-16, 17-20). A proposal replaces one band's full rarity list. Level 1 gets no magic items.
- Grant needs value: a level grant must send `coins_cp` above 0 or a coin bag item, or both.
- Line limits: at most 50 lines per proposal; a choice group needs two or more lines; quantity is 1 or more; retired items are refused.
- Unknown class or background: refused with a plain message naming it; the admin adds it on the Character options page. Creating, renaming, deleting, or activating templates stays admin-only.
- Bundles: starting entries are bundle children. A bundle can propose a new item (coin bag or gear) and use it in a line in the same bundle; items plus entries are allowed.
- Pending proposals: idempotency key, pending cap, and audit log work as for other kinds — propose, approve, reject, undo.
- Approver: a club admin approves each proposal.
- No migration: existing models carry everything; no schema change.

