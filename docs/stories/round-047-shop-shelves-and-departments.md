## Round 47: shop shelves and departments (2026-12-11)

This round adds user stories for shop shelves and departments. It is docs only: it changes no code, no templates, and no migrations. It builds on the shop page (U34), sold-out shops (U187), bundles (U123-U131), the buy modal (U31), item details (U95) and item tags (U204, U205).

The owner wants buying to feel like the shop street. Today a shop page is a table (`shops/browse/_stock.html`). The new default is shelves: each item sits on a shelf with its icon, and a shelf label shows its name and price. Items sit in departments, such as Weapons or Potions. A button switches back to the table.

### Rules every story shares
1. **Shelves by default.** A shop page opens as shelves. A button switches to the table. The app remembers the choice.
2. **Departments come from tags.** Each shop has its own list of department tags, in priority order. The tags are the club's item tags (U204). An item goes in the highest-ranked department whose tag it has. Every other item goes in "General", which shows last.
3. **Empty departments are not shown.** This includes "General".
4. **The label keeps the facts.** Price, sold out, and bundle information stay visible on the shelf label. They are text, never colour or a hover alone.
5. **Same rules as the table.** Shelves show the same rows as the table: same stock, same prices, same retired-item hiding, same sold-out rule. Shelves change how rows look, not which rows exist or what they cost.
6. **For everyone.** The shelves work with a keyboard, a screen reader, and a phone.

### Stories

**U255 Shelves are the default.** As a player, I want a shop page to open as shelves, so buying feels like walking the shop street. *(shops)*
- Shelves are the default for every shop and every person who has not chosen the table.
- The shop banner, counter, balance line, "Everything here has been sold." banner and "Your inventory" panel stay as they are (U34, U44, U187).
- A shop with no stock rows still shows "Nothing in stock right now."
- Acceptance: a person with no saved choice opens a shop with stock and sees shelves, not the table; the banner and inventory panel look as before.

**U256 Switch between shelves and table.** As a player, I want a button that switches between shelves and the table, and I want the app to remember my choice, so I see the view I like every time. *(shops)*
- The button sits in the shop toolbar next to Search and "I can afford". It names the view it switches to ("Show table" or "Show shelves"). It is not an icon alone.
- The choice is remembered on this device and applies to every shop in every club.
- A link with `?view=table` or `?view=shelves` also opens that view, and sets the remembered choice. This keeps the button working without JavaScript.
- Buying from either view keeps the person in that view.
- The player stall page (U64) is not changed by this round (open question 5).
- Acceptance: choosing the table, then opening another shop, shows the table; reloading keeps it; choosing shelves again keeps shelves; with JavaScript off, the button still switches the view.

**U257 An item on a shelf.** As a player, I want each item to show its icon, with its name and price on a shelf label, so I can see what is for sale at a glance. *(shops, items)*
- The icon is the item's optional emoji symbol. An item with no symbol shows a neutral placeholder icon, so every item takes the same space.
- The label shows the item name and the price in coins (U29), like the table's Price column.
- The label shows the need-more cue ("Need 2 gp more") when the selected character cannot pay, as the table does.
- Description, weight and loot preview are not on the label. They are in the item details (U258).
- A long name wraps on the label. It never cuts off or spills out of the item.
- Acceptance: each shelf item shows an icon or placeholder, the name and the price; the price equals the table's price for the same row; a long name wraps and stays inside its item.

**U258 Click an item to buy or see details.** As a player, I want to click an item to buy it or to see its details, so I do not hunt for a small button. *(shops, items)*
- The whole item is one control, and a second small "i" control beside it opens the item details (U95). The two controls do not nest.
- When the selected character can buy the item, the item control opens the buy modal (U31), the same one the table's Buy button opens.
- When the character cannot buy (no character, dead or archived character, or a sold-out item), the item control opens the item details instead. The reason text from the table ("You have no character in this club.") shows there.
- Every rule of the buy modal stays: price check, stock check, inventory lock and character rules. The shelf adds no new way to buy.
- Each item control has a plain link behind it that works without JavaScript, as the Buy button does today (U31).
- Acceptance: clicking an affordable in-stock item opens the buy modal for that row; clicking a sold-out item opens details and offers no Buy; the "i" control opens details for any item; the same actions work by keyboard.

