## Round 3: stories from the third look (2026-11-12)

From using the build after the design overhaul (U25–U35, M17) landed. Kept as built, because they work well: the colour-coded coins (U29), the character sheet layout (U35), and the "Sell to <keeper>" button's place on the shop page (U34). Shop emoji render correctly in a normal browser. Only club admins can edit the XP table (M13); players can view it. That is how it works today and stays that way.

**U36 Inbox actions as buttons.** As a club admin, I want each inbox action to be its own button that opens a confirm modal, instead of a dropdown plus a "Set" button, so handling a message is one clear click and a confirm. *(accounts, player_characters, ledger, map)*
- Status actions are separate buttons that show only when they apply: "Mark handled" and "Close" on an open message, and "Reopen" on a handled or closed one. Each opens a short confirm modal that names the message's sender and subject.
- Granting is split into separate buttons: "Give coins", "Give items", and "Give map credit". Each opens its own modal with only the fields for that grant, then a confirm step that summarises exactly what will be given and to which character. This replaces the one grant modal with a map-kind dropdown (U28).
- Inside "Give map credit", the kind of credit (visit, discovered, explored, found mark) is a row of buttons or radio choices, not a dropdown.
- Each grant modal keeps U28's rules: the character starts as the message's character, the note starts as a reference to the message, the date starts as today, and "mark handled" is offered in the same step.
- The demo data includes an inbox message about a character, so the grant modals open with a character already picked.

**M18 Found-mark requests keep the secret.** As a player, I want the request page for a location my characters haven't found to say "Unknown location" and show where it is, so the request doesn't give away the name and I can tell which "?" I'm asking about. *(map)*
- A found-mark request always shows "Unknown location" to a player, never the location's name, even when another of their characters has already found it. Credit requests on a location that none of the picked characters has found do the same.
- The page shows the map name and the tile's coordinates (column and row, as on the map), for example "Map: Westlands. Tile: 0, -2. Location: Unknown location".
- Game masters and club admins still see the real name. The request queue (M12) shows the same coordinates beside each map request.

**U37 Shopkeeper beside the counter, with better silhouettes.** As a player, I want the shopkeeper's silhouette to stand off to the left of the shop banner, drawn well, so the shop looks like a real storefront and not a placeholder. *(shops)*
- The silhouette sits on the left side of the banner instead of centred, with the keeper's name beside or just below it. The space to its right can hold the shop's short description or stay as plain banner colour. The "Sell to <keeper name>" button keeps its current place.
- The 10 preset silhouettes are redrawn to look finished: clear, recognisable outlines (hood, beard, hat, apron, pack, and so on), one consistent style, and readable at banner size on every preset colour. None should look like a generic blob or a chess piece.
- The silhouette picker on the shop form shows the new drawings. Existing shops keep their chosen silhouette.
- On a phone, the silhouette shrinks and stays on the left, and nothing scrolls sideways.
- This changes the silhouette placement in U34.
- U43 moves the name above the silhouette and the description into the banner.

**U38 Print item cards, one or all.** As a player, I want to print all my item cards on card sheets, or print a single card, so I print only what I need to bring to the table. *(player_characters, items)*
- "Print item cards" stays on the character sheet and prints every item's card in a 3 by 3 grid, nine cards per portrait Letter or A4 page, like a nine-pocket card sheet. Extra cards continue on more pages.
- Each item in the inventory also has a "Print card" action. It asks for one of two layouts: "Full page", with the card enlarged to fill a portrait page, or "Grid spot", with the card in the top-left spot of the same 3 by 3 grid and the rest of the page left blank, so it fits the same card sheets.
- Cards print in black and white without the navigation. A card in the grid is the same size whether it is printed alone or with the others.
- Privacy is unchanged (U17).
- U42 adds an icon, the value, and an owner and print-date footer.

**U39 "Character" means my character.** As a player, I want the Character link to open the sheet of the character selected in the top bar, so it goes straight to the character I am playing. *(player_characters, site-wide)*
- For a player with a selected character, Character opens that character's sheet (U35). A player with no character in the club sees a short empty state with "Create a character".
- Everyone gets a read-only "Character directory" in the More menu (U27). It lists every character in the club with only basic details: name and player name. It has no inventories, coins, ledgers, or emails, and each name links to the same basic view, not the sheet, unless the viewer may see that sheet (U17). Players use it to check spelling or to look up who plays whom. We may add more to it later.
- Game masters and club admins also get "All characters" in the Game master menu: today's full list, with links to each character's full sheet.
- A game master or club admin who also plays a character gets all three: Character opens their own selected character, Character directory is the basic list, and All characters is the full list.
- This changes the Character link in U27.

**U40 Switching character follows the page.** As a player, I want switching characters in the top bar to show the same page for the new character, so I'm never left looking at the character I just switched away from. *(player_characters, accounts)*
- On a page about one of my characters (its sheet, its ledger, its edit page, its printouts), switching goes to the same page for the newly selected character. Edit pages go to the new character's sheet instead, so an unsaved form is never pre-filled for the wrong character.
- On any other page (shops, quests, map, and so on), switching stays on the page and reloads it for the new character.
- The "Acting as <name>" success message is dropped, because the top bar already shows the new character.

**U41 Only show what I can use.** As anyone in a club, I want the club home and lists to show only the tiles, links and columns I may use, so I don't run into pages or headings meant for someone else. *(accounts, site-wide)*
- The club home shows a tile only when the person may open the page it links to. For example, Agent access shows only to game masters and club admins, and admin-only tiles show only to club admins.
- The People page hides the Email column, header included, from anyone who can't see emails (U17 allows club admins only).
- A player's XP table tile opens the read-only table; only club admins see edit controls.

