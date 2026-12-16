## Round 44: item tags and enchantments (2026-12-10)

This round adds user stories for item tags and enchantments. It is docs only: it changes no code, no templates, and no migrations. It builds on the magic starting items round (U188) and the shop stock and rotation rounds.

A club's tags are its own list, seeded with SRD basics. Tags are a general feature, not only for enchanting. Enchantments are club-level definitions applied to non-magic base items. Base plus enchantment plus choice becomes a generated item that behaves like any item. Shops can offer enchantment lines, enchant a player's item, or remove an enchantment. MCP agents can read and propose all of it, but nothing applies until a person approves it.

Rules every story shares
1. A club owns its tags, enchantments, shops, and items. Data in one club is never visible to another.
2. "Admin" means a club admin unless the story says site admin.
3. Money amounts are stored in copper.

### Tags

**U204 Club item tags.** As a club admin, I want a list of item tags for my club, seeded with SRD basics, so I can tag items in a way that fits my game. *(items)*
- Each club has its own tag list.
- New clubs are seeded with SRD basics: weapon, sword, martial, light, metal, armor, medium, heavy, shield, ammunition.
- An admin can add, rename, and retire tags.
- Tag names are unique within a club, case-insensitive.
- A tag belongs to one club; clubs never share tags.

**U205 Tag an item.** As a player or game master, I want to add tags to an item on the item form, so the item is easier to find and rules can key off its tags. *(items)*
- An item can have any number of tags.
- Tags show on the item details page and in the catalogue.
- The catalogue has a tag filter.
- Tags are a general feature, for example "metal" for the Heat Metal spell, not only for enchanting.
- Tags are not tied to enchanting.

Open questions:
- **Retiring a tag in use.** Refuse to retire a tag that is in use, or hide it and keep it on items? Options: refuse; hide.

**U206 Catch up existing clubs with the tags.** As a site admin, I want existing clubs to get the seeded tags, so clubs made before this round are not left out. *(items)*
- Command `seed_item_tags`, dry run by default.
- Use `--apply` to write changes.
- Exactly one of `--club` or `--all` is required.
- Safe to run twice.
- Never removes or renames an admin's tag.

Open questions:
- **Seed SRD items.** Does the command also tag the seeded SRD items by exact name, only when they have no tags yet? Options: yes; no.

### Enchantments and generated items

**U207 Define an enchantment.** As a club admin, I want to define an enchantment at club level, so I can offer it for enchanting and list it in shop lines. *(items)*
- Fields: name pattern with `{base}`, flat amount in copper, rarity, description, traits, GM-only details, tags added, tags removed, "Not allowed as starting equipment", "Cannot be removed", and optional choices such as a resistance type.
- The pattern must contain `{base}` once.
- Examples: "{base} +1", "Flame Tongue {base}", "{base} of Warning".
- A choice shows in the name, for example "Armor of Resistance (Fire)".

**U208 Who can be enchanted.** As a club admin, I want to set conditions on an enchantment by tag, so it only applies to eligible items. *(items)*
- Conditions: must have all of, must have at least one of, must have none of.
- Worked example, Mithral: all of armor and metal; at least one of medium or heavy; none of shield.
- Empty condition lists mean no limit.
- Only non-magic base items can be enchanted. "Non-magic" means the item has no magic rarity (common to legendary) and is not itself a generated item. The everyday price bands and Special are not magic.
- One enchantment per item.

**U209 Price of an enchanted item.** As a club admin, I want the price of an enchanted item to be clear, so players know what they pay. *(items)*
- Price is base value plus the flat amount.
- For stacked items, the flat amount applies per unit, so a bundle's value is base value plus amount times unit count.
- No multipliers; multipliers are a possible later feature.

**U210 Generated items.** As a game master, I want base plus enchantment plus choice to become a normal catalogue item, so it can be bought, sold, and tracked like any item. *(items)*
- The generated item is created the first time it is needed and reused after that.
- It remembers its base item, its enchantment, and its choice.
- Two requests at once give one item (row lock or unique key).

Open questions:
- **Name clash.** If the generated name matches an existing hand-written item, what happens? Options: refuse with a message; reuse the existing item; add a disambiguator.

**U211 Tags of a generated item.** As a club admin, I want a generated item to keep the right tags, so tag-based rules and filters work on it. *(items)*
- A generated item inherits the base item's tags, plus the enchantment's tags added, minus the tags removed.
- Editing the enchantment or the base updates every generated item made from it: name, value, rarity, text, tags, flags.