**U259 A shop's department list.** As a club admin, I want to set a list of department tags on each shop, in priority order, so the shop's shelves are sorted the way I want. *(shops, items)*
- The shop form has a "Departments" field. It is an ordered list of the club's item tags. An admin adds a tag, removes it, and moves it up or down. The order is the priority order.
- A tag appears at most once in a shop's list. Only tags from the shop's own club can be picked. At most 12 tags per shop.
- The department heading shows the tag's name. A department has no name of its own.
- A new shop has an empty list, so all its items go in "General".
- "General" is not a tag and cannot be put in the list. It is always last.
- Acceptance: an admin saves a list of three tags in a chosen order and reopens the form to see the same order; a tag from another club is refused; the same tag twice is refused; a player cannot edit the list.

**U260 Which department an item goes in.** As a player, I want each item to appear in exactly one department, so I never see an item twice. *(shops, items)*
- An item goes in the highest-ranked department in the shop's list whose tag the item has (U205). Rank one is the highest.
- An item with none of the listed tags goes in "General".
- An item with several listed tags goes in the highest-ranked one only.
- Two bundle lines of the same item (U123-U131) have the same tags, so they sit in the same department, each as its own shelf item.
- A generated item (U210, U211) uses its own inherited tags, so no extra rule is needed.
- Within a department, items sort by name, then by bundle size, like the table today.
- A retired tag is skipped when choosing a department (open question 2).
- Acceptance: with the list [Potion, Weapon], an item tagged weapon and potion appears under Potion only; an item tagged armor appears under General; a stacked item with two bundle sizes appears twice in one department.

**U261 Department headings.** As a player, I want shelves grouped under department headings, with empty ones hidden and General last, so I can find what I need. *(shops)*
- Each department has a heading with its name, then a shelf of its items. Departments follow the shop's priority order. "General" comes last.
- A department with no items is not shown. If every item has a listed tag, "General" is not shown.
- A shop with an empty list shows one plain shelf of all its items with no heading (open question 3).
- A department whose items are all hidden by Search or "I can afford" is hidden while the filter is on, and shows again when the filter clears (U263).
- Acceptance: a shop with a list of three tags and items in only two of them shows two departments in priority order, then General if any item has none of the tags; no empty heading shows.

**U262 Sold out and bundles stay visible.** As a player, I want the shelf label to say when an item is sold out and what bundle I am buying, so I do not click on something I cannot get. *(shops)*
- A sold-out item stays on its shelf, in its department, dimmed, with a "Sold out" text badge on the label (U187). It does not move to the end of its department.
- A limited item shows its amount left on the label ("3 left"); an unlimited item shows no amount, or "Unlimited" (open question 4).
- A stacked item (U123-U131) shows its bundle on the label ("bundle of 100 arrows"), using the same words as the table's bundle label.
- Dimmed text still meets contrast. The sold-out badge never relies on colour alone.
- A department whose items are all sold out still shows.
- Acceptance: a sold-out item shows the "Sold out" badge and is dimmed; a stacked item shows its bundle text; a limited item shows the amount left; all of these show with no hover.

**U263 Search and "I can afford" on shelves.** As a player, I want Search and "I can afford" to work on shelves, so the toolbar means the same in both views. *(shops)*
- Search matches item names, as it does for the table. The toolbar controls are the same in both views.
- Both filters apply to shelves and the table. The table's filter state carries over when the person switches view.
- When no item matches, the same "No items match." text shows, and no department heading shows.
- After a buy swaps the stock, the filters re-apply (as today).
- Acceptance: typing a name hides other items and any department left empty; clearing it shows them again; switching to the table keeps the search text.

