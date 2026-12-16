## Round 12: Starting Equipment Player Stories

Stories for the player experience of starting equipment: automatic grants on character creation, background field, coin animation, and magic item requests.

**U97 Automatic Starting Equipment.** As a player, I want my new character to receive starting equipment and coins automatically based on their class, background, and level, so I don't need to ask an admin for basic gear. *(player_characters, starting_equipment, ledger)*
- Matching uses the character's class-option and background-option FKs against the active template's entries (case-insensitive by club-scoped name).
- Starting coins come from the level coins table per the configured template.
- Magic items come from the Magic items step (U189-U192), not from the old request flow.
- Applying starting equipment returns additive reason codes (`no_template`, `empty_template`, `class_missing`, `class_custom`, `class_no_entry`, `class_level_not_covered`, `background_missing`, `background_custom`, `background_no_entry`). Unmatched or custom values surface as warnings instead of blocking a grant.
- When the active template has choice groups for the character's class/background, the player is sent to the choices page to pick one option per group before the single "Starting equipment" ledger entry is granted. Templates without choice groups grant the default pick immediately.

**U98 Background Choice.** As a player, I want my character's background to be a club-defined option during creation, so my starting equipment includes background-appropriate gear. *(player_characters)*
- The Character model links `background` to a `Background` option (FK, optional) for starting-equipment matching; the free-text `background` CharField remains only as a display fallback.

**U99 Coin Animation.** As a player, I want to see a fun coin animation when I first view my new character, so the starting gold feels rewarding. *(player_characters)*
- The animation is triggered by the `?starting_equipment=1` query param.
- It respects `prefers-reduced-motion` and shows the result straight away when reduced motion is on.

**U100 Request Magic Starting Item.** As a player, I want to request a magic item as starting equipment, so I can start with a special item if my admin allows it. *(player_characters, starting_equipment)*
- Replaced by U190 (pick) and U191 (request a new item).
- A slot picker lists catalogue items of the slot's rarity that are not retired and not flagged `no_starting_equipment`.
- A request needs a name and description (no item FK) and creates a `MagicItemRequest`.
- Goes to the inbox as `magic_item_request`.
- Note: the old picker and `StartingEquipmentRequest` flow are retired.

**U101 Magic Request Status.** As a player, I want to see the status of my magic item request on my character sheet, so I know if it was approved or declined. *(player_characters, starting_equipment)*
- Status moves to the slot: open, waiting on an admin (requested), or picked.
- Shows the decline note after a decline.
- The old `_status_row.html` partial and PENDING/APPROVED/DECLINED statuses from the `StartingEquipmentRequest` flow are retired.

### Technical Decisions (Clarifying Stories)

**D1 Background field on Character.** As a developer, I want the Character model to keep a free-text `background` CharField (max 60, optional) as a display fallback, while starting-equipment matching uses the `background_option` FK to a club-scoped `Background`. *(player_characters)*
- Field: `background = models.CharField(max_length=60, blank=True)`
- Matching for gear grants uses `background_option` against `StartingEquipmentBackgroundEntry.background_option`; the free-text field is no longer used for matching.

**D2 Case-insensitive class matching.** As a developer, I want class matching for starting equipment to be case-insensitive by club-scoped name, so player-entered class names match admin templates reliably. *(starting_equipment, player_characters)*
- Matching uses `class_option` FK to a club-scoped `CharacterClass`; names are unique per club case-insensitively.
- Players can type class names freely; admin templates use canonical names.

**D3 Choice groups in data model.** As a developer, I want the data model to support choice groups (e.g., "Weapon A or Weapon B"), so the 2024 PHB equipment choices can be implemented. *(starting_equipment, items)*
- `StartingEquipmentClassLine` and `StartingEquipmentBackgroundLine` have `is_choice` and `choice_group` fields
- `get_choice_groups()` returns the groups a player must pick from; `apply_starting_equipment(picks=...)` grants one picked option per group.
- The player-facing choice UI is implemented: after character creation, the player picks one option per group on the `starting_equipment:choices` page before gear is granted.

**D4 Level-based coins table.** As a club admin, I want level-based starting coins to follow the 2024 DMG "Starting Equipment at Higher Levels" table, configurable per template, so higher-level characters start with correct wealth. *(starting_equipment)*
- Separate `StartingEquipmentLevelCoins` model with `level` (2-20) and `coins_cp` fields
- Seeded from DMG 2024 table; admins can customise per template
- Applied when character level > 1 during starting equipment grant

**D5 Player shops unchanged.** As anyone, I want player shops (U64/U65) to remain unchanged by starting equipment changes, so the safe player-to-player economy continues to work as before. *(shops, player_characters, starting_equipment)*
- Player shops continue to use fixed base value pricing (S1).
- Starting equipment changes do not affect player shop inventory, pricing, or street placement.
- Player shops remain the safe alternative for player-to-player trading.