Open questions:
- **Hand edits.** Can a game master hand-edit a generated item, or are such edits blocked and overwritten on the next update? Options: blocked; overwritten.

**U212 Generated items work like any item.** As a player, I want an enchanted item to behave like any item in my inventory, so nothing special is needed to use it. *(items, player_characters, shops, quests)*
- It works in inventory, shops, stalls, quests as rewards and requirements, weight, junk marks, notes, container slots, awards, and MCP.
- Ammunition stays stacked.
- Weight is the base item's weight per unit.

**U213 Retire a base item or an enchantment.** As a club admin, I want to retire a base item or an enchantment, so neither can be used to make new generated items. *(items)*
- Retiring an enchantment retires its generated items for new use; held ones stay.
- Retiring a base item does the same.
- A retired enchantment cannot be offered in shop lines or picked.

Open questions:
- **Requalify.** When enchantment conditions change, do held generated items that no longer qualify get hidden? Options: no, held items stay; yes, hide them.

**U214 Shops sell pre-enchanted items.** As a club admin, I want to list a generated item as an ordinary shop stock line, so a shop can sell an item that is already enchanted. *(shops, items)*
- An admin picks the base and enchantment on the stock form; the generated item is made if needed.
- Normal pricing, rotations, and copy stock apply.

**U215 Magic starting items with an enchantment.** As a player, I want to fill a magic starting slot with a base plus an enchantment, so I can start with a magic item that fits my character. *(player_characters, starting_equipment, items)*
- A magic slot of rarity R may be filled with a base plus any enchantment of rarity R that is not flagged "Not allowed as starting equipment", on any eligible base.
- The shop need not stock the enchantment.
- The server checks rarity, the flag, and eligibility.
- Slot rarity matches the enchantment's rarity, not the base's; the base is non-magic.
- One ledger entry, as in U190. Extends U190 and U193.

**U216 How the owner's examples are written.** As a club admin, I want the owner's example enchantments written down in a table, so the build has a reference for patterns, tags, conditions, and flags. *(items)*
- The table lists each example with name pattern, tags added or removed, tag conditions, flags, and choice.
- Rarities and flat amounts are the club's to set; the table gives no book prices.
- Spell scrolls are later; a spell has to be picked. Tiered rods and wands are ordinary items.
- Seeding gives each listed enchantment with these conditions.

Owner's examples:
| Example | Name pattern | Tags added | Tags removed | Conditions (all of / one of / none of) | Flags | Choice |
| --- | --- | --- | --- | --- | --- | --- |
| +1 weapon | "{base} +1" | +1 |  | all of weapon |  |  |
| +2 weapon | "{base} +2" | +2 |  | all of weapon |  |  |
| +3 weapon | "{base} +3" | +3 |  | all of weapon |  |  |
| +1 armor | "{base} +1" | +1 |  | all of armor |  |  |
| +2 armor | "{base} +2" | +2 |  | all of armor |  |  |
| +3 armor | "{base} +3" | +3 |  | all of armor |  |  |
| +1 shield | "{base} +1" | +1 |  | all of shield |  |  |
| +2 shield | "{base} +2" | +2 |  | all of shield |  |  |
| +3 shield | "{base} +3" | +3 |  | all of shield |  |  |
| +1 ammunition | "{base} +1" | +1 |  | all of ammunition |  |  |
| +2 ammunition | "{base} +2" | +2 |  | all of ammunition |  |  |
| +3 ammunition | "{base} +3" | +3 |  | all of ammunition |  |  |
| Mithral | "Mithral {base}" | mithral | metal | all of armor, metal; one of medium, heavy; none of shield |  |  |
| Adamantine | "Adamantine {base}" | adamantine | metal | all of armor, metal |  |  |
| Weapon of Warning | "{base} of Warning" | warning |  | all of weapon |  |  |
| Flame Tongue | "Flame Tongue {base}" | flame tongue |  | all of weapon, metal |  |  |
| Sword of Wounding | "{base} of Wounding" | wounding |  | all of weapon |  |  |
| Vicious Weapon | "{base} of Vicious" | vicious |  | all of weapon |  |  |
| Giant Slayer | "{base} of Giant Slaying" | giant slayer |  | all of weapon |  |  |
| Dragon Slayer | "{base} of Dragon Slaying" | dragon slayer |  | all of weapon |  |  |
| Armor of Resistance | "{base} of Resistance" | resistance |  | all of armor |  | resistance type |
| Berserker Axe | "{base} of the Berserker" | cursed |  | all of weapon | Cannot be removed |  |