**U264 Shelves by keyboard.** As a player using a keyboard, I want to reach and use every shelf item, so I can shop without a mouse. *(shops, accessibility)*
- Tab order follows the visual order: departments in priority order, items in shelf order. Each item has one tab stop for the item control, and one for its "i" control.
- Enter or Space on the item control does what a click does (U258).
- The focus ring is clearly visible on the item, on both themes.
- Focus does not get lost when a buy swaps the stock. It returns to the same item, or to the toolbar when that item is gone.
- The switch button is reachable and works with Enter or Space.
- Acceptance: a person can tab to an item, open the buy modal with Enter, and close it with Escape, with focus returning to the same item.

**U265 Shelves for a screen reader.** As a screen reader user, I want the shelves to be read as headings and lists with clear names, so I can browse by department. *(shops, accessibility)*
- Each department heading is a real heading at the level under the shop title.
- Each shelf is a list, and each item is a list item, so the reader announces "list, 5 items".
- The item control's name reads in full: for example "Longsword, 15 gp, 3 left. Buy." or "Potion of Healing, sold out. Details."
- The icon is decorative and hidden from readers. The label text carries all meaning.
- The switch button says which view it shows, and a status line announces the change ("Showing shelves").
- Acceptance: a reader moves by headings to a department, hears each item's name, price, stock and action; icons are skipped.

**U266 Shelves on a phone.** As a player on a phone, I want the shelves to fit my screen and be easy to tap, so I can shop between sessions. *(shops)*
- At 390 px wide, shelves use two columns or fewer and never need a sideways scroll. Long names wrap.
- Each item control is at least 44 px high and wide.
- Department headings and the toolbar wrap. The toolbar stays above the shelves, as the table's does today.
- The buy modal and details modal work as they do from the table.
- Acceptance: at 390 px there is no horizontal scroll on a shop with 40 items across five departments; a thumb can tap one item without hitting its neighbour.

**U267 Existing shops on release.** As a club admin, I want existing shops to work on release with no setup, so nothing breaks. *(shops)*
- Existing shops have an empty department list, so they show one plain shelf of every item.
- No data is changed for the table or for buying. Prices, stock and ledger entries are as before.
- Other seeded shops get no departments automatically. An admin sets them. The seeded General Store gets departments (U373).
- Acceptance: after release a shop with stock opens as shelves with every item in one shelf; the table shows the same rows, in the same order, as before.

