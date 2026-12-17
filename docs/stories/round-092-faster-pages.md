## Round 92: faster pages (2026-12-17)

Pages send fewer database queries, and the item list and pickers stop sending the whole catalogue. A test fails when a page goes over its query budget.

**U549 Pages stay fast in a big club.** As a player or game master in a club with a large catalogue, I want pages to open quickly, so that the table does not wait on the app. *(core, items, shops, quests, downtime, player_characters)*
- Each main page has a query budget. The sheet, Town, shops, quests and downtime pages are all measured on demo data with 1,000 items.
- A test fails when a page goes over its budget. It lists the ten most common query origins.
- The targets are 60 queries for the character sheet and 40 for Town, shops and quests.

**U550 A role change applies on my next page.** As a club member, I want a role change to apply on my next page load, so that speed-ups never show me old permissions. *(accounts)*
- A page looks up my membership once per request, not once per check.
- The next request looks it up again, so a new role or removal applies at once.

**U551 The character switcher fills in to-do counts after the page opens.** As a player, I want the page to open before the switcher counts my to-dos, so that I see the page sooner. *(player_characters)*
- The switcher shows right away. Its to-do counts load once the page is open.
- The counts match what the character sheets show.

**U552 The item list shows 50 items at a time and keeps my filters.** As a game master, I want the item list in pages of 50, so that it opens fast with a big catalogue. *(items)*
- The list shows 50 items and links to the next and previous pages.
- Search, tag and other filters stay when I change page.
- The total count of matching items is still shown.

**U553 Item pickers search as I type without loading the whole catalogue.** As a game master, I want an item picker to search as I type, so that forms stay small with a big catalogue. *(items)*
- A picker no longer sends every item with the page.
- Typing a name shows matching items from the club only.

**U554 Bulk award loads a container's loot when I pick it.** As a game master, I want the loot of a container to load when I pick the container, so that the bulk award page opens fast. *(ledger)*
- The page does not send every container's loot up front.
- Picking a container shows its loot preview.

**U555 The ledger item filter searches by name.** As a player or game master, I want to find an item in the ledger filter by typing its name, so that I do not scroll a long list. *(ledger)*
- The filter searches item names as I type.
- It lists items of my club only.

**U556 Pages load a few combined files.** As a player or game master, I want pages to load a few combined CSS and JS files, so that each page needs fewer downloads. *(core)*
- A deploy combines the CSS files into fewer files and the JS files into fewer files.
- Pages look and work as before.