Open questions:
- **Seed the examples.** Ship these as seeded enchantments for new clubs and in a catch-up command, in a later build story? Options: yes; no.

**U217 Seeded enchantments catch-up.** As a site admin, I want existing clubs to get the owner's example enchantments, so clubs made before this round are not left out. *(items)*
- A catch-up command seeds the owner's example enchantments, dry run by default.
- Use `--apply` to write changes.
- Exactly one of `--club` or `--all` is required.
- Safe to run twice.
- Never removes or renames an admin's enchantment.

**U391 Seeded bonus enchantments are priced for the club's item scale.** As a club admin, I want new clubs to start with +1, +2 and +3 prices that match the other magic items. *(items)*
- `{base} +1` seeds at 400 gp, `{base} +2` at 1,500 gp and `{base} +3` at 6,000 gp.
- The other seeded enchantments keep their prices, including the Berserker at 2,000 gp.
- `seed_enchantments` and new-club seeding never overwrite an existing enchantment, so existing clubs keep their prices. An admin changes them by hand.
- No migration changes club data.

### Enchantment lines, enchanting and removal

**U218 Enchantment lines on a shop.** As a club admin, I want a list of enchantment lines beside the item stock on the shop form, so a shop can offer enchanting. *(shops)*
- A line names an enchantment, a quantity (blank means unlimited), and an optional price override.
- A shop with enchantment lines and no items is an "enchanter"; its street look is unchanged.
- A player enchants at a shop that offers enchanting.

Open questions:
- **Street sign badge.** Does the street show a badge for enchanters? Options: yes; no.

**U219 Price of a line.** As a player, I want to know the price of enchanting before I pay, so I can decide. *(shops)*
- The shop's sell percentage applies to the enchantment price, the flat amount; for ammunition, per unit.
- A line can override the sell percentage.
- Rounding goes up in the shop's favour, as U125.
- Ammunition shows the price per unit.

**U220 Lines follow rotations and copy stock.** As a club admin, I want enchantment lines to follow the same rotations and copy stock as item stock, so I manage them the same way. *(shops)*
- Enchantment lines follow rotations (Round 39).
- Enchantment lines support copy stock.
- Sold-out lines follow U187 rules extended.

Open questions:
- **Ribbon counts.** Does the sold-out ribbon count item and enchantment lines together? Options: yes; no.

**U221 Enchant an item I own.** As a player, I want to enchant an item I own, instantly on payment, so I can upgrade my gear in one transaction. *(shops, player_characters)*
- I pick a line, then an eligible owned item, and a quantity for ammunition.
- One transaction: the base item leaves, coins are paid, the enchanted item arrives, and the line's quantity goes down.
- I pay only the added amount, the flat amount per unit for ammunition.
- Row locks on character, line, and inventory row.
- A stale line says "Already sold".
- I pick the choice in the same step.
- The confirm modal shows the item, the result name, the price, and the coins left.

**U222 Which owned items are offered.** As a player, I want to see only the items I can enchant, so the picker is not confusing. *(shops, player_characters)*
- Items are offered when eligible by the line's conditions, non-magic, not already enchanted, and not retired.
- Enchanting takes units from a stack; the junk mark is cut to the units left, like U45. Set-aside units are offered last.
- Item notes move to the new item.
- A player stall listing is cut to units left.
- A quest-needed item shows "Needed for" on the picker row and warns in the confirm modal; it never blocks.

**U223 Remove an enchantment.** As a player, I want to remove an enchantment at a shop that offers enchanting, so my item becomes its base item again. *(shops, player_characters)*
- Any shop with at least one enchantment line can remove an enchantment.
- The item turns back into its base item.
- The player is credited the shop's buy percentage of the enchantment's value, flat amount per unit for ammunition, rounded down.
- "Cannot be removed" is refused with a message.
- Only generated items can be stripped; hand-written magic items have no base and are refused with the reason.
- No upgrade-in-place: an upgrade is remove, then enchant.
- Removal does not change a line's quantity.

