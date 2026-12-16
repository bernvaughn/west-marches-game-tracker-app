## Round 42: coin bags, the coin spinner, and coin bag starting equipment (2026-12-06)

A container item can hold an optional coin range: a minimum and a maximum amount of coins. The amounts are stored in copper and entered in pp, gp, sp and cp (1 pp = 10 gp = 100 sp = 1000 cp). Opening the container rolls one amount in that range. A container with a coin range is a coin bag. It may have no item slots. It may hold slots too. Then one opening gives coins and items. Round 41 left coins to this round (U188). This round covers the range, the roll, and opening a coin bag. It also covers the gas-pump spinner that shows the result. It covers the field cascade through forms, views, previews and the MCP. It covers starting equipment coin bags that replace the flat level coins. And it covers a catch-up command for existing clubs.

**U197 Coin range on a container.** As a club admin, I want to set an optional coin range on a container item, so a container can roll coins as well as items. *(items)*
- A container gets an optional minimum and a maximum amount of coins.
- The amounts are stored in copper and entered in pp, gp, sp and cp with the existing `CoinsField`.
- Conversion: 1 pp = 10 gp = 100 sp = 1000 cp (ledger/coins.py).
- Both ends are set, or neither.
- Rules: max >= min, and max >= 1 cp.
- A container can also have an optional "round to" step, stored in copper.
- Step >= 1 cp, and only when a range is set.
- Container validation becomes "at least one slot or a coin range".
- A container with a coin range and no slots can be opened.
- A container with neither is still refused.
- Stacked items still cannot be containers.

**U198 How the coin amount is rolled.** As a player, I want the opened bag to roll one coin amount in the range, so every result is fair. *(items, ledger)*
- Without a step, every whole copper amount from min to max inclusive is equally likely.
- For example 537 gp 3 sp 1 cp can come up.
- With step S, the candidates are the multiples of S inside [min, max].
- First = ceil(min / S) x S. Last = floor(max / S) x S.
- Both ends are inclusive.
- The roll picks uniformly among the candidates.
- A min that is not a multiple of S is not a candidate.
- The first candidate is the first multiple above min (min 110 gp, step 25 gp: 125, 150, ...).
- Max rounds down the same way.
- Min = max with no step: a fixed amount.
- Min = max with a step: one candidate when the value is a multiple of S.
- Otherwise none.
- The roll is server-side and stored.
- The animation never rolls (U200).
- Edge cases are undecided except the min-not-a-multiple rule. See Open questions at the end of the round.

**U199 Open a coin bag.** As a player, I want to open a coin bag from my inventory and receive the rolled coins, so I can spend them. *(items, player_characters, ledger)*
- A bag is a container with a coin range.
- It may have no item slots.
- It may hold slots too: one opening gives coins and items.
- `open_container` now refuses only a container with neither slots nor a coin range.
- This replaces the U109 rule "a container with no slots cannot be opened".
- Owner, game master, and club admin may open (as U109).
- The container is consumed (quantity -1).
- Blocked by the inventory lock (U195).
- The check runs in the view and server-side in `open_container`.
- Single open with a row lock.
- A second open on the same instance fails, as U109.
- One `opened` ledger entry: container -1, one line per rolled item.
- And one coin line when coins > 0.
- The coin line is `LedgerLine(item=None, quantity=0, coins=N)` with a positive copper amount.
- The `ContainerOpening` record stores the rolled coins in copper.
- History, `opening_view_model`, and Replay show the coins, for example "+537 gp 3 sp 1 cp".
- Old openings wrote no coins.
- They show no coins and replay as before.
- The empty message shows only when no items and no coins.
- Coin bag preview: "5 gp to 50 gp" next to the slot rows through `loot_preview`.
- Plus "rounded to 25 gp" when a step is set (U110).
- Unknown slots stay masked (U110).
- The range has no unknown flag: it is always shown.