**A63 Agents read and propose departments.** As a game master's agent, I want to read a shop's department tags and propose changes to them, so a new shop can be set up with its departments. *(agent_access, shops)*
- The shop read tools (A9) return the ordered list of department tag names.
- `propose_shop` and the shop update proposal accept an optional ordered `departments` list of tag names. Names match case-insensitively. An unknown or retired tag is refused with a clear message.
- The same limits as U259 apply: no repeats, at most 12.
- The admin review page shows the list in the before and after table (A11). Nothing changes until a club admin approves.
- `describe_mcp` documents the field.
- Acceptance: a proposal with `["Potion", "Weapon"]` shows as two ordered tags on the review page; a proposal with an unknown tag is refused; `get_shop` shows the saved list.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Shelves are the default, a button switches, the choice is remembered | The shop page is a table (`_stock.html`). Nothing on the site remembers a view choice. | New remembered choice per device. No account setting and no migration. |
| Department tags per shop, in priority order | `Item.tags` and `ItemTag` exist (#931). `Shop` has no tag list. The form, view and tag screens are still in other open tasks. | New ordered list on the shop. Shelves work as soon as items are tagged. Until then, everything is in General. |
| Highest-ranked tag wins | An item can have any number of tags (U205). | One department per item, no duplicates. |
| Retired tags (U204; the retire rule is open) | Round 44 leaves "refuse or hide" undecided. | A retired tag is skipped for sorting (open question 2). |
| Empty departments hidden, General last | Not applicable today. | Also applies after Search and "I can afford". |
| Sold out stays visible (U187) | The table dims the row, shows a badge, and hides Buy. | Shelf item is dimmed with the same badge and opens details only. |
| Bundle information (U123-U131) | Table shows a bundle label under the name. | The label shows the same text. Same item, two bundle sizes: two shelf items. |
| Price and need-more cue | Price column and "Need … more" text. | Same figures on the label. |
| Buy modal (U31) and inventory lock | Buy button opens the modal; the view checks every rule. | The item control opens the same modal. No new buying path. |
| Item details (U95) | "i" icon beside the name. | Separate "i" control beside the item. |
| Search and afford filter (`shop_stock_filter.js`) | Filters `tr[data-stock-row]` rows only. | Must also filter shelf items and hide empty departments. |
| Stock swap after a buy (`#stock` swap) | Swap re-runs the filter. | Shelves re-apply filters and restore focus after the swap. |
| Player stalls (U64) | Own table page. | Not changed (open question 5). |
| Round 46 Town and Round 45 toggles | Shop page "Leave" goes to Town. Shops off hides shops. | No conflict. Shelves live inside the shop page. |
| Shop forms, MCP shop proposals (A10, A11) | Fields are fixed. | A63 and U259 add one field. |

### What this changes
- `docs/USER_STORIES.md`: adds Round 47, stories U255 to U267 and A63.
- `docs/DATA_MODEL.md`: adds a note for department tags under shops.

### Out of scope
1. Code, templates and migrations. This round is docs only.
2. The build story that makes shelves and departments.
3. Shelf art, colours and icons (the build story picks them; they use the existing look).
4. Department headings for the table, and shelves on the player stall page (open question 5).
5. A new item-symbol picker. Items keep their current optional symbol.
6. Restock rules and "notify me" (still open in Round 38).

### Open questions
1. **Where is the choice stored?** Proposal: on this device, read by the server so the page does not flash the wrong view. The alternative is an account setting, shared by phone and desktop, which needs a stored field.
2. **A retired tag in a shop's list.** Proposal: it stays in the list, is skipped when sorting, and is marked "retired" in the form. This follows the open "retire a tag in use" question in Round 44.
3. **Heading for a shop with no departments.** Proposal: show no heading and one plain shelf. The alternative is a "General" heading.
4. **Unlimited stock on the label.** Proposal: show nothing for unlimited, and "N left" only when limited. The table says "Unlimited".
5. **Table grouping and stalls.** Should the table also group by department? Should player stalls (U64) have shelves? Proposal: no to both, for now.
6. **One click or two to buy.** Proposal: click buys when allowed; the "i" control shows details. The alternative: click always opens details, with a Buy button inside it.
7. **Who may set departments.** Proposal: club admins only, as for the rest of the shop form.
8. **Seeding.** Should the General Store and new clubs get starting departments (Weapons, Armor, Potions) from the SRD tags? Proposal: no, an admin sets them.

### Decisions made without the owner
1. Round 47, U255 to U267 and A63 numbering.
2. The department tags are the club's item tags (U204), not a separate list of names.
3. The remembered choice is per device, not per account, and applies to every shop and club.
4. A plain `?view=` link also sets the view, so the button works without JavaScript.
5. The whole item opens the buy modal when buying is allowed; a separate "i" control opens details. Otherwise the item opens details.
6. An item with no symbol shows a neutral placeholder icon.
7. At most 12 department tags per shop.
8. A sold-out item keeps its place on its shelf. It does not move last.
9. Search and "I can afford" apply to shelves, and an emptied department hides.
10. Existing and seeded shops start with an empty list, so they show one plain shelf.
11. The table view, and player stalls, are not changed.
12. Agents get a read and a propose field (A63), with the usual admin approval.
13. Phone rule: two columns or fewer at 390 px, tap targets at least 44 px.