**U224 Dead, archived and locked characters.** As a player, I want dead and archived characters to be excluded and locked inventories to block enchanting, so nothing happens to a character that cannot act. *(shops, player_characters)*
- Dead characters cannot enchant or remove, as with buying (U140).
- Archived characters are not selectable.
- The inventory lock (U195) blocks both enchanting and removal. The player sees the message "{name} cannot trade yet. Claim your starting equipment first." with a link to the claim step.
- The server checks in the services, not only in the views.
- GM and admin adjustments still work.
- One ledger entry per action with the lines: base out, new item in, coins. New `Kind` values: `enchanted`, `disenchanted`, shown on the sheet history in plain words.

### MCP

Built (A52 to A58).

**A52 Read tags and enchantments.** As a game master's agent, I want to read tags and enchantments, so I can build correct proposals. *(agent_access)*
- `list_item_tags` and `list_enchantments` are read only and club scoped.
- `search_items` and `get_item` return tags, base, enchantment, and choice.
- Status: built.

**A53 Propose tags on an item.** As a game master's agent, I want to set tags on an item in a proposal, so items are tagged through MCP. *(agent_access, items)*
- Tags in `propose_item` and `propose_item_update` use existing tag names only.
- Creating tag names stays admin-only.
- Status: built.

Open questions:
- **Agent-created tag names.** Can an agent create a new tag name in a proposal? Options: no, admin-only; yes.

**A54 Propose, change and retire an enchantment.** As a game master's agent, I want to propose, change, and retire an enchantment, so MCP can manage enchantments end to end. *(agent_access, items)*
- Three kinds: create, change, retire.
- Whole fields as U207.
- Stale check, undo, and refusal rules as in other change kinds.
- Status: built.

**A55 Propose an enchanted item.** As a game master's agent, I want to propose an enchanted item, base plus enchantment plus choice, so a GM can award "Longsword +1". *(agent_access, items)*
- Base plus enchantment plus choice, by id or bundle temp id.
- Creates the generated item on approval.
- Allowed as a line in an award (A3).
- Status: built.

**A56 Propose enchantment lines and pre-enchanted stock.** As a game master's agent, I want to propose enchantment lines and pre-enchanted stock lines, so shop stock can include enchanting. *(agent_access, shops)*
- `propose_shop_stock` gets enchantment lines: add, change, remove.
- Stock lines may name a base plus enchantment pair.
- Status: built.

**A57 Bundles.** As a game master's agent, I want temp ids for enchantments and tags, so a bundle can create them and reference them later. *(agent_access)*
- Temp id family `enchantment` and `tag`.
- Apply order: tags, items, enchantments, generated items, shops, stock and lines, rotations.
- Undo in reverse.
- Extends A20 and A31.
- Built without a `tag` family: agents cannot create tags (decision 1).
- Status: built.

**A58 Review, rules and the cascade.** As a club admin, I want to review an enchantment proposal before and after, so I can check it before I approve. *(agent_access, docs)*
- Review page before and after; a club admin approves (A25).
- Idempotency key and pending cap.
- `validate` (A24), `describe_mcp` (A30), `demo.py`, `field_help.py`, `previews.py`, `tools_describe.py`, `limits.py`, the README tool list, and `docs/DATA_MODEL.md` (starting_equipment section and Items section) list the files like A51.
- Player enchanting is not an MCP action; it stays on the site.
- Nothing applies until a person approves it.
- Status: built.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Held items and value stats (U175-U176) | A generated item's value counts like any item. | Decided |
| Junk marks | Junk-marked units can be sold or enchanted; the junk mark is cut to the units left (U222, like U45). | Decided |
| Player stalls and trading | The app has no character-to-character trades; trading means stalls (U64). | Decided |
| Quest-needed warnings and requirements | A quest that asks for "Longsword" does not accept "Longsword +1"; exact item. | Decided; base match is open |
| Dead, archived, and locked | Dead characters cannot buy (U140); archived characters are not selectable; the inventory lock (U195) blocks enchanting and removal. The player sees "{name} cannot trade yet. Claim your starting equipment first." with a link to the claim step. | Decided |
| "Not allowed as starting equipment" | A flag on the item, read by U215; generated items copy it. | Decided |
| Weight per bundle | Weight is per unit and never blocks (U154). | Decided |
| Retiring a base item or an enchantment | Held items stay; retired items are not offered for new use. | Decided |
| Container slots and drops | Generated items use container slots and drops like any item. | Decided |
| Printed cards | Traits and details come from base plus enchantment. | Decided |
| Item notes | Notes move to the new generated item. | Decided |
| Starting equipment templates | Templates may list a generated item. | Decided |