**U200 Coin spinner (gas pump).** As a player, I want digit wheels that spin into the coin total when a bag opens, so the reveal feels like a gas pump. *(items, player_characters)*
- One digit wheel group per denomination.
- The wheels spin and tick into the final digits of each part.
- The animation reads the stored amount from `ContainerOpening.result`.
- It never rolls and never fetches: the result is already decided (same rule as U164 and D11).
- With `prefers-reduced-motion`, the final amount shows at once with no spin.
- An aria-live region announces the result, for example "You received 537 gp 3 sp 1 cp."
- Replay re-plays the stored result.
- The fanfare Replay button inside `[data-fanfare]` owns Replay (U164).
- Without JavaScript, the amount shows as text.
- Wheel count follows the digits of each part.
- Leading zeros are not shown.
- Wheels settle left to right.
- Total time is capped at about 3 seconds.
- Sound: none by default. See Open questions.
- Works in the result modal and on the full result page.
- Coin amounts show as text too, not only as wheels.
- Bag with items and coins: items pop (U164) while the wheels spin.
- Denominations: the wheels follow `display_parts` in ledger/coins.py — gp, sp and cp under 10,000 gp, pp added from 10,000 gp up — or always pp, gp, sp and cp. Undecided: see Open questions. Default: follow the rule.

**A41 Agents propose the coin range.** As a game master's agent, I want to propose the coin range on a container item, so an approved item needs no manual editing. *(agent_access, items)*
- `propose_item` and `propose_item_update` accept `coins_min_cp`, `coins_max_cp` and `coins_round_cp`, in copper like `value_cp` (A35).
- Descriptions and `describe_mcp` state the unit (copper) and the conversion.
- Example: 5 gp = 500 cp, 1 pp = 1,000 cp.
- On update, unset leaves the value as is.
- An explicit blank clears it, the same rule as other optional fields.
- `search_items` and `get_item` return the fields, with formatted text beside the number.
- For example 500 and "5 gp".
- Validation errors name the field.
- Bundles carry the range through item creation (A20).
- Review page labels and help text show units, for example "Smallest amount (copper)", and formatted ranges.
- A range on a non-container is refused.

**U201 The range goes everywhere item fields go.** As a club admin, I want the coin range wherever item fields appear, so nothing is missed. *(items, agent_access, starting_equipment)*
Checklist:
- `items/models.py` and its migration: `coins_min_cp`, `coins_max_cp`, `coins_round_cp` on `Item`.
- `items/forms.py`: add and edit forms, two `CoinsField`s plus the round-to step, shown only for containers.
- `items/admin.py`.
- `items/templates/items/_details_body.html` (item detail) and `items/templates/items/index.html` (catalogue).
- Container preview: `items/containers.py` (`loot_preview`), `templates/components/loot_rows.html`, `items/templatetags/loot_tags.py`, showing "5 gp to 50 gp" plus "rounded to 25 gp".
- The picker, if it shows containers, shows the range too.
- `agent_access/change_kinds/item.py`, `item_create.py`, `item_update.py`, `bundle.py`.
- `agent_access/previews.py`.
- `agent_access/mcp/tools_items.py` (`propose_item`, `propose_item_update`), `tools_describe.py`, `limits.py`, `tools_lookup.py` (`search_items`, `get_item`).
- The three review templates: `changes/preview/item.html`, `items/detail.html`, `items/list.html`.
- `agent_access/demo.py`.
- Seeding: `starting_equipment/seeding.py`, `items/demo.py`, club seeding.
- Opening: `items/opening.py`, `player_characters/views/character_open.py`, `_open_result_body.html`, `static/js/container_open.js`.
- `docs/DATA_MODEL.md` (Items section, Container opening, Decisions: containers).
- `README.md`.
- Update U109 and U111 wording (see What this changes).
- MCP descriptions state the units: copper, with the conversion example.

**U202 Starting equipment grants a coin bag.** As a player, I want my level band to grant a coin bag I open myself, so my starting coins arrive as a bag in my inventory. *(starting_equipment, items, player_characters)*
- A level row can hold flat coins, a coin bag item, or both.
- Default: both are supported for custom templates.
- The level band grants the bag as an item line in the single "Starting equipment" award entry.
- The player opens it from inventory.
- Seeded bags (as decided):

  | Levels | Bag | Rounding |
  |---|---|---|
  | 2 to 4 | 100 to 250 gp | none |
  | 5 to 10 | 525 to 750 gp | 25 gp |
  | 11 to 16 | 5,250 to 7,500 gp | 250 gp |
  | 17 to 20 | 20,250 to 22,500 gp | 250 gp |