### What this changes

Earlier stories touched: U8 coins; U9 and S1 stock and shop percentages; U45 and U56 junk; U64, U65, U129 stalls; U123-U131 stacked items; U137 quest-needed warning; U140-U142 dead characters; archived characters (Round 19); U154 weight; U96 GM-only details; U91 magic type; U188-U196 magic starting slots; Round 39 rotations; U203 and U154 dry-run catch-up; A20 and A31 bundles; A13, A17, A18, A24, A30 lifecycle.

1. The ledger gains two `Kind` values: `enchanted` and `disenchanted`.
2. The item catalogue gains a tag filter.
3. Shop stock gains enchantment lines beside item stock.

### Out of scope

1. Multipliers on enchantment price; multipliers are a possible later feature.
2. Spell scrolls; a spell has to be picked.
3. Tiered rods and wands as enchantments; they are ordinary items.
4. Upgrade-in-place; an upgrade is remove, then enchant.
5. Character-to-character trades; the app has none.
6. Book prices; rarities and flat amounts are the club's to set.

### Open questions

1. Does the tag catch-up command also tag the seeded SRD items (U206)?
2. Does retiring a tag in use refuse or hide it (U205)?
3. What happens on a name clash with an existing hand-written item (U210)?
4. Can a game master hand-edit a generated item (U211)?
5. Do held generated items get hidden when enchantment conditions change (U213)?
6. Does the street show a badge for enchanters (U218)?
7. Does the sold-out ribbon count item and enchantment lines together (U220)?
8. Can an agent create a new tag name in a proposal (A53)? (Answered: no, see Decisions: MCP enchantments.)
9. Are the owner's examples shipped as seeded enchantments (U216/U217)?
10. Are junk-marked units used first, or does the player pick (U222)?

### Decisions: MCP enchantments (A52 to A58)

1. Agents cannot create tag names. A tag in a proposal must name an existing club tag. An unknown name is refused.
2. Any connection can propose enchantment kinds. A club admin approves them (A25).
3. An update or retire targets `enchantment_id`. An update changes only the keys given. A list field replaces the whole list.
4. A retire is allowed when shops have lines for the enchantment. The lines stay. The review shows how many lines and items it affects.
5. An update saves the enchantment, and the existing signal re-syncs its generated items (U211). The review shows the count.
6. An enchanted item that exists is reused on approval. Undo leaves a reused item alone.
7. A name clash with a hand-written item is refused at validate and at apply.
8. Undo of a pre-enchanted stock line removes the stock line. The generated item stays.
9. An award line takes `base_item_id`, `enchantment_id` and `enchantment_choice`. Eligibility is checked at propose and at confirm.
10. `propose_shop` takes no enchantment lines. An enchanter shop in a bundle is `shops` plus a `stock` child with `shop_ref` and `enchantment_lines`.
11. Enchantment kinds are always on. Enchantment lines follow the `shops` toggle.
12. No MCP tool enchants or strips an item a character holds. A guard test checks this.

### Decisions made without the owner

1. "Non-magic" means the item has no magic rarity (common to legendary) and is not itself a generated item.
2. A generated item is not hand-editable; editing the base or the enchantment overwrites it. (Proposed, owner to confirm; see open question 4.)
3. Removal credit rounds down.
4. Removal does not change a line's quantity.
5. Ledger kinds: `enchanted`, `disenchanted`.
6. Choice name format: "Armor of Resistance (Fire)".
7. Held items stay when a base item or an enchantment is retired.
8. Quests match the exact item; base matches are open.
9. Junk-marked units and stall listings are cut to units left; the junk mark is cut to units left, like U45.
10. Item notes move to the new generated item.
11. Agents cannot create tag names; creating tags stays admin-only. (Proposed, owner to confirm; see open question 8.)
12. Dead characters cannot enchant or remove.
13. Any shop with at least one enchantment line can remove an enchantment.
14. Seeded enchantments: yes, proposed, for new clubs and a catch-up command in a later build story. (Proposed, owner to confirm; see open question 9.)