- Level 1 gets none.
- The level is the character's level at claim time (`character.level or 1`).
- The seeded flat level coins (250, 500, 750, 1,000 gp) are replaced for new clubs.
- Base class and background coins stay.
- Bag names are catalogue items with value 0.
- Names: "Coin Bag (Levels 2-4)", "Coin Bag (Levels 5-10)", "Coin Bag (Levels 11-16)", "Coin Bag (Levels 17-20)".
- The inventory lock (U195) keeps the bag unopenable until both claims are done.
- No top-up: a character with `starting_equipment_claimed` gets nothing new.
- Unclaimed characters get the bags when they claim (after the club is caught up, else the old flat coins).
- U99 coin animation still covers class and background coins only.
- Sheet and claim reason codes unchanged.
- Interaction with U188 magic step: none.

**U203 Catch up existing clubs with the coin bags.** As a site admin, I want existing clubs to move to the coin bags, so clubs made before this round are not stuck with the old flat level coins. *(starting_equipment, items)*
- Command: `seed_coin_bags`, shaped like `seed_item_weights.py` (U154, U152).
- Dry run by default: the whole run is one rolled-back transaction.
- `--apply` makes changes.
- Exactly one of `--club <slug>` or `--all`.
- Step 1: add the four bag items to the club catalogue, matched by exact name per club.
- Missing -> created with value 0.
- Present -> left as is and never changed.
- Retired or ambiguous -> skipped and listed.
- Step 2: for each template in the club, convert a level coin row to a bag grant.
- Only where `coins_cp` still equals the old seeded value for that band.
- The flat coins become 0 and the bag is set.
- Bands: 25,000 cp (2-4), 50,000 cp (5-10), 75,000 cp (11-16), 100,000 cp (17-20).
- Rows with other values are left alone and listed (template, level, value).
- Rows already holding a bag are skipped.
- Missing level rows are not recreated.
- Output: per-change lines and counts.
- Safe to run twice: the second apply changes nothing.
- Ledger and inventories are never touched.

**What this changes**
- **U109 Open a pack like a loot box.** The "no slots cannot be opened" rule becomes "neither slots nor a coin range cannot be opened". The ledger entry gains an optional coin line.
- **U110 Preview container contents with unknowns masked.** The preview now also shows the coin range ("5 gp to 50 gp", plus "rounded to 25 gp").
- **U111 Configure container contents (admin).** Validation becomes "at least one slot or a coin range".
- **U164 Items pop out of the container.** The coin spinner joins the fanfare: items pop while the wheels spin.
- **U97 Automatic Starting Equipment, U105 Configure Level-Based Coins, D4 Level-based coins table.** Kept. Level coins are replaced by coin bags for the seeded table. Flat coins still work on level rows for custom templates. Coins are otherwise untouched.
- **U188 Magic item entitlement table.** Its note "Coins are handled by the coin bag stories (a separate docs task)" now points at this round.
- **U195 Inventory lock.** Opening a coin bag is blocked by the lock. The lock story is otherwise unchanged.
- **A21 Full item configuration.** Item fields now include the coin range.
- **A35 Agents know the coin unit.** Copper units apply to the new fields, with the conversion stated.
- **U154 Give items a weight** and **U152 Catch up existing clubs.** The catch-up command follows the same dry-run / `--apply` / `--club` / `--all` pattern. Referenced only.

**Open questions**
- **Rounding edge cases.** Min not a multiple: this round's rule is the first multiple above min. No multiple in the range: refuse on save. Step larger than the range: refuse on save. Step with no range: refused. Min = 0 cp: allowed or refused?
- **Which wheels show.** Follow `display_parts` (gp, sp, cp under 10,000 gp; pp added from 10,000 gp up), or always show pp, gp, sp and cp? Default: follow the rule.
- **Flat level coins for custom templates.** Default: both flat coins and a bag are supported on a level row.
- **Sound for the ticking.** Default: none.
- **Optional extras.** GM or admin opening for a locked character: blocked. The admin marks done or adjusts instead. Whether a coin bag may be marked "unknown" in preview.

