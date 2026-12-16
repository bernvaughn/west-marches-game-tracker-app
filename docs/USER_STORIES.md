# User Stories (draft 2)

Your stories come first, as you wrote them, with small edits: "gm" is spelled "game master", a few awkward phrases are smoothed, and each story is tagged with the Django apps it touches. Stories from the first draft that still apply follow after them. No code is implied by anything here.

Roles and permissions:

- **Site admin**: runs the whole site (you). Sees every club and sets up the donate button.
- Inside each club, **admin** and **game master (GM)** are two separate permissions on an account. A club's admins are expected to be the same people as its game masters, but one account can hold either permission or both.
  - **Club admin**: manages the club's email whitelist, shops, items, content, starting equipment templates, the magic item entitlement table, and the "Not allowed as starting equipment" flag on items.
  - **Game master (GM)**: runs a game; awards loot, keeps track of what players use up, and sees magic item requests in the inbox; a club admin decides them.
- **Player**: owns one or more characters and spends their coins. Anyone in a club without those permissions is a player. Game masters can also own characters and play as players when they are not running a session. A person can have characters in more than one club, but a character never moves between clubs.

In the stories below, "admin" means a club admin, except U11 (donate button) and C7 and C8 (backup and cost), which are the site admin's.

A **club** is a group of people and its data (players, characters, shops, items). Data in one club is never visible to another.

Apps (names tentative; see the README): `accounts`, `player_characters`, `items`, `shops`, `ledger`, `map`, `quests`, `agent_access`, `starting_equipment`, and a planned `sessions` app (round 19). Lore is out of scope for now (see Later).

## Stories

**U1 Whitelist emails.** As an admin, I want to whitelist email addresses to be used for accounts, and assign those email addresses to player characters for the players to access. *(accounts, player_characters)*
- The whitelist belongs to a club; the same email can be whitelisted in more than one club.
- Whitelisting an email creates the account and shows the admin a temporary password to pass on (U18). If that email already has an account, from another club, it only adds the person to this club.

**U2 Log in and keep notes.** As a player, I want to be able to log in and add details to my character, so I can keep notes and stats and etc. *(accounts, player_characters)*

**U18 Create accounts without email.** As an admin, I want to create accounts for my club's players and game masters myself and hand them a temporary password, so the app never has to send email. On first sign-in the person must choose their own password. The temporary password is shown once. *(accounts)*

**U19 Reset passwords.** As an admin, I want to reset the password of a player or game master in my club, which gives them a new temporary password to choose a new one from and signs them out everywhere, so people who forget a password are not locked out. Because a password belongs to the person's account, I can do this only if I am an admin of every club they belong to; otherwise the site admin does it. The site admin can reset any account, including a club admin's. *(accounts)*

**U20 Change my password.** As a player, I want to change my own password while signed in. *(accounts)*

**U3 Loot.** As a player, I want my game master to award me loot (coins, items) that I can sell and buy with to available shops. *(player_characters, shops)*

**U4 Fresh shops.** As an admin, I want to change up the shops and items available between sessions, so players have fresh things to buy. *(shops, items)*

**U5 Always-open shops.** As an admin, I want there to be some shops that carry fixed generally-available inventory like torches and ropes that players can have available to buy. These are shops in a rotation with no close date. *(shops)*

**U6 Printable items.** As a player, I want to be able to print out items that I purchased so I have a reference while actually playing. *(player_characters, items)*
- A printout shows each item's name, description, traits, and other details. It is a cheat sheet for using the item in play, not a record of who owns it.

**U7 Consume items.** As a game master, I want to be able to mark players' items as consumed or spent, if they spend or use something in game (potion or coins, etc). *(player_characters)*

**U8 Coin denominations.** As a player, I want to have different denominations of coins, but have it auto-exchange when buying things so I can see my coins split out but do not need to suffer when buying. *(player_characters, shops)*
- The denominations are copper, silver, gold, and platinum, and amounts are stored in copper.
- The rates are 10 copper = 1 silver, 10 silver = 1 gold, 10 gold = 1 platinum.
- How amounts are shown follows U30: no platinum under 10,000 gp, and colour-coded denominations (U29).

**U9 Unlimited or limited stock.** As an admin, I want some items to be unlimited and some to have limited quantities at a given shop, so players can or cannot buy as many as they want. *(shops)*

**U10 Fun shops.** As an admin, I want to have a fun interface with rotating memorable shops, selling mixes of useful and not-useful items, because I want this app to be entertaining to players to entice them to use it more. *(shops)*

**U11 Donate.** As an admin, I want to set up a donate button to help me pay for all this. *(site-wide)*

**U12 Clubs.** As an admin, I want data segregated between groups (I like the term "club") so I can eventually have other people use this app too, or I could have multiple "club"s going at once, and keep the players and items and etc separated between the clubs. *(all apps)*

**U13 Ask for a fix.** As a player, I want to be able to message the club admins to manually evaluate and give me items, so if I remember something my character gathered but the game master forgot to add to my online inventory, a club admin can fix it. *(accounts, player_characters, items)*
- Messages are mostly free text, and are about the sender's selected character (U22, U25).

**U14 Manual adjustments.** As a club admin or game master, I want to be able to give and take items and money to and from players, so I can manually adjust their loot as needed. I need to be able to tag the give and take actions with notes and dates. *(player_characters, items)*
- Adjustments are recorded as new entries with a note and a date; earlier entries are never edited or deleted.
- The date defaults to the current date and can be changed to any date.

**U15 Private email.** As a player, I want my email address to only be visible to club admins, so other players cannot contact me via email without my permission. *(accounts)*

**U16 Hand over a character.** As a club admin, I want to transfer a character from one player to another, if needed, for example when a character turned evil and was handed over to the game master. *(player_characters)*
- Game masters can own characters too, so a character can be handed to a game master.
- A character stays in its club; it cannot move to another club.

**U17 Private inventories.** As a player, I want only the game masters, the club admins, and me to be able to see my characters' inventories, so other players cannot see what my characters are carrying. *(player_characters)*

## Look and navigation: stories from the first look (2026-11-11)

From the first run of a local build. M8, M12, M15 and M16 in the map section also came from it.

**U21 A finished look.** As anyone using the app, I want every page, starting with the sign-in page, to use one consistent, compact look based on the Bootswatch Journal theme for Bootstrap 5, so the app feels finished and does not waste screen space. *(site-wide)*
- The sign-in, first-password, and password-change pages are styled like the rest of the site.
- Pages are denser: less empty space, and tables and lists that fit more on screen, while staying usable on a phone.
- The theme is Bootswatch Journal (MIT license), chosen for its serif, storybook feel. Its files are served from the app itself so pages do not depend on a third-party site.
- Journal is roomier than admin themes, so dense pages (inventories, ledgers, shop stock, approval lists) use Bootstrap's compact table and form sizes to keep them tight.

**U22 Act as a character.** As a player, I want to pick one of my characters to act as from a dropdown in the top bar, so shops, buying and selling, moving items, quests, and requests use that character without me choosing it on every page. *(player_characters, accounts, shops, quests, map)*
- The dropdown appears only if I have more than one character in the current club. With one character, that character is always selected. With none, the top bar says so and pages that need a character tell me I don't have one.
- My selection is remembered per club across pages and sign-ins, and switching clubs switches to my selection for that club.
- Pages that act as one of my characters always use the selected one, with no character field of their own: buying, selling, quest turn-ins, and messages to the admins (U13). To act as another character, I switch it in the top bar (round 2, U25).
- Where a page involves a second character of mine, the selected character is the "from" side and I pick the other.
- Pages where I can pick several characters keep their picker and start with the selected character: the map (M8) and map requests (M12).
- If my selected character is handed to someone else (U16), my selection falls back to another of my characters.
- Game masters and club admins who own characters get the same dropdown. Selecting a character never limits their game master or club admin views.

**U23 Who I am.** As anyone signed in, I want the top bar to show my name and, if I have one, the character I am acting as (U22), so I always know who I am acting as. *(accounts, player_characters)*

**U24 Approvals waiting.** As a game master or club admin, I want an indicator in the top bar showing how many things in the current club are waiting for me to act on, so I notice them without checking each page. *(accounts, agent_access, map, items)*
- It counts what I am allowed to act on: proposed agent batches (A4), proposed catalogue items (A5), map requests for visits and discovered or explored credit (M12), and, for club admins, open messages (U13).
- Clicking it lists each waiting thing, grouped by kind, with a link to where I approve, decline, or handle it.
- The count disappears when nothing is waiting. Players never see it.
- It updates when I load a page; it does not need to be live.

## Round 2: stories from the second look (2026-11-11)

From using the build after the first-look stories landed.

**U25 One character everywhere.** As a player, I want every page that acts as one of my characters to use the character in the top bar, with no character choice of its own, so I never act as the wrong character by mistake. *(shops, player_characters, quests, accounts)*
- This replaces the per-page character field that U22 first kept. It covers selling to a shop, buying, quest turn-ins, and messages to the admins.
- Each of these pages names the character it is acting as, near the top or on the action button, for example "Sell as Aria Windrunner".
- Pages where I can pick several characters keep their picker, starting with the selected character: the map (M8) and map requests (M12).
- Game master and club admin pages that act on other people's characters (awards, adjustments, visits, credit, found marks) keep their character pickers. The top bar never limits them.

**U26 Club cards.** As anyone signed in, I want the "Your clubs" page to show each club as a card with useful details, so it is inviting and I can see at a glance what each club is. *(accounts, player_characters)*
- Each card shows the club name, my role there (player, game master, club admin), the game masters' names, the number of players, and my characters in that club.
- The whole card links to the club. Cards sit in a grid that becomes one column on a phone.
- A card shows only what any member of that club may see: no emails and no inventories.

**U27 Grouped navigation.** As anyone in a club, I want the navigation under the top bar grouped into a few menus, with the pages players use most kept as plain links, so I can find things without scanning a long row of links. *(site-wide)*
- Plain links: Character, Shops, and Quests. Character opens the selected character's sheet. A basic "Character directory" is in the More menu, and the full list is "All characters" in the Game master menu (U39).
- "More" menu for everyone: Map, Ledger, and Message the admins.
- "Game master" menu, for game masters and club admins: awards and adjustments, map editing, map requests, agent batches, proposed items, and agent connections.
- "Club admin" menu, for club admins only: members, inbox, item catalogue, shops and stock, rotations, and the XP table.
- A menu shows only the links the person may use, and a menu with no links is hidden.

**U28 Handle requests from the inbox.** As a club admin, I want to grant items, coins, and map credit from a modal on the inbox, so I can handle a player's request without leaving the inbox. *(accounts, player_characters, ledger, map)*
- Each message has a "Grant" button that opens a modal for the message's character. I can pick a different character in the same club.
- The modal can give coins, give items from the catalogue with a quantity, and record a visit, discovered credit, explored credit, or a found mark on a location.
- Grants go through the same rules and ledger as manual adjustments (U14) and map credit (M14, M16). Each has a note, which starts as a reference to the message, and a date, which starts as today.
- After granting, I can mark the message handled in the same step. The message shows what was granted from it.
- U36 splits this modal into separate buttons and confirm modals.
- The inbox stays for club admins only (U13). Game masters keep using the award and map pages.

**U29 Colour-coded coins.** As anyone, I want each coin denomination shown in its own colour everywhere amounts appear, so I can read amounts at a glance. *(site-wide)*
- Copper is copper-brown, silver is grey, gold is gold, and platinum is a pale blue-white. Each colour has enough contrast to read on the theme background.
- The denomination label (cp, sp, gp, pp) always stays next to the number, so colour is never the only cue.
- The colours apply to balances, prices, values, sell offers, the ledger, quest rewards, agent batches, and coin inputs. Printouts can stay black and white.

**U30 Gold first.** As a player, I want amounts shown in gold up to 9,999 gp, and mostly in platinum above that, because that is how my table talks about money. *(site-wide)*
- Under 10,000 gp in total, no platinum is shown, for example "9,999 gp 5 sp".
- From 10,000 gp up, the whole amount uses the normal split, for example "1,000 pp" for 10,000 gp and "1,234 pp 5 gp 6 sp" for 12,345 gp 6 sp.
- The rates do not change (1 pp = 10 gp), amounts stay stored in copper (U8), and copper and silver show as usual.
- The rule applies to every amount the app shows: balances, item values, shop prices, sell offers, the ledger, quest rewards, and agent batches.

**U31 Buy with a confirm modal.** As a player, I want the Buy button to open a confirm modal instead of a new page, so buying is quick. *(shops)*
- The modal shows the item, the price, the quantity, the character buying (U25), and that character's coins before and after.
- Confirming buys the item and updates the shop page in place. "Already sold" (C3) and "can't afford" (C2) messages show in the modal.
- Without JavaScript, the Buy button still works through the buy page.

**U32 Top bar on narrow screens.** As anyone on a phone or narrow window, I want the club name, my name, my selected character, the approvals indicator, and log out to stay visible at every width, so I always know where I am and who I am acting as. *(site-wide)*
- Only the navigation links and menus (U27) collapse into the hamburger menu.
- On very narrow screens, the always-visible items may shrink (for example, initials or icons with labels for screen readers), but they never move into the hamburger menu.

**U33 A nicer-looking app.** As anyone using the app, I want every page to look polished and consistent, so the app is pleasant to use. I am not a designer; I want it to look nice. *(site-wide)*
- Every page uses the same building blocks: a page header with the title and main action, cards for grouped details, compact tables for lists, badges for statuses, clear empty states, and consistent spacing and buttons.
- The agent batch review page (A4) gets a cleanup first: one card per batch with its status and source notes, a clear table of lines, and the edit, confirm, and reverse actions grouped.
- A component reference page, visible only to the site admin, shows every building block, so new pages stay consistent.
- Each change is checked by screenshots of the pages at desktop and phone width, attached to the work for review.

**M17 Tile details in a modal.** As anyone looking at a map, I want clicking a tile to open its details in a modal over the map, instead of a new page, so I keep my place on the map. *(map)*
- The modal shows what the tile page shows today, with the same visibility rules (M16) and the same actions (requests, and game master editing links).
- The tile page keeps working at its own address, for links, printing, and use without JavaScript.
- Closing the modal returns to the same map position and character filter.

**U34 The shopkeeper's counter.** As a player, I want each shop page to feel like walking up to a shopkeeper's counter, so shopping is memorable and fun (U10). *(shops)*
- From top to bottom: the shop name, centred, as the page title; a full-width banner in the shop's colour with the shopkeeper's silhouette in the middle and their name over it; a coin button labelled "Sell to <keeper name>" just above the items; then the table of items to buy.
- The table starts at the bottom edge of the banner, and its top looks like the shopkeeper's counter, for example a wood-toned counter-top band. It then continues down the page as a normal table. Buy opens the confirm modal (U31).
- The shop and keeper descriptions show below the table.
- A club admin picks the shop's colour from the existing presets and its silhouette from a set of preset generic silhouettes, both on the shop's edit form, with a preview of each silhouette. There is no free colour picker.
- The app ships 8 to 10 original, generic silhouettes that suit a fantasy shop (for example a hooded trader, dwarf smith, robed mage, halfling grocer, or goblin peddler), each readable on every preset colour.
- On a phone, the banner and silhouette shrink and the table stays readable with no sideways scroll.
- U37 moves the silhouette to the left of the banner and redraws the presets.

**U35 A printable character sheet.** As a player, I want my character's page to look like a stylised character sheet that I could print and bring to the table. *(player_characters, ledger)*
- A header box with the character's name in large serif, the owner, and the club, like the top of a paper character sheet.
- Below it, bordered and titled boxes: coins (colour-coded, U29), inventory, notes and stats (U2), and recent ledger entries with a link to the full ledger (C5).
- Actions (edit, and the game master and club admin adjustments) sit together outside the sheet, so the sheet stays clean.
- A "Print sheet" button prints the sheet in black and white without the navigation or actions, on one Letter or A4 page where possible.
- The sheet is compact, with little white space. At desktop width, the boxes sit in a multi-column grid, each only as wide as its content needs. A typical character fits on one screen with little or no scrolling.
- Coins show once, with held and available on one line, and zero denominations are never listed. Empty boxes are hidden or show a one-line empty state. The inventory table is narrow, with small right-aligned number columns.
- On a phone, the boxes stack in one column. Privacy is unchanged (U17).
- Item cards print all at once in a nine-per-page grid, or one at a time (U38).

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

## Round 4: stories from the fourth look (2026-11-12)

From using the build after round 3 (U36–U41, M18) landed.

**U42 Item cards worth keeping.** As a player, I want each printed item card to show the item's icon, value, owner and print date, so a card is useful at the table on its own. *(player_characters, items)*
- Each catalogue item gets an optional emoji icon, picked by a club admin on the item form, like a shop's symbol. The card shows it next to the item name. The icon also shows next to the item name in inventories, shop tables and the catalogue.
- The card shows the item's base value (U8, U30), even when it is zero.
- The card has a footer with the character who owned the item when it was printed and the print date, for example "Aria Windrunner · printed 2026-11-12".
- The card never overlaps the browser's own print header and footer, in any layout (all cards, full page, or one grid spot). The print pages leave room for them, or remove them where the browser allows, and the 3 by 3 grid of 2.5 in by 3.5 in cards still fits on a portrait Letter or A4 page.
- This adds to U38.

**U43 Shopkeeper name and description in the banner.** As a player, I want the shopkeeper's name above their silhouette and the shop's description on request inside the banner, so the banner reads like a storefront and the table stays near the top. *(shops)*
- The keeper's name label sits above the silhouette instead of below it.
- A "Show description" button sits just above the "Sell to <keeper name>" button. It shows the shop and keeper descriptions in a box in the middle of the banner, next to the silhouette. The box is centred in the banner; the text inside it is left-aligned. Pressing the button again ("Hide description") hides the box.
- The descriptions no longer show below the table. Without JavaScript, the description stays visible in the banner.
- On a phone, the box shows below the silhouette, inside the banner, and nothing scrolls sideways.
- This changes U37.

**U44 Your character on the shop page.** As a player, I want my selected character's coins and inventory always visible on a shop page, so I know what I can afford and what I could sell without opening Buy. *(shops, player_characters)*
- A "Your inventory" card below the table of items to buy shows the selected character's name, coins (held and available, as on the sheet), and a compact list of their items with quantities and what this shop would pay for each.
- The card shows the junk total and what this shop would pay for the junk (U45).
- With no selected character, the card says so and links to create one. Game masters and club admins see their own selected character here, like any player.

**U45 Junk to sell.** As a player, I want to mark items in my character's inventory as junk and sell them quickly, so I can clear out loot I don't want without selling items one by one. *(player_characters, shops, quests, ledger)*
- On the character sheet, each inventory item can be marked as junk with a quantity, from one up to the number owned. Marking and unmarking needs no approval and never changes the ledger. Only the character's owner, game masters and club admins can mark junk.
- If the character later owns fewer of an item than are marked, the junk quantity drops to match.
- Wherever the character's coins show (sheet, shop "Your inventory" card, buy modal), a junk line shows the total base value of the junk next to them, for example "Junk: 42 gp".
- On a shop page, the junk line also shows what this shop would pay for all the junk, using the shop's buy prices (S1).
- A "Sell junk" button on the shop page opens a modal listing every junk item with its quantity and this shop's price. All are ticked. The player can untick items or lower a quantity to keep them for another shopkeeper who pays more. Confirming sells the ticked items through the normal sell rules and ledger, and shows the total received.
- A junk item that an open quest (Q1, Q2, Q3) asks for, and that this character can still complete, shows a warning, for example "Needed for quest: Wolf hunt". The warning shows on the sheet and in the Sell junk modal, and that item starts unticked in the modal.

**U46 Quest notice board.** As a player, I want the quest pages to feel like a notice board in a town square, so quests feel like jobs posted for adventurers, not another shop. *(quests)*
- The quest list is a board, for example a wood or cork background, with each open quest pinned to it as a paper notice: title, short description, reward (coins and items), what to bring, and the end date if there is one.
- A notice shows whether the selected character can turn it in now, for example a "Ready to turn in" stamp, and whether this character has already completed it as many times as allowed.
- Ended or full quests are left off the board, or shown faded in a separate "Taken down" section.
- The quest page looks like the same notice, enlarged, with the turn-in action below it. Game master and club admin edit actions sit outside the notice.
- It uses the design system and works on a phone, with notices in one column.

**U47 Shop street.** As a player, I want the shops page to show a little town street with a building for each open shop, so visiting a shop feels like walking into town. *(shops)*
- The shops page draws a simple street with one building per open shop. Each building shows the shop's name on a sign and its symbol, in the shop's colour. Clicking a building opens the shop.
- The street is deterministic: the same shops always appear in the same order and look, with no randomness on reload. A club admin can set each shop's position on the street.
- A club admin picks each shop's building shape from a set of preset shapes on the shop form, with a preview, like the keeper silhouette (U34). The app ships 8 to 10 original, generic building shapes, for example a timber inn, a stone smithy, a mage's tower, a market stall, and a tent.
- On a phone, the street wraps into several rows of buildings, with no sideways scroll.
- Screen readers and keyboards get the same links in a plain list. Closed shops are not drawn.

**U48 Club ledger.** As a game master or club admin, I want one ledger for the whole club, with filters, so I can see what happened across all characters without going through each character's history. *(ledger)*
- The Ledger page, for game masters and club admins, shows every ledger entry in the club, newest first, with date, character, player, what changed (coins and items), kind (award, purchase, sale, player shop, quest turn-in, quest reward, consumed, adjustment, reversal), note and who recorded it.
- Filters for character, player, kind, item, who recorded it, and a date range. Filters combine and stay in the page address, so a filtered view can be shared or bookmarked. The list is paged.
- Each entry links to the character's sheet and to the entry's source where there is one (quest, batch, message).
- A character's own history page stays for players (C5). Its back link returns to where the person came from: the club ledger, or the character sheet.
- Players do not see the club ledger. Their Ledger link opens their selected character's history.

**U50 Character level.** As a player, game master or club admin, I want to record a character's level, so everyone can see roughly how experienced a character is. *(player_characters)*
- Each character has an optional level, a whole number from 1 up. It is not tied to XP (M11, M13) or anything else in the app.
- The character's owner, game masters and club admins can set it on the character's edit form.
- The level shows in the character directory, in All characters, and in the character sheet header.

**U51 Small fixes from round 3.** *(map, player_characters)*
- The map request page shows "Map: … Tile: … Location: …" once, not in both the page header and the card header.
- In the character directory, names that link to a sheet look like links; names without a link look like plain text.

## Round 5: stories from the fifth look (2026-11-12)

From using the build after round 4 (U42–U51) landed. Kept as built: the keeper's name placement in the shop banner (U43) and the quest notice board style (U46).

**U52 A full street.** As a player, I want the shop street to fill the width of the page with buildings, so it looks like a real town street and not two houses on an empty road. *(shops)*
- Each street row has a fixed number of building lots for the screen width, for example 8 at desktop width and 4 on a phone. Every lot holds either a real shop or a filler building.
- Filler buildings are plain dark silhouettes, using the same building shapes, with no sign, no symbol and no link. Screen readers skip them.
- A shop's street position (U47) picks its lot, so gaps between positions become filler. For example, shops at positions 1 and 4 leave filler in lots 0, 2 and 3. Shops without a distinct position fill the next free lots in name order.
- Filler is deterministic: the same shops always give the same street, with the same filler shapes, on every load.
- When the open shops need more lots than one row holds, the street continues on another row, and that row is filled with filler to the full width too.
- On a phone, rows have fewer lots, and nothing scrolls sideways.

**U53 A blocky turn-in section.** As a player, I want the turn-in part of a quest page to be a solid card, like "Your inventory" on a shop page, so it is clear what my character has and what it still needs. *(quests)*
- Below the enlarged notice, a "Turn in" card names the selected character and lists each item the quest asks for, with its icon, how many are needed, and how many the character has, marking what is missing.
- The card shows whether the character can turn in now. The "Turn in" button sits at the bottom of the card and is disabled, with the reason, when it can't (missing items, quest full, or the character's limit reached).
- With no selected character, the card says so.
- Quest notices on the board and the quest page show item icons (U42) next to item names.

**U55 Leave the shop.** As a player, I want a "Leave" button on the shop page, next to "Sell to <keeper name>", so I can walk back to the street. *(shops)*
- "Leave" goes back to the shop street (U47). It is a secondary button, so Sell stays the main action.

**U56 Confirm before selling a keeper.** As a player, I want to confirm before selling an item I haven't marked as junk, so I don't sell something I meant to keep by mistake. *(shops)*
- Selling an item that isn't marked as junk (U45) opens a confirm modal: the item, quantity, price, the character, and a note that the item isn't marked as junk. Confirming sells it; cancelling sells nothing.
- Selling an item that is marked as junk, up to its junk quantity, needs no extra confirm. Selling more than the junk quantity asks for confirmation, like a non-junk item.
- The "Sell junk" modal (U45) already confirms, so it is unchanged.
- Without JavaScript, the confirm step is a plain page.

**U57 Compact inventory actions.** As a player, I want the actions on each inventory row to sit side by side as small icon buttons, so the inventory stays compact and easy to scan. *(player_characters)*
- On the character sheet's inventory, the row actions ("Junk" and "Print card") sit side by side on one line, never stacked.
- Each is a small icon button: for example a trash-can or tag icon for Junk, and a printer icon for Print card, from the app's existing icon set. Print card keeps its menu for "Full page" and "Grid spot".
- Each button has a tooltip on hover and keyboard focus ("Mark as junk", "Print card"), and the same text as its accessible name for screen readers.
- Any future row actions follow the same pattern.

**U58 A tighter top bar with icon links.** As anyone in a club, I want the top bar to stay compact at every width, with my most-used pages as icon links that are always visible, so I can move around without opening a menu. *(site-wide)*
- Character, Shops, Quests and Map are icon links in the top bar, each with its icon, a tooltip, and its name as the accessible name. At wide widths each shows its icon and its label; as the bar narrows, the labels drop first and the icons stay.
- These links stay visible at every width and only move into the hamburger menu if they physically do not fit, for example on a very narrow phone.
- The More menu becomes a "Menu" with every player page, grouped under headings. The icon links are shortcuts: each of them also appears in its group in the Menu, so the Menu is the full list. The groups:
  - **Character:** My character, Character directory, New character, and Ledger (my character's history).
  - **Town:** Shops and Quests.
  - **Map:** Map, Map requests, and XP table.
  - **Club:** People, Items, and Message the admins.
  - **Account:** Log out, last, below a divider.
- At desktop width, the Menu opens as one wide dropdown with the groups in columns. On narrow screens, the same groups show as headed sections inside the hamburger menu. A group with no links the person may use is hidden.
- The Game master and Club admin menus stay separate menus, as today. "Agent access" moves from More into the Game master menu, since only game masters and club admins can use it.
- When the bar wraps to two rows, the rows sit tight together: no empty band beside the brand or the hamburger button, small even padding, and the hamburger button lines up with the other controls instead of sitting tall on its own. The whole bar is as short as it can be at each width.
- Log out moves into the Menu's Account group. The other always-visible items from U32 (club, user, character, approvals) stay visible, and nothing scrolls sideways.
- This changes U27 and U32.

## Round 6: stories from the sixth look (2026-11-12)

From using the build after round 5 (U52–U58) landed. Kept as built: a phone street whose second row is all filler buildings is fine (U52).

**U59 A one-row top bar with a side menu.** As anyone in a club, I want the top bar to always be one row, with a hamburger button on the far left that opens a menu from the side, so the bar never wastes space and every page is one tap away. *(site-wide)*
- The top bar is always one row, at every width.
- The hamburger button is always shown, on the far left. It replaces the "Menu" dropdown (U58). It opens a panel that slides in from the left side of the screen, holding the same groups as the Menu: Character, Town, Map, Club and Account, plus the Game master and Club admin groups for those roles.
- The "West Marches" brand is removed from the top bar. The current club's name takes its place, next to the hamburger button, and still opens the club switcher. The app name can stay in the page title and in the side panel's header.
- As the bar gets narrower, items leave the bar in a fixed order and are reached through the side panel instead, which always lists every page. The order: shortcut labels first (icons stay), then the shortcut icons from the right (Map, Quests, Shops, Character), then the user's name shrinks to their initials chip. The hamburger button, the club name (shortened with an ellipsis if needed), the selected character and the approvals indicator stay in the bar at every width.
- The Game master and Club admin dropdowns leave the top bar; their links live in the side panel.
- This changes U27, U32 and U58.

**U60 Short gaps on the street.** As a player, I want at most two empty buildings between shops, so a big gap in street positions doesn't leave a long empty street. *(shops)*
- Between two shops in a row, and before the first shop, at most two filler buildings appear, however far apart their street positions are. Shops keep their order by position. U65 turns the two into a club setting, with a minimum as well.
- Filler after the last shop still fills the rest of the row (U52), and a second row that is all filler is fine.
- Ties in street position are broken by shop name, then by shopkeeper name (U62).
- This changes how U52 places shops.

**U61 A simpler shop page.** As a player, I want to sell from my inventory card right on the shop page and keep the banner tidy, so shopping is one page and the banner is all about the shopkeeper. *(shops)*
- The shop's symbol sits at the far left of the title row; the shop name stays centred on the page.
- The "Sell to <keeper name>" button and the separate sell page are removed. Each item in the "Your inventory" card (U44) gets its own Sell button, with the price this shop pays, using the same confirm rule as U56: items not marked as junk, or more than the junk quantity, ask to confirm. "Sell junk" (U45) stays on the card.
- "Show description" and "Leave" become icon buttons, each with a tooltip ("Shop description", "Leave the shop") and the same text as its accessible name.
- The shopkeeper's name label (U43) becomes a button. Pressing it shows the keeper's description. The description icon button shows only the shop's description.
- Both open a box in the same spot in the middle of the banner (U43). Only one box shows at a time: opening one closes the other, and pressing the same button again closes it.
- Without JavaScript, both descriptions show in the banner.
- This changes U34, U43, U44, U55 and U56.

**U62 Shop tie-break order.** As a club admin, I want shops with the same street position listed in a predictable order, so the street and shop lists don't depend on hidden details. *(shops)*
- When shops tie, order them by shop name, then by shopkeeper name. Use the same order everywhere shops are listed in order: the street, the shop list for admins, and rotations.
- The shop's internal id is used only as a last resort when name and shopkeeper name are both the same.

**S3 Create an item while adding stock.** As a club admin, I want to create a new catalogue item while I'm adding stock to a shop, so I don't have to leave the stock page to make the item first. *(shops, items)*
- On the add-stock form, next to the item picker, a "New item" button opens a modal with the item form (U42 fields, including the icon). Saving creates the item in the club's catalogue and selects it in the stock form, with nothing else on the form lost.
- The modal follows the same rules as creating an item from the catalogue page. Only club admins can use it.
- Without JavaScript, the button links to the new item page and returns to the stock form after saving.

## Round 7: new features (2026-11-12)

Ideas from the owner while round 6 was being built.

**U63 The app is called Downtime Market.** As a club admin, I want the app to have its own memorable name that says what it is for, D&D clubs whose players spend their loot between sessions, so it is easy to recommend and doesn't clash with names others already use. *(site-wide)*
- Everywhere the app names itself, it says "Downtime Market" instead of "West Marches": the browser tab title, the side menu's header (U59), the sign-in, signed-out and password pages, the design reference page, the MCP server's instructions and OAuth names (A1), the project description, and the README.
- "West Marches" stays where it means the style of campaign, not the app, for example "the West Marches XP table" (M13).
- The sign-in page has a one-line tagline under the name, for example "Spend your loot between sessions."
- The repository, folders and code names do not change.

**U64 Player shops.** As a player, I want my character to sell its junk from its own shop on the street, so other players can buy what I don't need while I'm away. *(player_characters, shops, ledger)*
- A player shop belongs to a character. On the character sheet, the owner, a game master or a club admin can switch "Sell my junk in my shop" on or off. It starts off.
- When it is on, the shop lists every item the character has marked as junk (U45), at the junk quantity.
- A character's shop shows on the street (U47) only while its switch is on and at least one item is listed.
- Another character buys an item at its base value (U8), and the whole price goes to the seller. The sale is instant: coins and the item move straight away, with no approval, and both characters' ledgers show it. The seller's junk mark drops by the quantity sold. The usual buy confirm (U31) and "can't afford" rules apply.
- A player can open their own characters' shops to see what is listed, but can't buy from them.
- Player shops have no rotations or open dates; they are open whenever they show on the street.

**U65 Player shops on the street.** As a player, I want player shops to look different from the club's shops and sit at the end of the street, so I can tell a player's stall from a real shopkeeper. *(shops)*
- Player shops come after all of the club's own shops on the street, ordered by character name. Filler then pads the row as usual (U52).
- A club admin sets three street settings for the club, each a whole number from 0 up:
  - **Minimum empty buildings between shops**, starting at 0: the fewest empty buildings between any two neighbouring shops, of any type.
  - **Maximum empty buildings between shops**, starting at 2: the most empty buildings between any two neighbouring shops, of any type, and before the first shop. This replaces the fixed two in U60. It can't be lower than the minimum; the form says so.
  - **Minimum empty buildings before player stalls**, starting at 1: the fewest empty buildings between the last club shop and the first player stall. Where this is higher than the maximum, it wins for that one gap.
- Between club shops, the empty buildings come from their street positions (U60), then are raised to the minimum or lowered to the maximum. Player stalls have no street positions, so neighbouring stalls get the minimum.
- Each player shop has its own look that is clearly not a club shop: for example a market stall with a striped awning, in one shared colour. The sign shows "<character name>'s stall".
- A player shop's page has no shopkeeper silhouette and no keeper name. Its banner shows the character's name and the stall look, then the table of listed items with Buy buttons, and the buyer's Your inventory card (U44) below.
- A player looking at their own character's shop sees "This is your shop", no Buy buttons, and a link to the character sheet to change what is listed.

## Round 8: stories from the seventh look and new features (2026-11-13)

From using the build after round 7 (U63–U66) and new ideas from the owner.

### Characters

**U67 A fuller character sheet.** As a player, I want my character sheet to hold the details my table uses, so the app can stand in for a paper sheet between sessions. *(player_characters)*
- New fields, all optional: the six ability scores (Strength, Dexterity, Constitution, Intelligence, Wisdom, Charisma), each its own whole-number field; class; species; alignment; pronouns; description; XP; AC; and Perception bonus.
- XP and AC are conveniences that players type. They are not tied to level (U50), the XP table (M13) or equipment.
- Passive Perception shows as 10 + the Perception bonus, with the formula, for example "Passive Perception 13 (10 + 3)". This follows D&D 5e (2014 and 2024): passive checks are 10 + the check's bonus.
- The app says "species", the D&D 2024 term, never "race".
- The Notes, Details and old free-text Stats fields are removed, and their text is dropped. The app hasn't launched, so there is nothing to keep.
- The sheet (U35) shows the new fields in sheet-style boxes: a header with name, level, class, species, pronouns and player; an abilities box with each score and its modifier; a box with AC, passive Perception and XP; and a description box.
- The edit character page looks like the sheet, with the same boxes holding the inputs.
- The edit form shows the saved value of every field beside its input, so a change is clear before saving. Each ability score shows its modifier, and a blank field shows an em dash.
- The character directory (U39, U49) shows class and species to everyone.

**U68 Character slips for drawing tables.** As a game master or club admin, I want to pick the characters at a session and print slips to cut out and draw, so we can make parties at random. *(player_characters)*
- A "Character slips" page for game masters and club admins lists every character in the club with a tick box, then prints a slip for each ticked character.
- Each slip shows the player's name, the character's name, pronouns, passive Perception, level, class and species.
- 12 slips fit on one portrait Letter or A4 page, in 2 columns and 6 rows, with cut lines. More characters continue on more pages.
- Players can print slips for their own characters from the sheet or the slips page.

**U69 Character page tooltips.** As a player, I want every button on the character page to explain what it's for, so I know which one to use. *(player_characters)*
- Each button has a tooltip on hover and keyboard focus, using this wording:
  - Edit: "Change this character's details: name, level, class, ability scores and more."
  - History and Full ledger: "See every change to this character's coins and items."
  - Print item cards: "Print cards for all items, nine to a page, to bring to the table."
  - Print sheet: "Print this character sheet in black and white."
  - Adjust: "Add or remove coins and items, for example loot from a session or a correction."
  - Consume: "Mark items as lost or used up, based on what happened during the session."
  - Hand over: "Give this character to another player."
  - Mark as junk: "Set aside items to sell later, in shops or your own stall."
  - Print card: "Print this one item's card, as a full page or in one spot of a card sheet."
  - Sell my junk in my shop: "List your junk in your own stall on the street for other players to buy."
- New buttons added later get a tooltip in the same style.

### Downtime

**D1 Downtime action points.** As a game master or club admin, I want to award characters downtime action points, so players have something to spend between adventures. *(player_characters, ledger)*
- Game masters and club admins award or remove points for one or several characters, with a note and a date, like coin awards (U14).
- Each character's points show on its sheet. Every award, removal and spend is recorded in the character's history and the club ledger (U48).

**D2 Downtime actions and reward tables.** As a club admin, I want to set up downtime actions, each with a table of weighted rewards, so spending a point gives a fun, varied outcome. *(new downtime area, items, ledger)*
- A downtime action has a name, a description, a cost in points (usually 1), and a table of entries. Example: "Work at a bakery" with 10 entries.
- Each entry has a label, a weight (a whole number from 1 up) and a reward: coins, one or more catalogue items, or nothing. An entry's chance is its weight divided by the table's total weight, and the form shows each entry's chance as a percentage.
- A player chooses an available action for their selected character (U25) and spends a point. The app picks an entry at random by weight, gives the reward straight away, and records it in the ledger.
- A character with too few points can't spend. Only club admins manage actions and tables.
- Downtime is a top-bar shortcut (U58, U59), with its own icon, placed before Map: Character, Shops, Quests, Downtime, Map. It also appears in the side menu's Downtime and money group. As the bar narrows, shortcut icons still leave from the right: Map, Downtime, Quests, Shops, Character.

**D3 The spinning wheel.** As a player, I want picking my downtime reward to be a little game, so spending a point feels exciting. *(downtime)*
- Spending a point shows a wheel with one slice per table entry, each slice sized by its weight and labelled. The wheel spins and stops on the entry the server already picked; the reward then shows.
- The result is decided on the server before the wheel spins, so the animation can't change it.
- With reduced motion turned on, or without JavaScript, the result shows straight away with no spin.

**D4 Requesting downtime action points.** As a player, I want to ask for downtime action points if my game master forgets to award them, so I don't miss out. *(downtime, player_characters)*
- A player asks for a number of points for one or several of their characters, with a note, like map credit requests (M12).
- A game master or club admin approves or declines. Approving awards the points (D1). Pending requests count in the approvals indicator (U24).

**U70 One agenda for rotations.** As a club admin, I want one agenda to plan which quests, shops and downtime actions are available on which dates, so I can see and change a season at a glance. *(shops, quests, downtime)* *(Changed by U171, round 31: sessions now appear on the agenda as one-day markers.)*
- A club admin page shows a calendar-style agenda of what is available when: shop rotations (S2), quest start and end dates (Q2), and downtime action availability.
- Downtime actions have availability dates like quests: a start date and an optional end date. Only actions available today can be spent on (D2).
- From the agenda, an admin can add or change a rotation, a quest's dates, or a downtime action's dates, in a modal, without leaving the agenda.
- The existing rotations pages keep working; the agenda is the main way in.

### Items

**U71 Item rarity with suggested values.** As a club admin, I want to give each catalogue item a rarity and see a suggested value for it, so prices stay consistent. *(items)*
- The item form has a Rarity dropdown: Common, Uncommon, Rare, Very rare, Legendary. It is optional.
- Choosing a rarity shows its suggested value range from the 2014 Dungeon Master's Guide: Common 50–100 gp, Uncommon 101–500 gp, Rare 501–5,000 gp, Very rare 5,001–50,000 gp, Legendary 50,001 gp and up. It is a hint only; any value can be saved.
- Rarity shows in the catalogue and on the item page.

**U72 How many characters own each item.** As a club admin or game master, I want to see how many characters own each item, so I can spot items nobody uses. *(items)*
- Each row of the admin item catalogue shows how many characters in the club own at least one, and the total quantity they hold. Retired items show their counts too.
- It counts characters, not players. Players' read-only item list doesn't show the counts (U17).

**U73 Where can I buy this item?** As a player, I want to see where an item is for sale, so I can seek out what I need. *(items, shops)*
- In both item lists (the admin catalogue and the players' item list), an item for sale right now shows a shop icon button with a tooltip.
- "For sale" means in stock at a club shop that is open today (S2), or listed in a player's stall (U64).
- The button opens a modal listing each shop and stall that has it, with the shop's symbol and name, the price there (the shop's sell price, or the base value at a stall), the quantity available, and a link to the shop. The player's own stall is marked "your stall".

**U74 Stock requests.** As a player, I want to ask the club admins to make something available to buy, so the shops can grow with what players want. *(accounts)*
- From the Club group in the menu, a player sends a free-text stock request as their selected character (U25), for example "I want to be able to buy some super cool armor!"
- It arrives in the admins' inbox labelled "Stock request", and the inbox can be filtered by it. Admins can mark it handled or closed. It has no Give buttons, since nothing is granted. It counts in the approvals indicator (U24).
- Club admins only, like the rest of the inbox (U13).

### Shops

**U75 Shop tidy-ups.** As anyone using shops, I want the shop pages and admin list to be easier to read. *(shops)*
- On the street, each sign sits below its building at every width, for club shops and player stalls alike. This changes U52's wide-screen layout.
- The Manage shops list shows street position, shopkeeper name, sell percentage and buy percentage as columns, so shops can be compared.
- The "Your inventory" card shows item icons (U42), and its Sell buttons are outline buttons, lighter than the red Buy buttons.
- A shop with no shop description shows no description button (as today), and the demo shops all have descriptions so the button can be tried.

### Site-wide

**U77 Small site fixes.** *(site-wide)*
- In the side menu (U59), Log out is pinned to the bottom of the panel like a footer and stays visible while the groups above scroll.
- On the character sheet, the Recent ledger entries box has a little more space above it, and Print sheet leaves the ledger out.
- On the character sheet, the single-card print menu (U57) opens over the page instead of being clipped inside the inventory table.
- Static CSS and JavaScript URLs carry a version or content hash, so browsers load new styles after every update without a hard refresh.
- The app has a favicon that fits Downtime Market, so browsers stop asking for a missing `/favicon.ico`.

## Round 9: stories from the eighth look (2026-11-13)

From using the build after round 8 (U67–U77, D1–D4). Kept as built: the spinning wheel (D3), and "Request downtime points" showing only to players (game masters and club admins award points themselves).

### Characters

**U78 Character sheet layout and centred pages.** As anyone, I want pages to use wide screens well, so nothing is squished or scrolls sideways. *(player_characters, site-wide)*
- On the character sheet at desktop width, Combat and Description sit side by side in one row, and Inventory goes below them at full width, with no sideways scroll bar.
- On wide screens, page content is centred, with even space on both sides, instead of sitting against the left edge. This applies to every page.
- The character directory's columns are, in order: name, species, class, level, player.

**U79 Nicer character slips.** As a game master, I want the character slips (U68) to look as good as they work, so drawing tables feels like part of the game. *(player_characters)*
- Less white space and bigger text: the character's name is large, and the other details are easy to read from arm's length. Still 12 per page in 2 columns and 6 rows.
- A touch of visual flair that suits Downtime Market, for example a thin decorative border, a small emblem or the hourglass mark, and a parchment-style frame that still prints well in black and white.
- "Print slip" from a character sheet leads back to that character sheet, not to the slips page. From the slips page, it leads back to the slips page.

**U80 Track item uses on paper and in the app.** As a player, I want to tick off uses of an item on its printed card and then record them in the app, so potions and other consumables stay accurate. *(player_characters, items, ledger)*
- A printed item card for an item with a quantity above one has a "Used" section: one circle per item, for example five circles for five healing potions, to tick with a pen.
- Players get a "Consume" icon button in the sheet's inventory table, beside Mark as junk and Print card, with the tooltip "Mark items as lost or used up, based on what happened during the session." Players can consume their own characters' items without game master or admin approval. The button opens a confirm modal, for example "Are you sure you want to consume 1 Healing potion?", with a quantity and an optional note. Confirming records it in the ledger as a consume by that player.
- When anyone consumes or adjusts a character's items or coins (Consume, Adjust, or the player's Consume), the form shows that character's recent consumes and adjustments, from the last 30 days, by anyone, with date, who, what and note. This helps avoid recording the same use twice.

### Items

**U81 Pricing guide for everyday goods, and reference items.** As a club admin or game master, I want rarity bands for non-magical goods and nearby prices to compare against, so I price everything fairly. *(items)*
- The rarity dropdown (U71) has two groups. **Magic items**, from the 2014 Dungeon Master's Guide: Common 50–100 gp, Uncommon 101–500 gp, Rare 501–5,000 gp, Very rare 5,001–50,000 gp, Legendary 50,001 gp and up. **Everyday goods**, for non-magical items: Trivial 1–9 cp (a loaf of bread, a torch), Cheap 1–9 sp (a day's rations, a waterskin), Standard 1–10 gp (rope, a shovel), Fine 11–100 gp (a longsword, a riding horse), Luxury 101–1,000 gp (a fine carriage, a small boat), Exotic 1,001 gp and up (plate armour, a warship). A third group, **Special**, is for things that are hard to value, such as deeds, heirlooms and titles; it shows no suggested range.
- Choosing a band shows its suggested range, as today, with its examples.
- The item form shows reference items from the club's catalogue with their prices: items in the same band, and the items closest in value to the value being typed, up to about ten, updating as the value or band changes. There is also a quick search, so a game master can look up "bread" and "bacon" before pricing a sandwich.

### Downtime

**D5 Easier downtime points.** As a player, game master or club admin, I want requesting and awarding downtime points to be quick, so it happens right after a session. *(downtime, player_characters)*
- On the character sheet, next to the downtime points line, the character's owner sees a "Request points" link with the line "Earned downtime during a session? Ask your game master for the points." It opens the request form (D4) with that character picked. Game masters and club admins don't see it.
- Game masters and club admins award points to many characters at once: a list of every character in the club with tick boxes, like the character slips page (U68), with select all and clear, plus the number of points, a note and a date. One click awards them all. This replaces or reworks the D1 award page.

**D6 A themed Downtime page.** As a player, I want the Downtime page to have its own look, as distinct as the shop street (U47) and the quest board (U46), so choosing how to spend my time feels like part of the town. *(downtime)*
- The page looks like a tavern chalkboard of odd jobs: a dark slate board in a wooden frame, with each available downtime action chalked on it, its cost, a short description and its possible rewards. It must feel clearly different from the quest board's pinned parchment notices.
- Each action has a "Take the job" button (spending a point, D2), which opens the spinning wheel (D3) as today. The hourglass from the top-bar icon can appear as a small chalk motif.
- Text stays readable (light chalk text on dark slate with enough contrast), it works on a phone with one job per row, and it prints plainly.

**D7 Downtime rewards in the ledger.** As anyone reading a ledger, I want rewards from downtime to name the action, so I can see where an item or coins came from. *(downtime, ledger)*
- In a character's history and the club ledger (U48), an entry from a downtime reward reads, for example, "Downtime: Work at a bakery", and links to the result.
- The club ledger can be filtered to downtime entries.

### Branding

**U83 A Downtime Market wordmark.** As anyone, I want the app's name to have its own distinctive look everywhere it appears, so Downtime Market feels like a brand. *(site-wide, player_characters)*
- "Downtime Market" uses one distinctive display font, chosen by the owner: IM Fell English SC, an open-licence (SIL OFL) font with the look of an old printed book. It is self-hosted with the app's other fonts, not loaded from a third-party site.
- It is used wherever the name appears: the side menu header (U59), the sign-in, signed-out and password pages (U63), and the item cards. Page text and headings keep their current fonts.
- Each printed item card (U42, U80) has a small "Downtime Market" header at the top in the wordmark font, above the item's icon and name, and it prints well in black and white.

### Initiative

**U82 A UI consistency pass.** As anyone using the app, I want every screen and workflow to look and behave consistently, so the app feels finished. *(site-wide)*
- A separate initiative, like the design overhaul (U33), that goes through every screen and workflow for players, game masters and club admins, at desktop and phone widths: layouts, page widths and centring, spacing, buttons, tables, modals, empty states, tooltips and wording.
- It starts with an audit, with screenshots, of every page and the main workflows (buying, selling, junk, quest turn-ins, downtime, inbox, awards, agenda), and lists the problems found, ranked.
- It fixes them in small pieces, each with before and after screenshots, and keeps the console-error sweep clean.
- It doesn't add features or change how things work, only how they look and read.

## Round 10: stories from the ninth look and new features (2026-11-13)

From using the build after round 9, plus new print designs and public pages. Story numbers continue from U93, D7 and M18. The UI consistency pass (U82) audit did not cover the modal scrolling or the reward table, so U84 and D8 stand.

### Fixes

**U84 Tall modals scroll.** As anyone, I want a modal taller than my window to scroll, so I can reach every field and the Save button. *(site-wide)*
- The shared modal scrolls its body when the content is taller than the window, with the header and footer staying visible (for example Bootstrap's `modal-dialog-scrollable`).
- Checked on every modal that can get tall: agenda event edits (for example the quest "Pelts for the Tanner"), quest and rotation forms, downtime action tables, gives, and sell junk, at desktop and phone widths.

**D8 A clearer reward table when editing downtime actions.** As a club admin, I want each entry in a downtime action's reward table to stand apart, so I can pick out one entry from the next. *(downtime)*
- Each entry is its own bordered block, with its label, weight and chance, and its rewards (coins and items) grouped inside it.

**D9 Downtime ledger entries have no link.** As anyone reading a ledger, I want a downtime entry to just name the action and the result, because the result page spins the wheel again. *(downtime, ledger)*
- This replaces the link in D7. The entry reads, for example, "Downtime: Work at a bakery: Baker's thanks (+5 gp)", with no link. The club ledger filter for downtime entries stays.
- If a result page is still needed anywhere, it shows the stored result without spinning.

**D10 Tabular reward lists on the Downtime page.** As a player, I want each action's possible rewards on the Downtime page (D6) as a small table, so they are easy to read through. *(downtime)*
- Columns: outcome text, reward, and chance. This also shortens the long lists noted in the audit.

### Map

**M19 The map fits on one screen, with coordinates on tiles.** As anyone looking at a map, I want to see the whole map at once and read tile positions at a glance. *(map)*
- At its default zoom, the whole map fits in the window without scrolling, at desktop and phone widths, scaling tiles down as needed.
- Each tile shows its coordinates (column, row) in small text.

### Characters

**U85 A tidy printed character sheet.** As a player, I want the printed sheet to be as tidy as the screen, so it is usable at the table. *(player_characters)*
- The print layout keeps the same box grid, aligned columns and readable text sizes, on one page where possible.
- Tooltips, such as "Print this character sheet in black and white.", and anything else interactive never print. This applies to every printed page.

**U86 Max HP.** As a player, game master or club admin, I want to record a character's maximum hit points, so the sheet holds it with AC. *(player_characters)*
- An optional whole number from 1 up, editable on the sheet-style edit page (U67) by the owner, game masters and club admins.
- Shown in the sheet's Combat box with AC, passive Perception and XP. Current HP is not tracked.

**U87 Character slips as fantasy tickets.** As a game master, I want the slips (U68, U79) redesigned as adventurer's passes, still 12 per page (2 × 6, about 4.25 × 1.8 in each). *(player_characters)*
- Double border and notched corners, with no tear-off stub. A dashed, notched divider splits the slip.
- Main part: "✦ adventurer's pass ✦" across the top; the character's name large in the wordmark font (U83); pronouns; "played by <player>" with the player's name in bold; two centred rows of labelled pills, row 1 Species, Class, Level and row 2 AC, Passive Perc., Max HP (U86); a blank field's pill is left out; "Downtime Market" small at the bottom.
- Right-hand panel: the six ability scores as blocks in a 2 × 3 grid (label, score, modifier).
- Prints in black and white with readable text sizes at 12 to a page.

**U88 Item cards in the slips' style, with separate copies.** As a player, I want printed item cards (U42, U80, U83) to match the slips, and to print one card per item when I want to hand them out. *(player_characters, items)*
- Same size, 2.5 × 3.5 in, and 3 × 3 sheet as today. Double border and notched corners; "✦ downtime market ✦" across the top in the wordmark font; the item's icon, then its name large in the wordmark font; labelled pills for Rarity, Value and Qty (a blank pill is left out); a dashed line, then the description, traits and details; a dashed line, then the "Used" circles (U80, one per item when the quantity is above one); a footer with the owner and print date.
- Players choose "One card per item type" (one card with the full quantity and that many Used circles) or "One card per item" (one card per item owned, each with Qty 1 and a single Used circle). The choice is offered for Print item cards (all) and for a single item's Print card, beside the Full page and Grid spot layouts. Cards fill 3 × 3 sheets, continuing onto more pages.

**U89 Base value in Your inventory.** As a player, I want the "Your inventory" card on a shop page (U44, U61) to show base value, so I can compare it with the price this shop pays. *(shops, items)*
- A "Base value" column (U8, U30) after the item name and before the quantity.

### Items

**U90 Print loot cards.** As a game master or club admin, I want to print a batch of item cards from the catalogue to hand out as loot. *(items)*
- A "Print loot cards" action on the catalogue opens a picker listing catalogue items, each with a quantity box (0 by default) and a search filter.
- The same "One card per item type" or "One card per item" choice as U88, with the U88 card design. The footer says "Loot" and the print date, not an owner.
- Nothing changes in anyone's inventory; the loot is recorded later as usual (awards, gives or agent batches). 3 × 3 per page, continuing onto more pages. Game masters and club admins only.

**U91 Magic item type.** As a club admin or game master, I want each catalogue item to have a magic item type, so wondrous items and the other kinds can be told apart. *(items)*
- An optional field: Armor, Potion, Ring, Rod, Scroll, Staff, Wand, Weapon, Wondrous item, or none for non-magical items. Treasure themes from the 2024 rules are left for later.
- Shown on the item page and the item card (U88) as a pill, and filterable on the catalogue.

### Public pages

**U92 About and Plans pages.** As a visitor, I want pages that explain what Downtime Market is and what it costs, so I can decide whether to use it. *(site-wide)*
- Public pages, outside any club: "About" says what the app is; "Plans" describes a free plan for limited use and a paid subscription for heavier use, to pay for servers and compensate the owner.
- The limits and prices are still to be decided, so they live in one place that is easy to change. No payment processing yet.

**U93 "Built with CodeHerder" footer.** As the owner, I want a small "Built with CodeHerder" note in the footer of the public pages, not club pages. *(site-wide)*
- Easy to remove if the CodeHerder team would rather not be advertised this way.

## Round 11: stories from the tenth look (2026-11-15)

Story numbers continue from U93. U94 replaces the public-only note in U93.

### Site-wide

**U94 A small footer on every page.** As the owner, I want a small footer on every page with copyright and credits, so the app carries its attribution everywhere. *(site-wide)*
- Every page, including club pages, has a small footer: "© 2026 Vaughn Bernard" and "Designed by Vaughn Bernard, built by CodeHerder". On desktop the copyright sits on the left and the credit on the right; on a phone they stack and centre. It stays small (about 12 px, muted text, a hairline rule above).
- "CodeHerder" links to https://codeherder.com/, with a self-hosted copy of the CodeHerder favicon as a small icon beside it (no request to a third-party site). The link text carries the name; the icon is decorative.
- The footer never prints: hidden on printed sheets, slips, item cards, loot cards and the map print.
- The copyright, credit, link and icon live in one footer partial, so they are easy to change or remove. Before release, the owner confirms the CodeHerder team is okay with the credit, link and favicon.
- This replaces the "Built with CodeHerder" note on public pages (U93).

### Items

**U95 Item details in a modal.** As anyone, I want to open an item's details from a small "i" icon beside its name, wherever the name appears, so I can check what an item does without leaving the page. *(items, site-wide)*
- The icon sits beside the item name in the shared item-name partial, so it appears in shops and stock, Your inventory, the character sheet, quests, downtime rewards, the ledger, consume, junk and sell confirms, the catalogue and the print pickers. The name itself is not a link.
- The modal shows the item's icon, name, rarity, magic item type (U91), value, description, traits and details, and for game masters and club admins the GM-only details (U96). It opens in the shared modal, and the item page is its plain fallback without JavaScript.
- The icon has a label such as "Details for Healing potion", is reachable by keyboard, and opening it does not trigger the row's other actions (for example selecting or buying).

**U96 GM-only item details.** As a game master or club admin, I want a private section on an item for secrets, such as a curse, so players only see what their characters know. *(items, agent_access)*
- An optional "GM-only details" text field on each catalogue item, edited on the item form.
- Only game masters and club admins see it: on the item page, in the item modal (U95), the edit form and the catalogue. Players never see it anywhere, including the modal, printed item cards and loot cards, shop and inventory pages, and responses to players.
- A game master's agent can read and propose the field like other item fields (A5). Everything else about an item is visible to players.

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

## Round 14: stories for features that were built without one (2026-11-20)

These features shipped in the week of 2026-11-13 to 2026-11-20 without a written story. Each story below describes what the build does today, so the next round can check it and change it.

### Character sheet

**U115 See my XP progress and when I can level up.** As a player, I want my character sheet to show how far my XP is toward the next level, and tell me when I have enough XP to level up, so I know when to update my character. *(player_characters)*
- Under XP the sheet shows slim progress, for example "6,500 / 14,000 XP to level 6", using the standard 5e XP thresholds.
- At level 20, or at the top XP threshold, it shows "Max level" instead.
- When the saved level is lower than the level the XP earns, a "Level up ready" badge appears and links to the edit form. The sheet never changes the level by itself.
- When XP is blank, nothing new shows.
- The progress bar and the badge link do not print.

**U116 New characters start with blank ability scores.** As a player, I want the six ability scores to start blank on the new-character form, so the app can tell whether I chose them. *(player_characters)*
- The new-character form starts Strength, Dexterity, Constitution, Intelligence, Wisdom and Charisma blank. This is the same for players and for game masters or club admins creating a character for someone else.
- Players enter any score they want. A blank score shows "—" on the sheet, the edit form and the slips, and no modifier is shown for it.
- Characters made before this change keep their saved values, including 10s; those are treated as chosen.
- A "Set your ability scores" row appears on the Ready card while any score is blank, linking to the edit form, and disappears once all six are set.

**U117 Sell junk from the character sheet.** As a player, I want a "Sell junk" button on my character sheet that asks which shop to sell in, so I can clear junk without walking the street first. *(player_characters, shops)*
- The button acts for the selected character. It opens a modal that lists the club's open shops in street order. Picking one continues into that shop's junk selling modal from U45.
- If only one shop is open, it goes straight to that shop's junk selling modal. If no shop is open, the modal says "No shops are open right now."
- Everything else follows U45 and U56: nothing sells until the player confirms.
- The button only shows when the character has at least one item marked as junk.

### Club home

**U118 A session desk for game masters and club admins.** As a game master or club admin, I want my club home page to show what is waiting for me and what to do after a session, so I do not have to open each page to find out. *(accounts)* *(Changed by P26, round 33: "After the session" shows the wrap-up checklist with Done states, and a "Before the next session" block is added.)*
- The club home page shows a desk with three sections: "Waiting for you", "After the session" and "My character dashboard".
- "Waiting for you" uses the same pending approvals as the rest of the app, so the counts match the approvals page.
- Players without a game master or admin role see their player dashboard as before.
- A game master or club admin who has no character of their own is sent to the desk instead of an empty player dashboard.
- The layout works on a phone first.

### Shops

**S13 Closing soon ribbons.** As a player, I want shops that are about to leave the street to say so, so I can buy before they close. *(shops)*
- A shop leaves the street on the latest close date of its open rotations. If any open rotation has no close date, the shop never leaves.
- "Closing soon" means the leave date is within 3 days, counting the leave date itself.
- A club shop on the street shows its leave date as visible text, for example "Open until 18 Dec". It does not depend on hover.
- In the last 3 days the shop also shows a "Closing soon" ribbon saying how long: "Last day" on the leave date, otherwise "<n> days left". Player shops never show either.
- The shop page shows the same line whenever the shop has a leave date, not only in the last 3 days.
- Dates use the house format, for example 24 Nov 2026. The year is shown only when it is not the current year.

**S14 Switch shops from the shop banner.** As a player, I want a shop picker in the shop banner, so I can move to another open shop without going back to the street. *(shops)*
- The picker sits next to "Leave" and lists the club's open shops in street order. The current shop is marked.
- Picking a shop swaps the page in place and keeps the scroll position. The acting character does not change.
- Each choice is a real link, so the picker also works without JavaScript. Back and Forward restore the shops visited.

**S15 Compare the price before I buy.** As a player, I want the buy confirmation to show how the price compares with the item's base value, so I can judge the deal. *(shops)*
- The modal shows the base value, the shop's sell percentage, and the price I pay.
- The percentage is the stock's own override when it has one, and the shop's default otherwise. The price is base value × percentage ÷ 100.
- It also shows the difference from base, for example "vs base: -2 gp" or "+5 gp".

**S16 A General Store on every new street.** As a player, I want every new club to start with a General Store run by Mabel Packwell, so I can buy and sell basic gear on day one. *(shops, items)*
- Keeper: Mabel Packwell (a halfling grocer).
- Sells at 100% of base value, buys back at 75%.
- Stocks every item from the 2024 PHB Adventuring Gear table plus ammunition (Arrows, Crossbow Bolts, Firearm Bullets, Sling Bullets, Needles), with unlimited quantity.
- Does not stock weapons, armor, tools, or magic items (Potion of Healing, Spell Scrolls are excluded).
- All stock rows have no quantity limit and no price overrides.
- The shop sits in an "Always open" rotation, so it shows on the street.
- Uses the general store building, the halfling grocer silhouette, and street position 0 (first on the street).
- The demo club has the same General Store beside its other shops.
- A management command `seed_general_store --club <slug>` adds the shop to an existing club.
- The command is idempotent and only runs when asked; a shop an admin deleted never returns on its own.
- Items a club already has (e.g., Ink (1 oz), Parchment (10 sheets)) are not changed, and no duplicate by name appears.
- If a shop named "General Store" already exists, the seeder skips it entirely.

### Quests

**Q5 Turn-in feedback and a preview of the reward.** As a player, I want to see what a quest pays before I turn it in, and to get a clear result after, so I know it was worth it and that it worked. *(quests)*
- The turn-in card lists the quest's reward (coins and items) under the requirements. It is hidden when the quest has no reward.
- After a turn-in, the player returns to the quest board, which refreshes by itself. A toast names the character, the quest and the reward.
- Without JavaScript, the player goes to the quest page and sees the usual message.

### Downtime

**D11 Replay the wheel, with some extra flair.** As a player, I want to watch my downtime result again and feel the near misses, so the spin is fun without changing the result. *(downtime)*
- The result modal has a "Spin again" button. It replays the wheel animation with the same stored result. It never rolls again.
- Slices the wheel nearly landed on glow briefly. Particles burst from the wheel's center when it stops.
- A sound toggle is off by default. The page remembers the choice in the browser.
- With no JavaScript, or with reduced motion, the result shows straight away.

### Site-wide

**U119 Support link in the footer.** As a visitor or player, I want a small link in the footer to support the app, so I can chip in if I want to. *(accounts, site-wide)*
- The standard footer, on public, club and sign-in pages, has a "Buy me a coffee" link to ko-fi.com.
- It is a plain link with an inline icon. It does not load the Ko-fi widget, because the content security policy blocks that script and image.
- The link is fixed in the page template, on purpose. The site admin does not set the address or turn it off. This is the donate button U11 asks for.

### Agent access

**A8 Agent tokens expire, and every use is logged.** As a game master, I want my agent's access token to expire, and as a site admin I want a log of what happened to each token, so a lost token stops working and I can see how it was used. *(agent_access)*
- A new token expires after `AGENT_TOKEN_EXPIRY_DAYS` days. The default is 365, and the setting can be changed.
- An expired token is refused and the refusal is logged.
- A log records each token's creation, use, revocation and expiry.
- The connections list shows an "Expires" column and an Active or Expired badge.
- The site admin can search and filter the log in Django admin.

### Site admin

**U120 Create a club with its first admin.** As the site admin, I want to create a new club and its first club admin in one step, so a new group can sign in and start using the app on day one. *(accounts, character_options, starting_equipment, shops, map)*
- Only the site admin sees the "New club" form. It asks for the club name, an optional slug, the first admin's email, and an optional display name for them.
- If the slug is left blank it comes from the name. A slug that another club already uses is refused with an error on the form.
- The new club is seeded with the XP table, the species, classes and backgrounds, the default item catalogue, an active "2024 D&D Default" starting equipment template, and a General Store run by Mabel Packwell. It gets no characters, quests, maps, downtime actions or messages. The game master creates those.
- The first admin is the email address typed, saved in lower case and matched without regard to case. Their email is also whitelisted for the club, so they can sign in.
- If no account has that email, the app creates one with a random temporary password. The "Club created" page shows the password once and the page is never cached. The app sends no email, so the site admin hands the password over. On first sign-in the person must choose their own password (U18).
- If an account with that email already exists, for example from another club, the form first says "This email already has an account." It explains that the person will become an admin of the new club and that their password will not change. Nothing is created yet. The site admin can change the email, or press "Create club" again to go ahead.
- After the site admin goes ahead, that account is not changed and no password is shown. The "Club created" page says "Existing user. Their password is unchanged." The person becomes a club admin of the new club and signs in as before.
- The club, the seed data and the admin are created together. If anything fails, none of it is kept.
- A lost temporary password is reset the same way as any other (U19).

**U121 Dashboard button in the top bar.** As a player, I want a Dashboard shortcut in the top bar that takes me back to my club's dashboard, so I can always reach it without opening a menu. *(accounts, site-wide)*
- The Dashboard button sits first among the icon shortcuts, before Character, Shops, Quests, Downtime, and Map.
- It shows for every signed-in club member, in the top bar and in the side menu's Home group.
- It is marked as the current page when the player is on the dashboard, and also for game masters and club admins on the club home page (which they see instead of the dashboard when they have no selected character).
- At wide widths it shows its icon and label. As the bar narrows, the labels drop first. Then the icons leave from the right: Map, Downtime, Quests, Shops, Character. Below 400 px only the Dashboard icon shows. The Dashboard icon never leaves.
- The character picker cuts a long character name short with an ellipsis. On a phone the club name is cut short, not hidden. The top bar never scrolls sideways, from 320 px to wide screens.
- Every shortcut keeps its tooltip and aria-label.
- This changes U32 (the club name, player name, character picker and approvals indicator must stay visible at 390 px) and U61 (the top bar is one row, never wraps).

## Round 15: item notes (2026-11-20)

### Character sheet

**U122 Notes on my inventory items.** As a player, I want to record my own notes on the items in my character's inventory, so I can add my own info to items I have gathered and remind myself about things concerning them. *(player_characters, items)*
- A row with a note shows a note pill under the item name: the start of the note on one line, with "…" if it is cut off. Clicking the pill opens the note as a pop-up — the existing edit form for the owner, read-only for a game master or club admin — and works as a plain page without JavaScript. A row without a note keeps the "Add note" button for the owner.
- A note belongs to one character and one item, like a junk mark (U45). A stack of three potions has one note, not three.
- Only the owner of the character can add, change, or clear a note. A game master or club admin who is not the owner sees the note on the sheet but cannot edit it. This matches who can see the inventory (U19).
- Saving an empty box clears the note. A note can hold up to 1,000 characters of plain text. The app shows line breaks and never runs HTML in a note.
- Notes are the player's own text. They never touch the ledger or the item catalogue, and no other character or club ever sees them.
- Buying, selling, consuming, or moving items does not change a note. If the character no longer has the item, the note is hidden. If the character gets that item again, the note comes back.
- The form works as a plain page without JavaScript, like the other inventory actions.

**U132 Choose Starting Equipment.** As a player, I want to pick one option for each starting equipment choice group when my character is created, so I get the gear I want for my class and background. *(player_characters, starting_equipment, ledger)*
- After saving a character whose active template has choice groups, the player is sent to the choices page and must pick one option per group before any gear is granted.
- Templates without choice groups skip the step and grant the default pick immediately.
- The picks, fixed items, and coins arrive in one ledger entry noted "Starting equipment".
- Reloading or resubmitting cannot grant gear twice; `starting_equipment_claimed` tracks the grant.
- A player who leaves can finish later from the character sheet via the "Choose starting equipment" link.
- Only the character owner, a game master, or a club admin can submit the choices.
- On success the player is sent to the gear reveal (`characters:starting_reveal`).

**U124 See my starting gear revealed.** As a player, I want to see my starting equipment revealed item by item with my starting coins counting up before my sheet opens, so claiming gear feels rewarding. *(player_characters, starting_equipment, ledger)*
- After the choices step (or straight after creation when there are no choices), the player lands on the gear reveal page (`characters:starting_reveal`).
- The reveal shows each granted item one at a time from the saved "Starting equipment" ledger entry, then counts the starting coins up from zero.
- It never rolls or changes anything: it only shows the stored entry, so reloading changes nothing.
- With `prefers-reduced-motion` on, everything shows at once and there is no auto-advance.
- A Skip link jumps straight to the sheet, a Replay button re-plays the reveal, and a screen reader hears the result in an aria-live region.
- When the reveal ends, the character sheet opens.

## Round 16: stacked items (2026-11-20)

A **stacked item** is sold in bundles but owned and used one unit at a time: parchment by the sheet, rope by the foot, arrows by the arrow. Each character holds one pool of units per stacked item. A stacked item is not a container: it never opens into other items.

Rules for every story in this round:

- Units are whole numbers, at least 1. Using the last unit removes the item from the inventory.
- A character has one inventory row per stacked item. Two stacks of the same item are one stack, so combining is automatic and there is no split or combine button.
- Every consume, sell, and set-aside action takes a unit count, up to the number owned.
- There are no trades or transfers between characters (see Decisions), so units never move from one character to another.

### Items

**U123 Define a stacked item.** As a club admin, I want to mark a catalogue item as stacked, with a unit name (sheet, ft, arrow), a value, and the number of units that value covers, so one item can be sold in different bundle sizes. *(items)*
- Example: "Parchment" has the unit "sheet" and a value of 1 gp for 10 sheets. "Rope" has the unit "ft" and a value of 1 gp for 50 ft. "Arrows" has the unit "arrow" and a value of 1 gp for 20 arrows.
- An item is either a container (U109-U112) or stacked, never both.
- Changing the value or the unit count changes future prices only. Nobody's unit count changes.

**U124 Turn an existing item into a stacked item.** As a club admin, I want to convert an existing catalogue item to a stacked one, so I do not have to recreate parchment and rope. *(items, player_characters)*
- Characters who own the item keep their quantity, now counted in units. The admin enters how many units one old item is worth, and the quantities are multiplied once, in one step.
- The conversion adds one ledger entry per affected character, with a note, and is refused if it would fail for any of them.

### Shops

**U125 Sell stacked items in bundles.** As a club admin, I want to stock a stacked item in a shop as one or more bundle lines, each with its own bundle size, stock, and optional price override, so a shop can sell arrows in bundles of 5 and bundles of 100. *(shops)*
- Each bundle line is its own shop line with its own stock count or "unlimited" (U9).
- The default price for a bundle is the item's value scaled to the bundle size, times the shop's sell percentage (S1), rounded up to whole copper in the shop's favor. A price override on the line still wins.
- Two bundle lines of the same item in one shop must have different bundle sizes.
- A shop line shows the bundle, for example "bundle of 100 arrows".

**U126 Buy a bundle and get its units.** As a player, I want buying one bundle to add all its units to my character's inventory, in the same row as any units I already have, so my arrows are one pile. *(shops, player_characters, ledger)*
- Buying a bundle of 5 and then a bundle of 100 gives 105 arrows in one row.
- Players buy whole bundles only, not part of a bundle (C2, C3 still apply to bundle stock).
- The ledger entry says the units bought, for example "bought 100 arrows".

### Characters

**U127 See units.** As a player, I want inventories, shops, ledger lines, and cards to show units with the unit name, for example "40 ft Rope", so I always know how much I have. *(player_characters, shops, ledger, items)*
- A printed item card shows the total units the character holds (U6).
- The note on an inventory row (U122) belongs to the item, not to a unit.

**U128 Use up units.** As a player, I want to consume any number of units of a stacked item, with a note, so my inventory matches what happened in play. A game master can do the same (U7). *(player_characters, ledger)*
- Example: consume 10 ft of a character's 50 ft of rope. The character keeps 40 ft.
- The player cannot consume more units than the character has.
- Consuming the last unit removes the item from the inventory. Its note hides and comes back if the character gets the item again (U122).

**U129 Sell and set aside units.** As a player, I want to set aside and sell any number of units, so someone with 500 ft of rope can sell 400 ft they do not need. *(shops, player_characters)*
- Setting aside uses the junk mark (U45) with a unit count. It is capped at the units owned.
- A shop that buys the item pays `floor(value × units sold × buy percentage ÷ the units the value covers)`, worked out once from the total units sold, never per unit. Selling in pieces never pays more than selling all at once.
- The confirm modal shows the units and the exact coins (S15).
- A player stall (U64) can list a number of units. Units sold from a stall leave the character's stack, and bought units join the buyer's stack.
- A bundle bought at a shop and sold straight back never earns a profit, as long as the shop's sell percentage is at least its buy percentage.

**U130 Award and adjust in units.** As a game master or club admin, I want to give and take units in manual adjustments, and have container drops, quest rewards, and agent batches use units too, so a character can find 3 more sheets of parchment in play without a whole bundle. *(player_characters, ledger, quests, agent_access)*
- Adjustments (U14) and awards record the unit count and a note, as new ledger entries.
- A container slot or quest reward can give any whole number of units, for example "2 sheets".
- The agent's item search shows each stacked item's unit name and the units its value covers (A2).

**U131 Quests take units.** As a player, I want a quest to ask for a number of units, such as "20 sheets of parchment", so stacked items work with quests like any other item. *(quests)*
- A turn-in uses up the units (the quest rules in Decisions still apply: all or nothing, only once the character holds everything).

## Round 17: club admins and game masters on the People page (2026-11-21)

Today a club admin can tick "Game master" when adding a person, but there is no "Club admin" box, and the People page shows roles without letting anyone change them. A new club starts with one admin, and adding a second one means using Django admin. These stories fix that.

Rules for both stories:

- Club admin and game master stay two separate permissions in a club (see Roles and permissions). A person can hold neither (a player), either, or both.
- Roles belong to one club. Changing them in one club never changes another.
- Only a club admin of that club can add people or change roles there. The site admin can do both in any club.
- The app still sends no email (round 20 changes this).

**U133 Add a club admin.** As a club admin, I want to tick "Club admin" as well as "Game master" when I add a person, so a co-organiser can manage the club from their first sign-in, without the site admin or Django admin. *(accounts)*
- The add-person form (U1) gets a "Club admin" checkbox next to "Game master". Both can be ticked together. With neither ticked the person is a player.
- Short help text under each box says what the role does: a club admin manages members, items, shops, and the inbox; a game master runs games and awards loot.
- Everything else about adding a person stays the same: a new account gets a one-time temporary password (U18), an existing account is only added to this club, and an email already in the club gets the "already a member" notice.
- The People page already shows a badge for each role, so a person with both roles shows both badges.

**U134 Change someone's roles.** As a club admin, I want to turn "Club admin" and "Game master" on or off for a member on the People page, so a player can be promoted later and one person can hold both roles. *(accounts)*
- Each member's row gets a "Roles" action that opens a modal with the two checkboxes and a Save button. It uses the same modal style as the other row actions (U19).
- A club must always have at least one club admin. Unticking the last club admin is refused with a clear message, so the last admin cannot demote themselves or be demoted.
- Changes apply on the person's next page load. They are not signed out.
- Removing a role never removes a person's characters, items, or ledger. Only what they are allowed to do changes.
- The password reset rules (U19) do not change.
- Each role change shows a confirmation message to the admin who made it.

## Round 18: player progress and quest hints (2026-11-21)

**U135 See my level progress and latest awards on the dashboard.** As a player, I want my dashboard to show my XP progress and the last things my game master gave me, so I know when to level up and what I got. *(accounts, player_characters)*
- The header shows slim XP progress, for example "6,500 / 14,000 XP to level 6", or "Max level", using the same rules as U115. A "Level up ready" badge links to the edit form. Blank XP shows nothing new. XP stays a tracker the player edits; no game master page changes it.
- A "Latest awards" card lists up to 5 recent awards (coins, items, downtime points), newest first, with date and note. It is hidden when there are none. Nothing here prints.

**U136 See my quest progress on the board.** As a player, I want each quest notice to show how many of each required item my selected character has, so I know what is left without opening every quest. *(quests)*
- Each requirement shows "have of need", for example "2 of 3 Wolf pelt". A short quest shows "1 more" and a slim bar. A ready quest keeps its "Ready to turn in" stamp.
- Without a selected character, no progress shows. Print Session Pack output does not change.

**U137 Warn before selling an item a quest needs.** As a player, I want a warning when I sell an item that a live quest still needs, so I do not sell quest items by mistake. *(shops, quests)*
- In the shop "Your inventory" table and in the sell confirm modal, an item needed by a live quest that the selected character has not finished shows "Needed for: <quest name>". The confirm modal adds a warning line.
- Selling still works. The warning never blocks it.

## Round 19: play sessions, character death and archiving (2026-11-21)

Two new epics. The first adds play sessions to the club. The second lets a character die or be archived without losing its history.

Rules for every story in this round:

- Everything belongs to one club (U12). Nothing here sends email.
- Attendance and death are recorded per character, like map visits. RSVPs are per player (round 25).
- Nothing is deleted. Dying and archiving never remove a character's items, coins, ledger lines, or map credit.

### Play sessions

A **play session** is one scheduled game night. The club keeps a calendar of them and a record of who came.

**P1 Schedule a session.** As a game master or club admin, I want to add a play session to the club calendar with a date, a start time, an optional end time, a title, and notes, so players know when we play. *(sessions)* *(Changed by P23, round 28: a session no longer has a game master.)*
- A session has an optional location (a table, a Discord channel, a link).
- I can change or cancel a session. A cancelled session stays on the calendar, marked cancelled, so nobody turns up.
- A session in the past can still be edited, to fix its record.
- Dates and times are entered and shown in the club's time zone (P11).
- After I schedule a session, the success message has an "Add another session" link to the new-session form.

**P2 Repeat sessions.** As a game master or club admin, I want to make a session repeat weekly or every two weeks, so I do not add every Friday by hand. *(sessions)* *(Removed by P12, round 25.)*
- Repeating makes a set of ordinary sessions. Changing or cancelling one does not change the others, and I can cancel the rest of a set in one step.

**P3 The session calendar.** As a player, game master, or club admin, I want a calendar page showing the club's sessions by month, with an upcoming list on phones, so I can see when we play next. *(sessions)* *(Changed by P23, round 28: the calendar no longer shows a game master.)* *(Changed by U171, round 31: the agenda now shows sessions.)*
- Each day shows its sessions: title, time, and how many characters said yes.
- The club home page shows the next session (P4).
- The page offers a link that adds the club's sessions to a phone or desktop calendar app, read-only, that works without signing in to this site. Anyone holding the link can read the schedule, so an admin can reset it.
  - The feed asks calendar apps to refresh about once a day (`REFRESH-INTERVAL` and `X-PUBLISHED-TTL`, one day). Apple and Outlook follow this hint. Google Calendar ignores it and refreshes on its own schedule.
- Admins and game masters get an "Add session" button at the top of the page. On a wide screen, the day number of today and each later day opens the new session form with that date filled in.
- This calendar is separate from the availability agenda (U70), which plans shops, quests, and downtime actions. The agenda now shows sessions (U171).

**P4 Say I'm coming.** As a player, I want to say yes, maybe, or no to a session with one of my characters, so my game master knows who to plan for. *(sessions, player_characters)* *(Replaced by P13, round 25: answers are per player.)*
- I answer for a character, because attendance is per character. If I do not pick one, the selected character is used (U25).
- I can change my answer until the session starts. After that only a game master or club admin can.
- Sessions have no seat cap. Every "yes" counts.
- I see my own answers on my dashboard and my sheet.

**P5 Who is coming.** As a game master, I want to see each session's answers, with the players who have not answered, so I know the table before we start. *(sessions)* *(Changed by P14, round 25: the list shows players.)* *(Changed by P25, round 31: replaced by a single Answers card with player groups and one Answer for someone form.)*
- The list shows each character's name, level and class, with the player's name.
- A GM or club admin can answer for someone, so a player who tells me at the table counts.

**P6 Take attendance.** As a game master, I want to record who actually played, character by character, so the club has a true record. *(sessions, player_characters)* *(Changed by P15, round 25: the game master picks characters at the table.)*
- The attendance page starts from the "yes" answers and I can tick or untick anyone, including characters who never answered.
- A character is either "played" or not. Only characters that played count in P7 and P8.
- Attendance can be corrected afterwards. Each correction is recorded with who changed it and when.
- A dead or archived character (U138-U147) is never offered for new attendance.
- An ended session keeps characters who already have an attendance row.

**P7 Attendance history.** As a player, I want my character's sheet to list the sessions it played, with dates, so I can see its adventures. *(sessions, player_characters)*
- The list shows date and title. It links to nothing private.
- A club admin or game master sees the same list for any character.

**P8 Attendance report.** As a club admin, I want a report of how many sessions each character and each player has played in a date range, so I can see who is active and who has drifted. *(sessions)*
- Players are counted across all their characters. A player who brought two characters to one session counts as one session of attendance for the player.
- The report exports as a CSV.

**P9 Downtime points for attending.** As a club admin, I want to choose whether finishing attendance awards downtime action points (D1), and how many, so showing up is rewarded without extra work. *(sessions, downtime, ledger)* *(Changed by P27, round 33: the attendance award note uses the house date, for example "Attended Ruins of Karth on 26 Nov 2026".)*
- A club setting: no award (the default), or a number of points per character that played.
- Confirming attendance for the first time awards the points, once, with a note naming the session. Correcting attendance later adds or removes only the difference.
- Awards use the same ledger as D1, so they show in the character's history.

**P10 Session notes.** As a game master, I want to write a short recap on a session after it happens, so the club has a record. *(sessions)*
- Players see the recap on the session page. A separate GM-only note never shows to players, like location notes on the map.

**P11 Club time zone.** As a club admin, I want to set my club's time zone, so session times mean the same thing to everyone, wherever they are. *(accounts, sessions)*
- A club has one time zone, chosen from the standard list. A new club starts with the site's default, and the site admin's "new club" form can set it.
- Sessions (P1) store an exact moment and show it in the club's time zone, including daylight saving changes. The calendar feed (P3) carries the same moment, so a phone shows it in the viewer's own time.
- Changing the time zone later keeps each session's moment, so sessions can shift on the clock. The form warns about this before saving.
- Other dates in the app (ledger, awards) are unchanged.

### Characters: death and archiving

A character can be **dead**, which is part of its story and keeps it visible. A character can be **archived**, which only tucks it out of the way. They are separate: a dead character is not archived unless someone also archives it, and an archived character is not dead.

**U138 Mark a character dead.** As a player, I want to mark my character as dead, with the date it died and an optional note on how, so the club and its shops know. *(player_characters)*
- The date defaults to today and can be set to an earlier session date (P1). It cannot be in the future.
- A game master or club admin can mark any character dead and set the same fields.
- The note is shown to anyone who can see the character.
- Marking dead writes one history entry with who did it and when, so it is never a silent change.

**U139 Take it back.** As a game master or club admin, I want to undo a death, so a mistaken click or a resurrection in the story puts the character back in play. *(player_characters)*
- Players can undo only a death they marked themselves, and only within one day, to fix a slip. Otherwise a game master or club admin does it.
- Undoing clears the date and note, and is recorded in history. It does not give anything back that happened while the character was dead.

**U140 A dead character cannot buy.** As a club admin, I want a dead character to be unable to buy, so the dead do not shop. *(shops, player_characters, ledger)*
- A dead character cannot buy at a club shop or at a player stall (U64), cannot spend downtime points (D2), and cannot turn in items to a quest (Q1).
- The buy button is replaced by a short reason, for example "Aria Windrunner died on 2026-11-14".
- The server refuses these actions even if someone sends the request by hand, and nothing changes.
- A game master or club admin can still give and take items and coins by manual adjustment (U14), for example to settle an estate.

**U141 A dead character can still sell.** As a player, I want my dead character to keep selling its junk, so its things still earn coins for the club's economy. *(shops, player_characters)*
- A dead character can set items aside as junk (U45), sell junk to club shops, and keep its player stall open (U64), including receiving payment when others buy.
- A dead character's coins and items stay on its sheet and in reports.
- Coins that a dead character earns, from junk sales or from its stall, keep going to that character. They collect on its sheet and cannot be spent, because a dead character cannot buy (U140). A game master or club admin can still adjust them (U14).
- A dead character cannot make new claims, such as starting equipment or map credit requests (M12), and cannot be sent into a party for a new session (P6).

**U142 Show the death on the shop.** As a player browsing the street, I want a dead character's stall to show clearly that its owner has died, so I understand why it is still there. *(shops, player_characters)*
- The stall's banner shows a marker such as a tombstone, "In memory of <name>", and the date it died. The shopkeeper silhouette gets a sombre look.
- The stall otherwise works as before for buyers (U64, U65).
- The marker shows wherever the stall appears: the street, the shop page, and any list of player shops.

**U143 Show the death on the sheet.** As a player, I want a dead character's sheet and list entries to show a clear "Died <date>" badge and the note, so nobody mistakes it for a living one. *(player_characters)*
- The badge shows on the character sheet, the character list, the top-bar character picker, and printouts (U35).
- Dead characters sort after living ones in pickers, but stay selectable (U25), so the owner can still reach them to sell junk.
- A club admin can filter the character list to "living", "dead", or "all".

**U144 Archive a character.** As a player, I want to archive a character I am done with, so it stops cluttering my lists. *(player_characters)*
- An archived character disappears from the character list, the top-bar picker, the street, party pickers, the map, and attendance (P6). Its player stall closes and leaves the street.
- A game master or club admin can archive any character. A player can archive only their own.
- Archiving is allowed for living or dead characters. If the selected character is archived, the app chooses another of mine, or none.
- Archiving writes a history entry. Nothing else changes: items, coins, ledger lines, and map credit stay as they are.
- Archived characters never act. No buying, selling, spending, turning in, or awards, until they are unarchived. Manual adjustments by a game master or club admin are still possible, with a visible warning.

**U145 The archive screen.** As a player, I want one screen listing my archived characters, so I can find one and bring it back. *(player_characters)*
- It shows each character's name, class and level, the date it was archived, and whether it died (and when).
- Each row has an "Unarchive" button. Unarchiving returns the character to every list. A character that was dead stays dead.
- If the character was shopping, its stall comes back closed, not open, so a reopened stall is a deliberate choice.
- Game masters and club admins see every archived character in the club, with the owner's name and a filter by owner.
- The archive screen is linked from the "More" menu and the character list, so it is findable but out of the way.

**U146 Archive and death for agents and approvals.** As a game master, I want my agent and the approvals inbox to respect dead and archived characters, so a batch of awards is not applied to a character that cannot receive it. *(agent_access, ledger)*
- Agent character lookup marks each character as living, dead, or archived. Archived characters are left out of searches unless asked for.
- A proposed batch (A3) that names an archived character is held back with a clear warning on the review page until I fix or confirm the line (A4). A dead character can still receive awards through a game master's confirmation.
- Pending requests (D4, M12, U13) from a character that is later archived stay visible to approvers, marked archived, and can still be answered.

**U147 Death and archive in the history and reports.** As a club admin, I want deaths, archives, and unarchives to show in the club's history and in a "Fallen" list, so the club has a record. *(player_characters, ledger)*
- Every change (U138, U139, U144, U145) is one history entry with who, when, and the note.
- A "Fallen" page lists dead characters with the date, owner, and note, newest first, including archived ones. Players can see it too.
- The Fallen page can show each character's sessions played (P7), once sessions exist.

## Round 20: email (2026-11-21)

Until now the app sent no email (see Decisions). This round adds email through Resend, a transactional email service reached over HTTPS, because DigitalOcean blocks the usual mail ports. The club has about 20 players and plays about once a month, so volume is tiny: a few dozen emails a month.

Rules for every story in this round:

- The app never runs a mail server. It sends through the Resend HTTPS API only.
- Email is a convenience, never a requirement. Every flow that works today (an admin hands out a temporary password, an admin resets a password) keeps working when email is off or fails.
- Emails are plain, short, and work as text. No tracking pixels and no tracked links.
- An email never contains a password in clear text. It carries a one-time link instead (E2, E3).
- Everything is per club where it makes sense (U12). A person in two clubs gets each club's emails separately, marked with the club's name.
- The Resend key lives only in the server's environment, never in the code, the database, or the logs.

### Foundation

**E1 Send email.** As a site admin, I want the app to send email through Resend, so the other stories can use it. *(core, config)*
- Settings come from the server environment: the Resend API key, and the "from" address. The reply-to is set per club by the app (E10), never by the server environment. With no key set, the app logs emails to the console as it does today and never fails because of it.
- The "from" address is on a domain verified in Resend, for example `Downtime Market <noreply@mail.downtimemarket.com>`. The site admin does the DNS setup once, and the README says how.
- Every email goes through one place in the code. It sends in the background, so a slow or failing Resend never makes a page slow or fail. A failed send is retried a few times, then marked failed.
- A site admin command sends a test email to an address, and says plainly whether the key and domain work.
- Tests use no network.

**E2 See what was sent.** As a club admin, I want a page listing emails the app sent for my club, with who, what kind, when, and whether it was delivered, failed, or bounced, so I know when someone did not get theirs. *(core, accounts)*
- Each row shows the recipient, the kind (welcome, password reset, session reminder), the time, and the status. It never shows the body or any link.
- A failed or bounced row has a "Show them the link instead" button where it makes sense (E3, E4), so the admin can hand it over by hand.
- Resend tells the app about delivery, bounces, and complaints through a signed webhook. The app checks the signature and ignores anything else.
- Addresses that bounce hard or mark an email as spam get a "do not email" flag, so the app stops sending to them. A club admin can clear the flag.
- Old rows are dropped after 90 days.

### Accounts

**E3 Welcome email with a sign-in link.** As a club admin, I want the person I add to get an email with a one-time link to set their own password, so I do not have to message them a password. *(accounts)*
- The add-person form (U1, U18) gets an "Email them a sign-in link" checkbox, ticked by default when email is on.
- With it ticked, the app emails a link that opens a "choose your password" page. The link works once, expires after 7 days, and is useless after the password is set.
- With it unticked, or when email is off, nothing changes: the admin sees the temporary password once (U18) and hands it over.
- The email says the club's name, who added them, and the site address. An existing account that is only added to a new club gets a short "you were added to <club>" email with no link.
- If the send fails, the admin sees it right away and can still show the temporary password.
- An admin can resend the link from the People page. Resending cancels the older link.

**E4 Forgot my password.** As a player, I want a "Forgot password?" link on the sign-in page that emails me a reset link, so I can get back in without asking an admin. *(accounts)*
- The page asks for an email address. The answer is always the same message ("If that address has an account, we sent a link"), so nobody can find out who has an account.
- The link works once, expires after 1 hour, and opens a "choose a new password" page that follows the password rules (U20). Setting a password signs the person out everywhere else.
- Requests are rate limited per address and per visitor. People with no email on file, or flagged "do not email" (E2), get nothing.
- An email also goes to the account's address after any password change, saying "your password was changed", with no link.
- The admin reset (U19) is unchanged.

**E13 Temporary passwords expire.** As a club admin, I want temporary passwords to expire, and as an invited member I want an easy way to get a new sign-in link when mine has expired. *(accounts, mail)*
- A temporary password works for 7 days from when it was set (admin add, admin reset or club create), like the emailed sign-in link. A password the person chose never expires. Outstanding ones get 7 days from the release.
- A correct but expired temporary password shows "This temporary password has expired" and one button, "Email me a new sign-in link". A wrong password or unknown email shows the normal error. A signed-in user whose temporary password expires is signed out and cannot reach the change password page.
- The expired page of a sign-in link offers a new link for the invited address, without saying whether an account exists. "Forgot password" also works for people who never set a password. A new link works 7 days and replaces older ones. Rate limits match "Forgot password". If email is off or the address is suppressed, the page says to ask a club admin.
- The member list shows who has not set a password and whether their temporary password or link has expired. An admin can send a new sign-in link or set a new temporary password there.

### Sessions

These stories need play sessions (P1-P4, round 19).

**E5 Session reminder.** As a player, I want an email a few days before a play session, with the date, time, and place, so I do not forget. *(play_sessions, core)* *(Changed by E12, round 25.)* *(Changed by P23, round 28: the reminder no longer names the game master.)* *(Changed in round 28: the changed email ends with a note that a subscribed calendar feed (P3) updates by itself after some delay.)*
- A club admin chooses when reminders go, from a short list: for example 7 days and 2 days before. The default is one reminder, 3 days before.
- The email says the session's title, date, and time in the club's time zone (P11), and the location. It goes to every member who has a character that has not said "no" to the session.
- A cancelled session sends a short "cancelled" email to people who were sent a reminder or said "yes". A changed date or time sends one "changed" email. The changed email ends with a short note that a subscribed calendar feed (P3) updates by itself after some delay, with no link.
- Reminders go out once, even if the job runs twice. A session that is already past never sends one.
- The server runs the job on a schedule. A site admin can see when it last ran.

**E6 Answer from the email.** As a player, I want to say "yes", "maybe", or "no" from the reminder email with one click, so I do not have to sign in to RSVP. *(play_sessions)* *(Changed by E12, round 25: one set of buttons per person.)*
- The email has three buttons per character the person owns, for example "Aria: Yes / Maybe / No". Each link answers that one session for that one character (P4).
- A link opens a small page that shows the answer and asks the person to press "Confirm". Nothing changes on a plain page load, so mail scanners that open links cannot answer for people.
- Links expire when the session starts. They work only for that person and that character, and a signed-in person who follows a link for someone else gets nothing.
- The page shows the current answer and lets the person change it.
- A player can answer more than once; the latest answer wins and is recorded like any RSVP.

**E7 A digest for the game master.** As a game master, I want one email the day before a session, listing who said yes, maybe, no, and who has not answered, so I know the table. *(play_sessions)* *(Changed by E12, round 25: players, not characters.)* *(Removed by P23, round 28: sessions have no game master, so the digest is retired.)*
- It goes to the session's game master only, and only if they opt in (E8).
- It lists characters with the player's name, like the "Who is coming" page (P5).

### Preferences

**E8 My email settings.** As a player, I want to choose which emails I get, so I only get the ones I want. *(accounts)* *(Changed by P23, round 28: the game master digest is retired.)*
- A "My email" page lists the optional kinds: session reminders (E5), and cancel and change notices. Each can be turned on or off per club.
- Welcome and password emails (E3, E4) are not optional, because they are things the person asked for. The page says so.
- Every optional email has a one-click "unsubscribe" link at the bottom. It opens a confirm page and turns off that kind only, with no sign-in needed.
- Players with no email address on file see a short note that email is off for them.

**E9 Add an email address later.** As a player, I want to add or change my own email address, so I can start getting email after being added without one. *(accounts)*
- Changing the address sends a confirmation link to the new address. The old address stays in use until the link is opened, and the old address gets a notice.
- An address is already used by another account: the page gives the same neutral answer as E4.
- Whitelisted addresses (U1) are unchanged by this. A club admin can still add people by email.

**E10 Club contact email.** As a club admin, I want to set an optional contact email for my club, so replies to the club's emails reach me or my game masters and not nobody. *(accounts, core)*
- The club settings page gets an optional "Contact email" field. It must be a valid address and is shown to club admins only.
- When it is set, every email the app sends for that club (E3, E4, E5) carries it as the reply-to. The "from" address stays the site's address, so delivery is unchanged.
- When it is blank, those emails have no reply-to. The email footer says replies are not read and names the club.
- Emails about an account that is not tied to one club, such as a password reset (E4) for a person in several clubs, have no reply-to.
- The contact email is never shown to players, other clubs, or agents. It is only used as the reply-to header.
- The "new club" form (site admin) can set it, but does not need to.

**E11 Send a test email.** As a club admin, I want to send a test email from my club's settings to myself or another admin, so I can check that sending works and see what my club's emails look like. *(accounts, core)*
- The club settings page gets a "Send a test email" button next to the contact email (E10). It asks which kind to send: a plain test, a sample welcome email (E3), or a sample session reminder (E5). The first version needs only the plain test.
- The test goes to the signed-in admin's own address by default. The admin can pick another admin of the same club from a list, but cannot type any other address, so the button cannot be used to send mail to strangers.
- The test email looks like a real one for this club: same "from" address, the club's contact email as reply-to (E10), the club's name, and a clear "This is a test" line. Samples use made-up names, and contain no working links.
- The page says what happened: queued, sent, or failed, with the plain reason when Resend refuses (no key, domain not verified, address flagged "do not email"). The result also shows in the email log (E2) as kind "test".
- Each club can send a few tests per hour. More are refused with a clear message.
- Only club admins can send tests. When email is off for the site, the button is disabled and says why.
- The email is built in one place from the club's settings, so later club customisation (for example a footer or a signature) shows up in the test without extra work.

## Round 21: clearer item names and choices (2026-11-21)

Some seeded items are named in ways that mix several things into one, or read the wrong way round. This round fixes the names, makes the Diplomat's Pack roll a choice, and gives existing clubs a safe way to catch up.

Rules for every story in this round:

- A variant name puts the specific thing first and the kind in brackets: "Drum (Musical Instrument)", not "Musical Instrument (Drum)". The kind stays in the name, so searching for "Musical Instrument" still finds every instrument.
- Renaming keeps the same item record, so shop lines, quests, starting equipment lines, containers, and every character's inventory keep pointing at it. Nobody's items or coins change.
- Items a club admin made or renamed themselves are never touched.

**U148 Separate Map Case and Scroll Case.** As a player, I want the General Store to sell a Map Case and a Scroll Case as two items, so I buy the one I mean. *(items, shops)*
- The "Case, Map or Scroll" item is replaced by "Map Case" and "Scroll Case". Each costs 1 gp, with its own icon and description.
- Inside packs and elsewhere, the old "Map or Scroll Case" is the same item as the store's, so a club never has two near-duplicates.
- A character who already owns the old item keeps it as a "Map Case". A game master or club admin can change it to a "Scroll Case" by a manual adjustment (U14).

**U149 The Diplomat's Pack picks its cases.** As a player, I want the Diplomat's Pack to hold two cases that are each a map case or a scroll case, so every pack opened is a little different. *(items)*
- The pack holds two slots that always drop something. Each slot is a weighted choice between Map Case and Scroll Case, equal weights, one of the chosen item.
- This replaces the single fixed line of 2 "Map or Scroll Case". Everything else in the pack stays as it is.
- Opening and the loot preview follow the container rules (U109-U112). A pack opened before the change keeps what it gave.
- Existing clubs get the change when they run the catch-up command (U152). New clubs get it from the start.

**U150 Name variants "Variant (Kind)".** As a player, I want variant items named with the specific thing first, so lists sort and read naturally, like "Drum (Musical Instrument)". *(items, starting_equipment, shops)*
- These seeded families are renamed: Musical Instrument (Lute, Flute, Lyre, Horn, Drum), Arcane Focus (Crystal, Orb, Rod, Staff, Wand), Druidic Focus (Sprig of Mistletoe, Staff, Yew Wand), Holy Symbol (Amulet, Emblem, Reliquary), Artisan's Tools (ten trades), and Gaming Set (Dice, Dragonchess, Playing Cards).
- Example: "Crystal (Arcane Focus)", "Amulet (Holy Symbol)", "Brewer's (Artisan's Tools)", "Dice (Gaming Set)".
- Starting equipment choice groups (the lists a player picks from when claiming) are unchanged. Only the names change.
- Names with a comma or a unit, like "Bottle, Glass", "Lantern, Hooded", "Oil (flask)" and "Ink (1 oz)", stay as they are.
- Item cards, printouts, the agent's item search (A2), and shop lines show the new names.

**U151 One item per instrument.** As a club admin, I want a Lute to be one item wherever it appears, so inventories and shops do not hold two Lutes. *(items, starting_equipment)*
- The Bard's plain "Lute", "Flute", "Lyre" and "Horn", the Entertainer background's instruments, and the "Instrument (lute)" in the Entertainer's Pack are all the same item per instrument, named "Lute (Musical Instrument)" and so on.
- Where a club has more than one record for the same instrument, they are merged into one (U152). Every holder's quantity is added together, with one ledger entry per holder saying so.

**U152 Catch up existing clubs.** As a site admin, I want one command that brings an existing club's items up to the new names and choices, so I can run it on the server like the stacked-bundle conversion. *(items, starting_equipment, shops)*
- `manage.py rename_seeded_items --club <slug>` is a dry run by default. It lists every rename, every merge, and every refusal, and rolls everything back. `--apply` makes the changes in one transaction. Running it twice changes nothing.
- It renames seeded items in place (U150), splits "Case, Map or Scroll" (U148), merges duplicates (U151), and updates the Diplomat's Pack slots (U149).
- It only touches items whose names match the seeded ones. If a club admin has renamed or edited a seeded item, it is skipped and listed as "left alone".
- A merge that would leave a character with a negative total is refused and writes nothing. A holder whose net total is exactly zero is skipped, as in the stacked-bundle command.
- Item records keep their ids, so shop lines, quests, starting equipment lines, containers, and notes stay linked. Ledger history keeps its old text.
- The docs say when to run it (after the release that carries it), like the bundle conversion.

**U153 Seeding and tests use the new names.** As a developer, I want the seed data, tests and docs to use the new names, so new clubs start correct and nothing breaks silently. *(items, starting_equipment, shops)*
- Seeded clubs get the new names from the start. The seeded item count test is updated to the new count, and a test pins the renamed families and the Diplomat's Pack slots.
- The starting equipment claim still grants the same things as before (an instrument choice still lets a Bard pick one of the five).
- The demo club (`seed_demo`) uses the new names.

## Round 22: item weight, better item pickers, player-written items, loot fanfare (2026-11-24)

Four groups of stories. Weight is information only. Pickers get clearer. Players can write their own items and admins can later make them real. Opening a container gets a little fanfare.

### Weight and carrying capacity

Rules for these stories: weight is **information only**. Nothing in the app ever blocks a buy, a sale, an award, or an opening because of weight. Weight is in pounds, to one decimal place.

**U154 Give items a weight.** As a club admin, I want to set an optional weight on a catalogue item, so players can see how heavy things are. *(items)*
- A blank weight means "not listed". It is never treated as zero.
- A stacked item (U123) takes the weight of one unit, for example 0.05 lb per arrow, and the bundle or total weight is worked out from the units.
- A container's own weight does not include what is inside it. Contents weigh what they weigh once they are in an inventory.
- The weight shows on item details, item cards, and shop lines, next to the value.
- The agent's item search shows the weight (A2).
- The 2024 SRD gear list the app already seeds gets its book weights, for existing and new clubs, through a dry-run-first catch-up command like the other seed conversions. Items an admin edited are left alone.

**U155 See what my character carries.** As a player, I want my character sheet to show the total weight I carry and my carrying capacity, so I get a feel for what is too much. *(player_characters)*
- The sheet shows "Carrying 62.5 lb of 150 lb". Items without a weight are not counted, and the sheet says how many, for example "3 items have no weight listed".
- The default capacity is 15 times the character's Strength score (the 5e rule). A character with no Strength set shows only what it carries, with no capacity.
- When the total is over the capacity the sheet says so, in a calm way. It never prevents anything (see the rules above).
- Each inventory row shows its weight, and its total for stacked items.
- Coins do not count by default.

**U156 Set my capacity by hand.** As a player, I want to override my character's carrying capacity, so odd cases such as a mule or a bag of holding are handled. *(player_characters)*
- An optional number on the edit form. When set, it replaces the Strength-based figure. Blank puts back the default.
- A club admin can choose in club settings whether coins count toward carrying weight, at 50 coins to the pound. The default is off.

### Item pickers for admins and game masters

**U157 Show the value in every item picker.** As a club admin or game master, I want each item to show its value when I choose items for container contents, quests, downtime rewards, shop stock, and starting equipment, so I can set fair rewards without opening another page. *(items, shops, quests, downtime, starting_equipment)*
- Each choice shows the value in the usual coin form (U29, U30), for example "Rope, 1 gp". A stacked item shows its value and unit, for example "1 gp per 50 ft".
- Items with no value show "no value", not a blank.
- Where a form lists several items, such as a reward table, it shows the total value of the chosen items and the expected value of the whole table, using the entry weights.
- The same value display is used in the agent's batch review page (A4).

**U158 A better item picker.** As a club admin or game master, I want one good item picker used everywhere items are chosen, so adding items to shops, quests, rewards, containers, and starting equipment is quick. *(items, shops, quests, downtime, starting_equipment, agent_access)*
- Type to search by name. The list narrows as I type. It also matches the magic item type and a trait word.
- Filters for magic item type and rarity. A "recently used" list at the top.
- Each choice shows its icon, name, and value (U157). Pressing Enter picks the top match. The keyboard works throughout.
- It still works with no JavaScript, as a plain list with a search box.
- Picking several items at once is allowed where a form takes many (a reward table, a quest's requirements).
- It replaces the existing pickers. Nothing about what a form saves changes.
- Retired items do not show unless a filter asks for them.

### Player-written items

A **player-written item** is a free-text entry on a character's inventory. It has a name and a quantity but no catalogue record, no value, and no sale. It lets a player record something now, and lets an admin make it real later.

**U159 Add a player-written item.** As a player, I want to add something to my character's inventory by typing its name, without waiting for an admin, so my sheet matches what happened in play. *(player_characters)*
- The form asks for a name, a quantity (whole number, 1 or more), and an optional note. Names are at most 80 characters.
- The item shows at the top of the Inventory list on the sheet, marked "Player-written", above catalogue items.
- A player-written item is **unsellable**. It cannot be sold to a shop, listed in a player stall (U64), turned in to a quest (Q1), or used as a reward. It can be edited and removed by its owner, and a game master or club admin can edit or remove it too.
- It does not count in carrying weight and it has no value.
- Each add, edit, and remove is recorded in the character's history with the date. No coins are involved.
- A character may hold up to 50 player-written entries. More are refused with a clear message.
- Dead characters may keep their entries. Archived characters cannot change them (U144).

**U160 Review player-written items.** As a club admin, I want a page listing every player-written item in my club, so I can see what players are recording and decide what to do. *(player_characters, items)*
- The page groups entries by name, ignoring case and spacing, so "Rusty dagger" and "rusty  dagger" are one row. Each row shows the total quantity, how many characters hold it, and the dates.
- I can search, sort by how common an entry is, and open a row to see the holders.
- A row can be marked "leave as is" so it stops showing in the review list, without changing the entries.
- The page shows a count of entries waiting for review. It is linked from the "Club admin" menu.

**U161 Promote a player-written item.** As a club admin, I want to turn a player-written item into a real catalogue item, so players can use, sell, and print it. *(items, player_characters, ledger)*
- I choose "Promote" on a row (U160). A form asks for the name, description, value, and whether it can be sold, with the entry's name as the starting point. The new item can also be marked retired or hidden from shops.
- Every character holding it gets the real item in the same quantity, and the player-written entry is removed. Each holder gets one ledger entry that says it was promoted.
- Nothing about coins changes.
- It is refused, and nothing changes, if the new item's name already exists. The form then suggests choosing the existing item instead (U162).

**U162 Merge into one real item, or match to an existing one.** As a club admin, I want to combine several similar player-written items into one real item, or match them to an item already in the catalogue, so my catalogue stays clean. *(items, player_characters, ledger)*
- I tick several rows (U160) and choose either "Make one new item" (like U161) or "Match to an existing item", picked with the item picker (U158).
- The app suggests matches by similar name, such as "Dagger" for "rusty dagger" and "old dagger", but never chooses for me.
- Each holder ends up with one stack of the chosen item. Quantities add up. A holder who already had the real item gets the quantities added to it.
- A holder with two merged entries gets one ledger entry that lists what was combined. The changed entries are removed, and the history keeps the old names.
- The whole merge happens in one step, and is refused if anything fails. A short preview shows each holder's before and after.

**U163 Tell the player.** As a player, I want to be told when one of my player-written items became a real item, so I know what happened to it. *(player_characters, accounts)*
- A note appears on the dashboard and the character sheet, for example "Your 'old dagger' is now 'Dagger' in the catalogue." The note says what was done, whether promoted, merged, or matched, and shows the item's value if players can see it.
- Notes can be dismissed, and are kept for 30 days.
- It is a small, general notice list for the player. The same list can carry other notices later. Email about it comes with the email work (round 20), only for people who choose it.

### Loot fanfare

**U164 Items pop out of the container.** As a player, I want the items I get from opening a container to pop out of it one after another, so opening a pack feels like opening a present. *(items, player_characters)*
- After the server has rolled the contents (U109), the result modal shows the container's icon. The rolled items' icons pop out of the bottom of it one by one, fall with a small bounce, and land in a centred row below it with their names and quantities. The row wraps on narrow screens, and the icon stays above the row.
- The result is already decided before the animation starts, so it can never change it. A button replays the animation without rolling again (like D11).
- Items found through an "unknown" slot show their real icon only after they are rolled, never in the preview (U110).
- A sound toggle, off by default, matches the downtime wheel's. The page remembers the choice.
- With reduced motion turned on, or without JavaScript, the items show straight away with no animation.
- Opening a container with nothing rolled shows a short, friendly "empty" message instead.

## Round 23: weight and value on the sheet and catalogue (2026-11-25)

Two stories. Weight and value are read-only. Nothing is edited here.

### Sheet inventory (U165)

**U165 See weight and value on my character sheet.** As a player, I want my character's inventory to show each item's weight and base value, so I can see what I am carrying without opening another page. *(player_characters, items)*
- The inventory table gains two columns: "Value" and "Weight".
- For a stacked item, the cell shows the total (units held x per-unit value or weight). A tooltip on the cell shows the per-unit figure, for example "1 gp per 50 ft" or "0.05 lb each".
- Values come from `Item.value_cp` and `value_units`. Weight comes from the item's weight field (U154). Both are computed in the view in one pass, with no extra query per row.
- An item with no weight listed shows a dash in the Weight column; the sheet still shows the carrying summary from U155.
- On phones, the Weight column hides first behind the row details, then the Value column, so the table stays readable.
- Both columns appear on the printed character sheet.
- GM-only details (U96) are never shown.

### Catalogue table (U166)

**U166 Sort and filter by weight in the catalogue.** As a club admin, I want a sortable Weight column in the item catalogue table, so I can find heavy or weightless items and spot items with no weight listed. *(items)*
- The catalogue index table gains a "Weight" column showing the item's weight or a dash for "not listed".
- Clicking the column header sorts by weight. "Not listed" items always sort last, in both ascending and descending order.
- A "No weight listed" filter shows only items with no weight set. It combines with the existing filters (magic type, rarity, retired, hidden).
- The table stays compact on phones.

## Round 24: stacked item weight per bundle and corrected seed weights (2026-12-10)

**U268 Give stacked items a weight per bundle.** As a club admin, I want to set a weight that covers multiple units for stacked items (e.g., "2 lb per 1,000 ball bearings"), so the SRD weights for ammunition and small gear are accurate. *(items, player_characters, shops, starting_equipment)*
- `Item.weight_hundredth_lb` now means "weight of `weight_units` units" (default 1). Per-unit weight is `weight_hundredth_lb / weight_units`. Total weight for N units is `weight_hundredth_lb * N / weight_units`, computed with exact Fraction math and rounded once at the end.
- Display shows "2 lb per 1,000 ball bearings" where a per-unit weight was shown before. A single ball bearing never shows "0.0 lb"; it shows "<0.01 lb" or the exact fraction.
- Non-stacked items keep `weight_units = 1`.
- Item forms, admin, catalogue (including sort by weight), character sheet, print views, `propose_item` / `propose_item_update`, item lookup in MCP, `describe_mcp`, snapshots, undo, the rename and stacked-conversion code, and seeding all handle it.
- `convert_to_stacked` with a factor: today one old item becomes N units. Keep the total weight the same: set `weight_units` to N where the item had a weight.

**U269 Correct seeded ammunition and gear weights.** As a club admin, I want the seeded stacked items (Arrows, Crossbow Bolts, Firearm Bullets, Sling Bullets, Needles, Caltrops, Ball Bearings, Spikes Iron) to have their correct SRD 5.2 bundle weights, so players carry the right weight. *(items, shops, starting_equipment)*
- Seed values (SRD 5.2): Arrows 1 lb per 20; Crossbow Bolts 1.5 lb per 20; Firearm Bullets 2 lb per 10; Sling Bullets 1.5 lb per 20; Needles 1 lb per 50; Caltrops 2 lb per 20; Ball Bearings 2 lb per 1,000; Spikes Iron 5 lb per 10.
- Extend `seed_item_weights` (dry run by default, `--apply`, `--club` or `--all`). It already fills blanks. Also corrects these stacked items when `weight_units` is 1 and the weight is exactly an old seeded value or a known stand-in for it: Ball Bearings 1.00 or 0.01 lb; Caltrops 1.00 or 0.10; Spikes Iron 5.00; Crossbow Bolts 0.10; Arrows 0.05. Never changes any other value an admin set. The dry run prints old and new. Running twice changes nothing.

**U154 Give items a weight** and **U152 Catch up existing clubs** updated: the catch-up command now also corrects the listed stale stacked-item weights and sets `weight_units`. The "Weight (U154-U156)" summary line now includes U268-U269.

## Round 25: menu icons, categories, and role colours (2026-11-26)

The hamburger menu has grown with every epic: Character, Town, Map, Club, Account, plus Game master and Club admin lists. It is text only, and people who are both players and game masters cannot tell at a glance which links are for them to play and which are for running the club. This round adds icons, regroups links by use, and colours role-only links with a key.

### Icons and categories (U167)

**U167 Add icons and regroup the hamburger menu by use.** As anyone in a club, I want every link in the side menu to show an icon and every category heading to show an icon, and I want the links regrouped into clear categories by use, so I can find pages faster and tell at a glance which links are for playing and which are for running the club. *(accounts, player_characters, shops, quests, map, downtime, items, ledger, sessions, agent_access, starting_equipment)*
- Every `NavEntry` gets a sensible Bootstrap Icons id. Entries without an explicit icon receive one based on their category.
- The current `MENU_GROUPS` (Character, Town, Map, Club, Account) are replaced with new categories that group links by what they are for. The proposed categories and their Bootstrap Icons ids are:

| Category | Icon | Links (by audience) |
|---|---|---|
| **Character** `person` | **Player:** My character, Character directory, New character, Character slips, Archived characters, Ledger (my history) |
| **Town** `shop` | **Player:** Shops, Quests, Downtime |
| **Map** `map` | **Player:** All maps, XP table, Map requests |
| **Club** `people` | **Player:** People, Message the admins, Request stock, Sessions, The Fallen, Items |
| **Account** `gear` | **Player:** (footer: Your clubs, Change password, Donate) |
| **Game Master** `person-gear` | **Game Master:** All characters, Award Loot to Party, Map requests, New map, Downtime points, Agent access, Agent connections, Agent batches, Proposed items, Downtime point requests, New session |
| **Club Admin** `gear-fill` | **Club Admin:** Members, Whitelist, Inbox, Club settings, Manage shops, Rotations, Manage quests, Item catalogue, Starting Equipment Templates, Agenda, Downtime actions, Attendance report, Session settings |

- The new categories replace `MENU_GROUPS` in `accounts/navigation.py`. Each category has its icon stored alongside it.
- The "Game Master" and "Club Admin" categories appear only for people who hold those roles. A person with both roles sees both.
- Moving a link between categories must not change its URL, its permission check, or its order within the category beyond what the new categories need.
- The `gm` and `admin` registration groups in `GROUPS` are kept for backward compatibility; existing `navigation.register` calls continue to work.
- The club home page (U60) and side menu (U59) adopt the new categories automatically via the updated `menu_sections` filter.

Later change: the categories and links in this table were proposed here and then changed by the shared menu contract (PR 643). The groups now in `MENU_GROUPS` are Home, Characters, Items and shops, Quests, Map, Sessions, Downtime and money, Club, Mail, Agent access, Account, and Site admin. Treat the code as the source of truth for what is in each group.

### Colour by role and the key (U168)

**U168 Colour role links and show a legend.** As a game master or club admin, I want links that are only for my role to be coloured by role with a text mark, and I want a small legend at the bottom of the menu explaining the colours, so I can distinguish player, game master, and club admin links without relying on colour alone. *(accounts)*
- Three design tokens in `static/css/tokens.css`: `--nav-role-player` (default, no colour), `--nav-role-gm`, `--nav-role-admin`. Each token defines a left-border colour and a badge background colour. Contrast is checked in both light and dark themes.
- Every coloured link also shows a short text mark: "GM" for game master links, "Admin" for club admin links. Player links get no mark. The mark is visible and available to screen readers (e.g. `aria-label="Game master only"`).
- The `NavEntry` gains an `audience` field: one of "player", "gm", "admin". Default "player". It is derived from the entry's registration group: entries registered in the `gm` group (check allows game masters and/or club admins) get "gm"; entries registered in the `admin` group (check allows club admins only) get "admin"; everything else gets "player". Where a check allows both game masters and club admins, the audience is "gm" (owner's rule).
- A legend partial `templates/components/_nav_key.html` is included at the bottom of the side menu. It shows only the roles the person actually has: a plain player sees no key; a game master sees the GM colour and mark; a club admin sees both GM and Admin; a person with both roles sees both.
- The legend uses the same design tokens and marks, so it stays consistent with the links.
- Works on phone width and with the keyboard. Does not change the top bar's collapsing rules (U32).

## Round 25: RSVP by player, and no repeating sessions (2026-11-26)

Two changes to the play sessions work (round 19) and its emails (round 20). Players answer for themselves, not for a character, so nobody has to pick a character until they actually play. And sessions no longer repeat.

Attendance stays per character. That is the record of who played, and it is what history, the report, and downtime points use.

Rules for every story in this round:

- An answer belongs to one player (a club membership) and one session. A player has at most one answer per session.
- Nothing here changes who can see which sessions, or the club time zone (P11).
- Existing data is kept. Nobody loses a session, an answer, or an attendance record.

**P12 Remove repeating sessions.** As a club admin, I want to schedule sessions one at a time, with no repeat option, so scheduling stays simple. *(play_sessions)*
- The schedule form no longer offers "repeat weekly" or "every two weeks". The "cancel the rest of a series" step is gone, along with the series pages.
- Sessions that were made by repeating earlier stay as ordinary sessions, with the same dates, answers, attendance and recaps. Nothing is deleted or cancelled.
- This replaces P2.

**P13 Say I'm coming, as me.** As a player, I want to say yes, maybe, or no to a session once, for myself, so I do not have to choose a character before the night. *(play_sessions)* *(Changed by P20, round 27: the dashboard card has the answer buttons.)*
- There is one answer per player and session. The session page, the dashboard card and the "next session" card show my answer, and no character is shown or asked for.
- I can change my answer until the session starts. After that only a game master or club admin can, for anyone.
- A game master or club admin can answer for any player in the club, so a player who tells me at the table counts.
- A player with no active character can still answer. A game master or club admin does not need a character to answer either.
- The character sheet no longer shows session answers. It still shows the sessions the character played (P7).
- This replaces P4 and the per-character answers.

**P14 Who is coming, by player.** As a game master, I want the "Who is coming" list to show players, not characters, so I can plan the table. *(play_sessions)* *(Changed by P25, round 31: replaced by a single Answers card with player groups and one Answer for someone form.)*
- The list groups players into yes, maybe, no, and not answered, and shows each player's name. Players who have a character may also show the names of their active characters as a hint. It is a hint only and never counts as a choice.
- This replaces P5 where it listed characters.

**P15 Pick characters when we play.** As a game master, I want to choose which character each player brought when I take attendance, so the record is true even though nobody picked one ahead of time. *(play_sessions, player_characters)* *(Changed by P19, round 27: the game master can add any member.)*
- The attendance page starts from the players who said "yes". Each row shows the player and a tick box for each of their active characters, and none is ticked at first.
- I tick the characters that played. A player may bring more than one. A player with no tick is not marked as having played, so a "yes" who did not turn up does not count.
- I can also add a player who never answered, and tick their characters, as before.
- *(Changed by P19, round 27: the game master can add any member.)*
- A player may use a "Bringing this character" button on the session page once it has started, and until I confirm attendance. It only pre-ticks that character for me, and I can untick it. It locks nothing and records nothing by itself.
- Everything else about attendance (P6) stays: corrections are recorded with who and when, dead and archived characters are never offered, and only characters that played count in P7 and P8.
- Downtime points for attending (P9) are awarded per character that played, as now.

**P16 Keep existing answers.** As a club admin, I want answers that players already gave for characters to carry over, so nobody has to answer again. *(play_sessions)*
- Each player's per-character answers for a session become one answer for that player. If all the player's character answers agree, that answer is kept. If they disagree, the most recent answer wins.
- The change runs once, in one step, and is safe to run twice. A short report says how many answers were merged and how many players had mixed answers.
- Attendance records are not touched.

**P17 Show time zones as EST / EDT.** As a player, I want session times to end with a short zone name such as "7:00 PM EDT", and not "America/New_York", so I can read them at a glance. *(play_sessions, accounts, mail)*
- Every place that shows a session time shows the zone's short name for that date: "EST" in winter and "EDT" in summer for the same club. This covers the session page, the calendar and upcoming list, the dashboard and "next session" cards, the attendance and report pages, and the reminder, cancel, and change emails (E5).
- The club's time zone setting (P11) shows friendly names in its list, such as "Eastern Time (New York)", "Central Time (Chicago)" and "Pacific Time (Los Angeles)", with the current short name beside each, for example "Eastern Time (New York), now EST". The stored value stays the standard zone name.
- A zone with no short name in common use, such as some zones outside North America and Europe, shows its offset instead, for example "UTC+5:30".
- The calendar feed (P3) is unchanged. Phones show times in the viewer's own zone.
- This changes how times are shown only. No stored time changes.

**E12 Reminder emails for players, not characters.** As a player, I want the session reminder and the one-click answer to talk about me and not my characters, so they match the new RSVP. *(play_sessions, mail)* *(Removed by P23, round 28: the game master digest is retired.)*
- The reminder (E5) goes to every member who has not said "no" to the session, and to members who have not answered. It no longer depends on having a character.
- The one-click answer (E6) has three buttons, "Yes / Maybe / No", one set per person. A link answers that one session for that one person. Everything else about it stays: a confirm page before anything changes, expiry at the session start, and no answer by a plain page load.
- The game master digest (E7) listed players by name in yes, maybe, no, and not answered, like P14. *(Removed by P23, round 28: the digest is retired.)*
- This changes E5 and E6 where they mention characters.

## Round 26: upcoming sessions (2026-11-26)

The sessions page (P3) shows one month at a time, and the dashboards show only a single "next session". A club that plays about once a month often has an empty month on screen even though a session is only days away, just across the month line.

**P18 See the upcoming sessions.** As a player, game master, or club admin, I want the sessions page and my dashboards to show a short list of upcoming sessions, whatever month the calendar is showing, so I always see when we play next and what is cancelled. *(play_sessions, accounts)* *(Changed by P20, round 27: the dashboard card has the answer buttons.)*
- A "Coming up" list sits above the month calendar on the sessions page, on wide screens and on phones. It shows the next 5 sessions in order across any months, and stays the same whichever month the calendar shows.
- Each row shows the weekday and date, the time with the zone's short name (P17), the title, and how many players said yes (P13).
- Each row shows my own answer as a small badge ("Yes", "Maybe", "No", or "Not answered"), with a link to the session page where I can change it (P13).
- Cancelled sessions stay in the list, clearly marked "Cancelled" and shown muted, so people see at a glance that a night is off. They do not carry my answer badge.
- The first session in the list that is not cancelled is marked "Next" and says how far away it is, for example "tomorrow", "in 3 days", or "in 5 weeks". It never marks a cancelled session.
- A session counts as upcoming until the whole day it falls on has passed, in the club's time zone (P11). A session at 7 PM today still shows all day today and drops off the list at midnight. A session that runs past midnight counts through the day it ends.
- When the first upcoming session is not in the month the calendar is showing, the list has a "Show that month" link that moves the calendar to it.
- When there are no upcoming sessions, the list says "No sessions are scheduled yet." Game masters and club admins also see an "Add a session" link there (P1).
- The same "Upcoming sessions" list, with at least 3 sessions, replaces the single "next session" card on the player dashboard and the club home page, and on the game master and club admin desk (U118). A dashboard card with fewer sessions than 3 shows all that exist, then the empty message. The card links to the sessions page.
- The dashboard cards and the sessions page agree on which sessions are upcoming and in what order.
- The lists work without JavaScript and do not print.

## Round 27: after the session (2026-11-27)

A mock session (Gwen the game master, Alice and Bob as players) found gaps after a game night. This round closes them. No new models; counts and milestones are computed from `SessionAttendance`.

Rules for every story in this round:
- Attendance stays per character. That is the record of who played, and it is what history, the report, and downtime points use.
- The wrap-up panel shows only for game masters and club admins.
- All new numbers (sessions played, milestones) are computed from `SessionAttendance` rows.

**P19 Attendance: add any player, show who played.** *(play_sessions)* This changes P15, which only added players who "never answered".
- The "Add a member" menu lists every member who is not already "yes", labelled with their answer ("Bob (maybe)"). The label no longer says "never answered".
- Adding a "maybe" or "no" member sets their RSVP to yes, records who did it, and shows their characters to tick.
- A member who is already "yes" is never offered twice.
- After attendance is saved, the session page lists the characters who played by name ("Played: Aria Windrunner, Borin Stonefist"). It no longer says "recorded for N characters".
- Characters with `played=False` are not listed.

**P20 One upcoming list with RSVP buttons.** *(play_sessions, accounts)* This changes P13 (the dashboard card) and P18 (the dashboard list).
- The player dashboard shows one "Upcoming sessions" card. "My Sessions" is gone.
- The card heading shows once.
- Each non-cancelled row that has not started shows Yes / Maybe / No buttons and the current answer. A press saves it and returns to the same page. Buttons work without JavaScript.
- The sessions page list and the club home list keep the badge and link only.
- Session detail RSVP section still works.

**P21 Session wrap-up.** *(play_sessions, accounts, player_characters)* *(Changed by P24, round 31: downtime link prefilled with characters who played; loot row shows Done badge when an award ledger entry exists for the session.)* *(Changed by P26, round 33: the session desk shows the same rows with Done states.)* *(Changed by P27, round 33: Award Loot and Downtime points opened with ?session return to the session page.)*
- A "Wrap up" panel for game masters and club admins on the most recent non-cancelled ended session in the last 14 days.
- "Attendance confirmed" and "Recap written" show done or not done, with links.
- "Award loot" and "Downtime points" are links with no done state (no new model).
- The session desk "After the session" Award Loot link carries `?session=<id>` of the latest ended session, within 14 days. Otherwise it stays as now.
- Award Loot with `?session=<id>` ticks characters with `played=True`, fills the note with the session title, and sets the date to the session date. A bad or foreign id is ignored. Without it, the page is unchanged.

**P22 Last session card, tally and milestones.** *(play_sessions, accounts)* *(Changed by round 31: attendance streak added.)* *(Changed by P28, round 33: a session with no attendance rows is skipped by the streak and the tally, and the card says attendance has not been taken yet.)*
- Card shows the latest ended, non-cancelled session in the club.
- Recap shown, never `gm_notes`.
- "You played as <character>" or "You did not play".
- Tally = sessions the selected character played.
- Milestones: 1 "First steps", 5 "Regular", 10 "Veteran", 25 "Legend".
- "New" mark for 7 days after the session that reached it.
- Attendance streak: consecutive ended, non-cancelled sessions the character played. A cancelled session does not break the streak. Shows "N in a row" with a flame badge from 2 up. Shows "Your best streak." when current equals best. Computed from SessionAttendance.
- Hidden when no session has ended.
- No inline style. Does not print.

**Q6 Quest turn-in celebration.** *(quests)*
- After a turn-in, reward items animate with the existing loot fanfare. A coin-only reward still celebrates. A failed turn-in does not.
- Replay button, sound off by default, honours reduced motion. The toast stays.

## Round 28: sessions have no game master (2026-11-27)

**P23 Sessions have no game master.** As a club admin or game master, I want sessions to stop carrying a game master, so scheduling is simpler and any game master can run any session. *(play_sessions)*
- A play session no longer has a game master field; the session form and the game master admin column are gone.
- Session reminder, cancel, and change emails (E5) no longer name a game master.
- The game master digest (E7) is retired; old digest unsubscribe links show a "no longer sent" page.
- The `is_game_master` permission on members is unchanged: game masters still run sessions and see game master pages.

## Round 29: Physical and Mental ability groups (2026-11-27)

**U169 Physical and Mental abilities.** As a player, I want my character's six ability scores shown as two groups — Physical (Strength, Dexterity, Constitution) and Mental (Intelligence, Wisdom, Charisma) — so related scores stay together and I can type them in order without jumping around. *(player_characters)*
- The new character and edit form show Physical and Mental as two labelled fieldsets, each holding its three fields together. Tab order stays Strength, Dexterity, Constitution, Intelligence, Wisdom, Charisma. On phones each group stacks cleanly.
- The character sheet and the printed session pack show the same two groups, each with a small heading, and stay readable on a phone.
- The character slip groups the six scores by column spacing only (STR DEX CON | INT WIS CHA) and keeps its small size.
- The character admin form uses Physical and Mental fieldsets.
- No model field, migration or saved value changes; existing characters show the same numbers.

## Round 30: Keyboard shortcuts help popup (2026-11-27)

**U170 Keyboard shortcuts help popup.** As a player, I want to see all keyboard shortcuts in one popup, so I can discover and use them without guessing. *(accounts)*
- Pressing ``?`` opens a "Keyboard shortcuts" popup on any page (not while typing in a field).
- The popup lists each shortcut that works on the current page for my role, with a key column and a "what it does" column.
- A "Keyboard shortcuts" link in the footer (next to Report a bug and Suggest a feature) opens the same popup; hidden on narrow screens.
- The command palette shows "Press ? for all keyboard shortcuts" at the bottom.
- ``Escape`` or the close button closes the popup; focus returns to the element that opened it.
- Keys and popup read from one registry (`accounts/keyboard_shortcuts.py`); no URL is hard-coded.

## Round 31: smoother workflow between sessions (2026-12-01)

**P24 Session wrap-up: prefill downtime and show Done for loot.** As a game master, I want the session wrap-up panel to prefill the downtime points link with the characters who played and show a Done badge on the loot row when awards exist for the session, so I can finish wrap-up without checking each page. *(play_sessions, accounts, player_characters)*
- The "Downtime points" link carries `?characters=<pks of characters who played>`. If nobody played, it is a plain link.
- The loot row shows a "Done" badge when an award ledger entry dated the session's club-local day exists for a character who played.
- The downtime row never shows a badge (no ledger entry to check).
- The panel is only for game masters and club admins.
- This changes P21.

**P25 One Answers card on the GM session page.** As a game master, I want one Answers card that groups players by their answer and has a single "Answer for someone" form, so I can manage RSVPs and attendance without duplicate controls. *(play_sessions)*
- Players are grouped into Yes, Maybe, No, and Not answered, with their active characters shown as a hint.
- One "Answer for someone" form (member required) lets a GM set an answer for any player.
- Take attendance and Bringing buttons remain. Played names are shown after attendance.
- Players see no change; this is a GM/admin view only.
- This changes P5 and P14.

**U171 Session dates on the agenda calendar.** As a club admin, I want sessions to appear on the agenda calendar as one-day markers linked to the session page, so I can see session dates alongside rotations, quests, and downtime actions. *(shops, quests, downtime, play_sessions)*
- A fourth agenda item kind "session" is added, shown as a one-day marker linked to the session page (plain link, no modal).
- Cancelled sessions are left out.
- Sessions are placed by club-local date.
- A legend entry for sessions is added.
- The phone list shows a "Session" badge.
- This changes U70 and the P3 sentence "the agenda now shows sessions".

**U172 Notice when a GM decides a downtime or map request.** As a player, I want to be told when a game master approves or declines my downtime-point or map-credit request, so I know the outcome without checking the inbox. *(downtime, map, accounts)*
- When a GM or club admin approves or declines a downtime-point request (D4) or a map-credit request (M12, including bulk approve), the player gets a dismissible "Update" notice.
- Wording: "Your request for 1 downtime point for Borin was approved." plus "GM note: ..." when a note is given.
- Map request text uses the request kind label and never names a secret location.
- One notice per decision; a repeat decision sends no new notice.
- Inbox messages are excluded (they already show "View response").
- No model change; uses `PlayerNotice.Kind.GENERIC`.
- Refers to D4 and M12.

## Round 32: a better MCP for downtime actions and items (2026-12-03)

Goal: an agent should be able to propose a whole downtime action, with its rewards and any new items, in one call. A club admin should review and approve it in one step. Today the agent can propose an action (A16) and an item (A5) only as separate pieces, and the action has no rewards. The first seven stories (A19-A25) were drafted by an agent that could not see how the app works inside. They have been checked against the code, and A19, A21 and A22 are corrected below. A19-A26 are the owner's stories. A27-A30 are proposed additions for the owner to keep, change, or cut.

**A19 Rewards built into the action.** As a game master drafting a downtime action, I want to attach a reward table to the proposal (items, coins, quantities, and chances), so the approved action already knows what it pays out. *(agent_access, downtime, items)*
- Decided (owner, 2026-12-03): chances use weights, as in D2 and D3. There are no roll ranges and no die. The first draft said "outcomes by roll result". That is dropped.
- Each entry has a label, a weight (a whole number, 1 or more), and a reward: coins, one or more items with a quantity each, or nothing. This is the table the action form already has (D2, D8).
- An entry's chance is its weight divided by the table's total weight. The admin's review shows each entry's chance as a percentage, as the action form does.
- An action needs at least one entry before a player can spend on it. A proposal with no entries is allowed, and the review page warns that the action has no rewards yet.
- Rewards can point to catalogue items or to items proposed in the same bundle that are not approved yet (A20).
- Approving the action activates the rewards too.
- This changes A16 and A17: update can replace the whole table, and the diff shows entries before and after.

**A20 One bundle for items and the action.** As a proposer, I want to submit new items and the action that uses them as one bundle, so an admin approves or rejects it in one step. *(agent_access, downtime, items)*
- Items in the bundle can be referenced by a temporary ID inside the proposal. A bundle can also hold a new shop and its stock (A31).
- Approval creates everything together, in one transaction. Rejection creates nothing.
- The admin can open and approve a single item from the bundle. The action then waits until its items are approved.
- A club admin can undo an approved bundle the same way as A13 and A18: it is refused with a clear reason if anything in it was edited or used since.
- This changes A5 and A18.

**A21 Full item configuration.** As a proposer, I want `propose_item` to accept everything a catalogue item stores, so an approved item needs no manual editing. *(agent_access, items)*

What an item stores, and so what the proposal accepts:
- **Text:** name (required, unique among active items, case-insensitive), a short symbol (up to 8 characters), description, traits, details, and GM-only details. Only game masters and club admins see the GM-only details.
- **Kind of item:** rarity and magic type, using the same keys the catalogue stores. Magic types are armor, potion, ring, rod, scroll, staff, wand, weapon, and wondrous item. Both are optional.
- **Price:** a value in copper (`value_cp`, 0 or more).
- **Weight:** the weight of one unit. The agent gives pounds, with up to two decimals. The site stores hundredths of a pound. Blank means unknown, which is not the same as zero.
- **Stackable:** a stackable item is sold in bundles and used one unit at a time (rope by the foot, arrows by the arrow). It needs a unit name. The unit name is never made plural. `value_units` is how many units the price covers, 1 or more, and is 1 for an item that is not stackable.
- **Container:** a container opens into other items. It carries a loot table (below).
- A stackable item cannot be a container. The site refuses the combination and says why.

The loot table is a container's list of slots. The catalogue already has this, so the proposal uses the same shape:
- Each slot has a chance to hit, from 1 to 100 percent (100 by default), and an "unknown" flag that hides what is in the slot from players until it is opened.
- Each slot has one or more options. An option is an item, a minimum and maximum quantity (the minimum is 1 or more, the maximum is at least the minimum), and a weight (1 or more).
- When a slot hits, one option is picked by weight and a quantity is rolled between its minimum and maximum. A slot that misses gives nothing.
- An option can point to a catalogue item or to an item in the same bundle (A20).
- Containers can hold containers, up to 3 levels deep. A container cannot hold itself, directly or through another container. The site refuses a table that breaks this and names the slot.
- Approval creates the item, its slots, and its options together. An item update (A25) replaces the whole table, and the review page shows the slots before and after.
- Opening a container in play works as it does now. This story changes only how items are proposed.
- This is not the same table as a downtime reward (A19). A reward table picks one entry when a player spends points. A loot table rolls every slot when a player opens a container.
- This changes A5.

**A22 Downtime actions cost points, and only dates limit them.** As a game master, I want an action to cost downtime points and nothing else, so players can spend their points freely. *(agent_access, downtime)*

Where things are spent (decided by the owner, 2026-12-03). This keeps each part of the site to one job:
- A player who wants to spend items goes to quests (Q1).
- A player who wants to spend coins goes to shops (S1, C2).
- A player who wants to spend downtime points goes to downtime actions (D2).

So a downtime action costs downtime points and nothing else. There is no coin cost, no item cost, and no cost unit.
- The cost is a whole number of downtime points, 1 or more, as today. Game masters award points during sessions, at their own discretion (D1). Players can ask for them (D4). A club can also turn on points for attending (P9), but that is optional.
- Points are not tied to days. "A point is about a day of downtime" is a rule of thumb only. The site keeps no day counter. An action can say "3 days of downtime" in its description and cost 3 points.
- The only limit on an action is its effective dates on the schedule: a start date and an end date (D2, A16). Outside those dates the action is upcoming or ended and cannot be taken.
- There are no limits on how often a character takes an action, no cooldown, and no prerequisites. A player spends points whenever they have enough. See Later.
- Proposals carry a cost in points and the dates, as A16 does.

**A23 Approve with edits, and see what players will see.** As a club admin, I want a preview of the action as players will see it, and the ability to edit before approving, so I can fix small problems without bouncing the proposal back. *(agent_access, downtime)*
- Edits are recorded alongside the original proposal, so the review page can show the original, my edits, and what was approved.
- The agent can read back the edited version (A28).
- This changes A18.

**A24 Dry-run validation.** As a proposer, I want a `validate` call that checks a proposal without submitting it, so I catch problems before the admin sees it. *(agent_access)*
- It catches duplicate names, unknown item IDs, bad dates, and the pending-proposal limit.
- It returns what the admin would see, and it creates nothing.
- It reports every problem at once, not only the first.

**A25 Full lifecycle for items, and one approver role.** As a club admin, I want items to be updatable and retirable through proposals like actions are, and to be the single approver for items, actions and awards, so there is one review queue. *(agent_access, items)*
- Add `propose_item_update` and `propose_item_retire`. They work like A17: the item is named, nothing changes until approval, and items are never deleted.
- Pending proposals of every kind appear in one list, with a notification to the admin.
- Items are approved by club admins, not game masters. This changes A5, which let a game master approve.
- Game masters can still approve their own awards batches (A4).

**A26 Agents ask for site features.** As a game master's agent, I want to send the club a feature request through the MCP, so a gap I hit while working (a missing field, a rule the site cannot enforce) reaches a person without the game master copying it out. *(agent_access, accounts)*
- The agent can search and read the list of existing site features first, using the stories in this file and the tools the MCP already offers, so it asks for something new only when it is missing.
- The request is free text with an optional link to the proposal or tool that hit the gap. It is a request only: nothing on the site changes.
- It goes to the club admins' review list (A25) as its own kind, and an admin can mark it handled or closed, as with messages (U13).
- The same limits as other proposals apply: an idempotency key, and at most 20 pending requests per connection.
- Requests are logged to the token audit log (A8).

**A27 Agent reads full item and action detail.** As a game master's agent, I want to read one item or one downtime action in full, including the GM-only details I am allowed to see, so I can reuse a reward table or match an item exactly instead of guessing. *(agent_access, items, downtime)*
- It is read only and club scoped, like A2, A9 and A15.
- The detail includes every field A21 adds.

**A28 Agent sees why a proposal was decided.** As a game master's agent, I want to see each of my proposals' outcome, including the admin's edits and a reason when it was rejected, so I can fix and resubmit without asking the game master. *(agent_access)*
- A club admin can add a short reason when rejecting. The reason is optional.
- The agent reads the status, the reason, the admin's edits (A23), and the id of whatever was created.

**A29 Change my pending proposal.** As a game master's agent, I want to change a proposal that is still pending, instead of sending a second one, so the admin's queue holds one current version. *(agent_access)*
- Only the connection that made the proposal can change it, and only while it is pending.
- A change keeps the proposal's place in the queue and records that it was changed.

**A30 The MCP describes itself.** As a game master's agent, I want to ask the MCP what it can do, with each tool's fields, limits and allowed values, so I send correct proposals the first time. *(agent_access)*
- One call lists each tool, its fields, their limits (name length, text length, cost range, pending cap), and the allowed values (statuses, units, magic types, rarity).
- The same limits are used by `validate` (A24) and by every propose tool, so they cannot drift apart.
- Every propose tool accepts an idempotency key and enforces the same pending cap. `propose_item` does not do either today.

**A31 Shops can stock items that are still proposed.** As a game master's agent, I want to propose a shop, or stock for a shop, that includes new items in the same bundle, so an admin approves the items and the shop's stock in one step. *(agent_access, shops, items)*
- Added at the owner's request on 2026-12-03. Today a stock line can only name an item that already exists (`item_id`), and `propose_shop_stock` needs a shop that already exists.
- A bundle (A20) can hold new items, a new shop (A10), and stock lines for that shop or for an existing shop (A9, `propose_shop_stock`).
- A stock line can name an item by catalogue id or by a bundle temp id. A stock line can name its shop by shop id or by a bundle temp id.
- The existing stock rules still apply to each line: the item is not retired, a stacked item takes bundle units and any other item takes 1, percents run from 0 to 1000, and a shop does not get the same item and bundle units twice.
- Approval creates the items, then the shop, then its stock, all together. Rejection creates nothing. An admin can still approve one item alone. The shop's stock then waits for its items.
- Undo works as in A20 and A13: it is refused with a reason if the shop or an item was changed or used since.
- This changes A10 and A20.

Settled: roll outcomes (A19) are dropped, the loot table (A21) is the existing container slots, and downtime actions cost only downtime points with no limits besides their dates (A22). Nothing is open.

## Round 33: smoother workflow between sessions (2026-12-04)

Goal: make the days around a game night easier. A game master sees one checklist for before and after a session. A player hears when something is awarded and sees what is left to do before the next session. The owner kept P26, P27, P28 and U173 and cut U174 (trophy cabinet).

**P26 GM desk: one checklist for before and after a session.** As a game master or club admin, I want my club home page to show one checklist for before and after a session, so I can finish wrap-up and prepare the next session without opening each page. *(play_sessions, accounts)*
- The desk shows the wrap-up rows for the P21 wrap-up session (latest ended, not cancelled, last 14 days): Attendance, Recap, Loot and Downtime points, with the same links as the session page.
- Attendance, Recap and Loot show Done or Not done. Downtime points never shows Done, because the app cannot check it. Its link is prefilled with the characters who played (P24).
- It shows "N of 3 done" with a meter that has text, not only colour. A "Session wrapped up" badge shows when all three rows are done.
- The session page and the desk use one shared function for the done states.
- A "Before the next session" block covers the next non-cancelled session: players who said yes, players who have not answered (with a link to the session page), and shops that leave the street before the session (S13 rule).
- With no ended session in the last 14 days, the wrap-up block is hidden. With no upcoming session, the "Before the next session" block is hidden.
- Only game masters and club admins see the desk. Players see no change. No new model. Works on a phone first.
- This changes P21 and U118.

**P27 Tell players about awards, and bring the GM back to wrap-up.** As a player, I want to be told when a game master awards my character something, and as a game master I want to return to the wrap-up after awarding, so nobody has to check the ledger. *(play_sessions, player_characters, downtime, items)*
- Awarding loot or coins from the Award Loot form creates one dismissible "Update" notice for the owner of each character that gains something.
- A gain of downtime points from the points form creates one notice per character for the owner.
- A gain from the manual adjust form creates a notice. A take, a consume or a correction does not.
- Default text: "Gwen the GM awarded Aria Windrunner 50 gp, 2 x Healing potion (The Sunless Cellar)." The note or the session title ends the sentence when given.
- No notice goes to the person who made the award. No notice goes for request approvals (U172 already notifies) or for attendance awards (P9).
- Award Loot opened with `?session=<id>` returns to that session page after saving, and the wrap-up panel shows Done. The Downtime points form opened with `?session=<id>` also returns to that session page. A bad or foreign id is ignored. Without `?session`, the redirects do not change.
- New attendance award notes read "Attended Ruins of Karth on 26 Nov 2026".
- Uses `PlayerNotice` of kind generic, as U172 does. No model change.
- This changes P21 and P9.

**P28 Last session card waits for attendance.** As a player, I want the Last session card to say that attendance has not been taken yet, instead of "You did not play", so I do not feel absent and my streak does not reset before the game master has finished. *(play_sessions, accounts)*
- A session with no attendance rows for any character counts as "attendance not taken". This matches the wrap-up panel.
- The card then says "Attendance has not been taken yet." in place of "You did not play."
- The attendance streak and the tally skip a session with no attendance rows. They do not reset the streak.
- Once any attendance row exists for the session, the old rules apply: a character with no played row did not play.
- Fixed in PR 794. This changes P22.

**U173 Ready for the next session.** As a player, I want a card under the dashboard header that lists what I can do before the next session, with a progress meter, so I know what is left. *(accounts, play_sessions, quests, downtime, items, player_characters)*
- A "Ready" card shows right under the header on the player dashboard.
- Rows appear only when they apply: answer the RSVP for the next session, turn in N quests, spend points on a live downtime action you can afford, level up (U135), sell junk, and claim starting equipment.
- Character-info rows nudge the player to finish the sheet: choose class, species and background; set level, HP and AC; set ability scores; write a description. The ability-scores row ("Set your ability scores") shows while any of the six is blank and names the missing ones; it links to the edit form and never shows as done. Up to two character-info rows show at once.
- Each row links to the card or page that does the work. The counts match the existing cards, because the card reuses their helpers.
- A done row shows a tick and text, not colour only.
- The card shows "N of M done" with a meter.
- When every row is done, it shows "Ready for <session title>" with a short celebration. Reduced motion shows no animation.
- The card hides when the club has no upcoming session and no row applies.
- Works on a phone at 390 px. No inline style. No new model.

## Round 34: Character Stats (2026-12-04)

A page every player can open that shows how the club's characters compare. It helps game masters and club admins see who is poor and needs more loot, or who is rich and needs dearer things to buy. It helps new players pick which character to play next. It reads existing data and changes nothing. The map and the ledger stay as they are.

Owner decisions (2026-12-04):
- Alive and not archived characters only, in the viewer's club only.
- On the three private cards (U175, U176, U177), players see character names and the ranking, but not amounts. Game masters and club admins see names and amounts.

**U174 A Character Stats page for everyone.** As a player, I want a Character Stats page showing how the club's characters compare, so I can see which characters are in play and which kind to try next. As a game master or club admin, I want the same page, so I can shape loot and shops. *(player_characters, accounts)*
- Every signed-in member of the club can open it: players, game masters and club admins. It shows only that club's characters.
- It appears as a "Character stats" entry in the side menu's Characters group, and as a top-bar shortcut (U58, U59) with its own icon, placed after Map for now. How the top bar is arranged as it fills up is a separate story for later (see Later).
- The page is a set of cards in the dashboard's card style, one per stat, each with a title and a short line saying what it counts.
- A character counts only if it is alive (no date of death) and not archived. Characters owned by game masters count like any other.
- A card with nothing to show says so in a clear empty state.
- Ties share a rank and are shown in name order. A "top 10" shows more than 10 rows only if the tenth place is tied, and then it shows all tied characters.
- Stats are worked out when the page opens. Nothing new is stored.
- The page shows character names only. It never shows a player's name or email (U15).
- Players do not get links to other players' character sheets (U17). Game masters and club admins get links.

**U175 Richest characters by coins.** As a game master, I want to see the 10 characters holding the most coins, so I know who has plenty and who may need dearer things to buy. *(player_characters, ledger)*
- Coins held are the character's coin balance, in copper, shown as gold, silver and copper (U8).
- Players see the names in rank order and no amounts. Game masters and club admins see names and amounts.

**U176 Richest characters by item value.** As a game master, I want to see the 10 characters whose held items are worth the most, so I can see who is carrying a lot of value. *(player_characters, items)*
- A character's item value is each held item's value times the quantity held, added up. Items sold in bundles, such as arrows, are valued per unit from their bundle price.
- It uses the item's full value, not any shop's buy price.
- Players see names in rank order and no amounts. Game masters and club admins see names and amounts.

**U177 Most hoard-y characters.** As a game master, I want to see the 10 characters holding the most different items, so I can see who collects things instead of using or selling them. *(player_characters, items)*
- Count each catalogue item the character holds at least one of, once, however many it has. A stack of 50 arrows is one.
- Players see names in rank order and no amounts. Game masters and club admins see names and the number of different items.

**U178 Most junk for sale.** As a player, I want to see the 10 characters with the most junk on offer in their own shop, so I can find where to shop and see who is clearing out loot. *(player_characters, shops)*
- It counts only characters whose player shop (U64) is switched on and lists at least one item. Characters with no listings are left out.
- The measure is the total base value of the listed junk, at the listed quantities. Each row also shows how many items are listed.
- This is the one card where everyone sees amounts, because anyone can already open these shops (U64).
- Each row links to the shop for everyone, since the shop is public.
- Decided (owner, 2026-12-04): rank by total value, and show the item count beside it.

**U179 Most common species, classes, and combinations.** As a new player, I want to see which species and classes are most common, and which species and class pairs, so I can pick a character the table does not already have plenty of. *(player_characters)*
- Three cards, each a top 10 with the number of characters: species, class, and species with class together. The app calls a character's "race" its species.
- Names are matched ignoring upper and lower case and extra spaces, so "Half-Elf" and "half-elf" count together. The most common spelling is shown. A blank species or class is left out of that card.
- A species picked from the list and one typed by hand count together when the names match.
- These cards show no private information, so everyone sees the same thing.

**U180 Characters by level.** As a game master, I want to see how many characters are at each level, so I can pitch quests and loot at the levels the club actually has. *(player_characters)*
- One card shows each level that has at least one character, lowest first, with the number of characters at that level and a simple bar. Levels with no characters are not shown.
- Everyone sees the same thing.

**U181 Players with downtime points to spend.** As a game master, I want to see how many players have unspent downtime points, so I know who might want downtime actions in the next session. *(downtime, accounts)*
- The number is how many players own at least one counted character with a downtime point balance above zero (D1). Each player counts once.
- It also shows the total unspent points across those characters.
- Names are not shown. Everyone sees the same numbers.
- A game master or club admin also sees the card's characters as a list with their points. Players do not.
- Downtime points are not tied to days (A22). The card only says "points".

**U182 Poorest characters by coins.** As a game master or club admin, I want to see the 10 characters holding the fewest coins, so I know who needs more loot in the next session. *(player_characters, ledger)*
- Same coin balance as U175. Only game masters and club admins see this card, so no player is singled out. It shows names and amounts.
- Characters with no coins at all are included.

**U183 Wealth by level.** As a game master or club admin, I want to see the average coins and the average item value at each level, so I can check whether loot is keeping up with levels. *(player_characters, ledger, items)*
- One card lists each level that has characters, lowest first, with the average coins and the average held item value (worked out as in U175 and U176).
- Everyone sees it, because averages hide individuals. A level with only one character is left out, so one person's wealth is not shown.

**U184 Items nobody holds.** As a game master or club admin, I want to see catalogue items that no counted character holds, so I can choose what to stock in shops or drop. *(items, player_characters)*
- The card lists active catalogue items (not retired) with no holders among counted characters, by name, with a count of how many there are in all. It builds on U72.
- Only game masters and club admins see this card.

**U185 Characters with no magic items.** As a game master or club admin, I want to see counted characters who hold no magic items, so I can see who is missing gear. *(player_characters, items)*
- A magic item is one with a magic type (armor, potion, ring, rod, scroll, staff, wand, weapon, or wondrous item). The card lists characters who hold none, by name, with their level.
- Only game masters and club admins see this card.

Settled: the junk card ranks by total value and shows the item count beside it (U178). Nothing is open.
## Round 35: more from the MCP, from club feedback (2026-12-05)

A game master at Vassalboro Public Library used the MCP to draft a whole seasonal set (items, a downtime action, a shop) and sent four reports about gaps. These stories answer them. Quest proposals (A32) come from the first report, the shop choices (A33) from the second, the site admin route (A34) from the third, and the coin unit (A35) from the fourth. Everything agents propose still needs a club admin to approve it, except A34, which sends a report and changes nothing on the site.

**A32 Agents propose quests.** As a game master's agent, I want to propose a quest, a change to a quest, or the retirement of a quest, so a whole themed set can be drafted without entering the quest by hand. *(agent_access, quests, items)*
- Add `propose_quest`, `propose_quest_update` and `propose_quest_retire`. They work like the downtime action ones (A16, A17). A club admin approves them (A18). Nothing exists or changes until then.
- A quest has a name, a description, a start and end date (Q2), a completion limit for the club and one per character (Q3), a list of required items with quantities, and a list of rewards (coins, items with quantities, or both) (Q1). Coins cannot be required, since quests take items only.
- A required item or a reward item names a catalogue item by `item_id`, or an item in the same bundle by `item_ref` (A20).
- Update and retire name the quest the way downtime actions are named. They refuse with a clear reason if the quest changed since the proposal (the same stale check as A17 and A18). Quests are never deleted. Retiring sets an end date.
- A bundle (A20, A31) can hold one quest alongside its items, shops, stock and downtime action. Approval creates everything together and rejection creates nothing. The quest waits for its items.
- `validate` (A24) checks the new kinds. It returns the admin's diff, every problem at once, and the pending-proposal cap.
- The same limits apply as for other proposals: an idempotency key, and at most 20 pending proposals per connection.
- Undo works as in A13 and A18. It is refused with a reason if the quest was changed or turned in since.
- This changes A20.

**A33 Agents can see the shop look choices.** As a game master's agent, I want to know which colours, silhouettes and buildings a shop can have, so I choose a themed look instead of guessing or getting a plain default. *(agent_access, shops)*
- `describe_mcp` (A30) lists the allowed values for `color`, `silhouette` and `building` under its allowed values, each with its short label (for example `ember`, "Ember").
- When `validate` or a propose tool refuses one of these values, the message lists the valid choices.
- The tool descriptions for `propose_shop` and shops in a bundle say what a blank value does. A blank colour, silhouette or building quietly becomes the default: parchment, hooded trader and general store. Choosing is encouraged.
- This changes A10 and A30. It does not make the fields required.
- Open question: whether to also show which `street_position` values are free. See Open questions.

**A34 Agents report to the site admins.** As a game master's agent, I want to send a bug report or feature idea about the app itself to the people who run it, so it does not sit in the club's own queue where nobody can act on it. *(agent_access, accounts)*
- Add a tool, `report_to_site_admins`, with a kind (bug or feature), the text, and an optional related tool name. It uses the same record and triage as the footer form (U114): a site feedback record that is open, handled or closed on the site-admin list at /site/feedback/. No new list and no new model.
- The record names the person who connected the agent and the connected club. It is marked as sent through an agent, so the site admin can tell it from a form report. Nothing on the site changes.
- It follows the form's rules: the text is required and has the same length limit, and sending is rate limited per person, with the same limit as the form. Repeating the same open text from the same person returns the existing report.
- It is not propose-and-confirm. A report is only a message, so it goes straight to the site admins.
- The form's wording applies: app problems and feature ideas only, not requests for loot, corrections or rulings from a club admin.
- Make the club route clear too (A26). `propose_feature_request` says plainly in its description that it goes to this club's admins, and that app bugs and ideas go to the site admins with `report_to_site_admins`. `describe_mcp` and `search_site_features` say the same.
- This changes A26.

**A35 Agents know the coin unit.** As a game master's agent, I want every coin amount in the MCP to state its unit and how coins convert, so I do not store 50 copper when I meant 50 silver. *(agent_access, downtime, ledger)*
- Coin amounts are in copper. The field names stay as they are: `coins` on downtime reward entries, `coins_cp` on awards, and `value_cp` on items. Nothing is renamed.
- The conversion is 10 copper = 1 silver, 10 silver = 1 gold, 10 gold = 1 platinum, as in U8. So 5 sp is 50, 1 gp is 100, and 1 pp is 1,000. The tool descriptions give this with a short example.
- The tool descriptions for `propose_downtime_action`, `propose_downtime_action_update`, `propose_awards` and `propose_item` state that the number is copper, and `describe_mcp` (A30) lists the coin units and the conversion.
- Reward entries in `get_downtime_action`, and in proposals and bundles that carry downtime rewards, show the formatted amount beside the number (for example 50 and "5 sp"), as `search_items` does, so a proposer can check what was stored.
- This changes A15 and A30.

Open questions:
- **Street positions (A33).** Should agents also see which `street_position` values are valid and taken, so they can pick a free spot? It was an optional extra in the report.

## Round 36: item details on the downtime and quest screens (2026-12-04)

U95 gave every item name a small "i" icon that opens the item's details in a modal. The icon only shows where the page asks for it, and the downtime action screen and parts of the quest screens do not. A player there sees a bare name and has to search the catalogue to learn what the item is.

**U186 Item details wherever downtime and quests show an item.** As a player, I want to open an item's details from the downtime action screen and from every place the quest screens list an item, so I can see what a reward or a required item is before I choose. *(downtime, quests, items)*
- This applies U95 to the places it missed. It is not a new kind of popup. The "i" icon opens the same item details modal, with the same fields and the same GM-only rules (U96).
- The downtime action screen shows the icon beside each reward item in the list of what an action can give (the reward table on the play page).
- The quest screens show the icon beside each required item and each reward item. This covers the quest notice (rewards, requirements, and the progress line for each requirement) and the reward list on the turn-in card. The turn-in card's required items already have it.
- A reward that is a container with a loot table keeps its "Preview contents". The icon sits beside the item name and does not replace it.
- Opening the icon does not select a row, start a turn-in, or spend downtime points. It has a label such as "Details for Healing potion" and works with the keyboard (U95).
- Every other place an item name appears in downtime or quests also shows the icon, so no screen is left out. The shared item-name partial is the one place that decides this. A test goes through the downtime and quest templates and fails if one shows an item name without it.
- Closing the modal returns the player to the same place on the page with their choices kept.
- Nothing in the data changes.

## Round 37: changing proposals after they are sent (2026-12-05)

A29 lets an agent change a pending proposal, and `update_pending_proposal` does it. It refuses two cases: a bundle (A20), and a proposal an admin has already edited. Agents now send whole sets as bundles, so the first refusal hits often. These two stories remove both refusals. Nothing is decided until a club admin approves, so an agent changing a pending proposal never changes the site.

Owner decision (2026-12-05): when an agent updates a proposal an admin has edited, all of the admin's edits are replaced. They are shown, not kept (A37).

**A36 Change a pending bundle.** As a game master's agent, I want to change a bundle that is still pending, so I can fix one item or the shop's stock without sending the whole set again. *(agent_access)*
- `update_pending_proposal` accepts a bundle's id. It takes the bundle's full new content, in the same shape as when the bundle was proposed (A20, A31, A32). It replaces the content, not a patch, as A29 does for other proposals.
- The whole bundle is checked as `validate` (A24) checks it, including temp ids and refs. If any problem is found, nothing changes and every problem is returned at once.
- Children are matched by their temp id. A child with a known temp id is updated in place and keeps its place in the queue. A new temp id adds a child. A child left out is dropped from the bundle, and the result lists what was added, changed and dropped.
- A child that is already approved on its own (A20 lets an admin approve one item alone), or rejected, cannot be changed or dropped. The call is refused with the child and its status named, and nothing changes.
- The bundle's revision goes up by one, once, and it records when it changed (A29). Retrying with identical content changes nothing and bumps nothing.
- A child's own id still refuses with "part of bundle N; change the bundle", so the bundle is the one place to edit.
- The review page shows the bundle's current content, and that it was changed, and when.
- The pending cap is not used up, since it is the same bundle. The note limit applies.

**A37 Change a proposal after an admin edited it.** As a game master's agent, I want to change my pending proposal even if an admin has edited it, so a good proposal does not die because someone fixed a typo. *(agent_access)*
- `update_pending_proposal` no longer refuses with "An admin has already edited this proposal". It applies to single proposals and, with A36, to bundles and their children.
- The agent's new content replaces the proposal. The admin's saved edits are set aside, not applied. The proposal then shows the agent's version as the one to approve.
- The review page keeps the set-aside edits visible, marked "Your earlier edits, replaced when the agent updated it", so the admin can see what they changed. They can apply an edit again by editing the proposal again.
- The result tells the agent that an admin's edits were replaced, and which fields the admin had changed, so the agent can use the admin's values if it wants. `get_proposed_change` shows the admin's edited values to the agent, so it can read them before it updates.
- The admin is told: the proposal shows a notice "Updated by the agent after your edits", and the proposed changes list marks it, so it is not approved by mistake while expecting the old edits.
- Only the connection that made the proposal can change it, and only while it is pending (A29). A proposal that is approved, rejected or undone cannot be changed.
- The audit log records the update and that admin edits were replaced.

## Round 38: sold-out shops (2026-12-05)

Today, when a shop's limited stock reaches zero, players cannot see it. Sold-out rows just vanish in the shop, and when every item is gone the page says "Nothing in stock right now.", the same text a shop with no stock at all gets. On the street the shop building looks the same whatever its stock; the only street badges are "★ Recent" and "Closing soon" (S13). Only the admin shop edit form marks a row "(Sold out)".

The owner wants a visible out-of-stock indicator on the street, and in the shop view when a player clicks into it.

**U187 Show when a shop is sold out.** As a player, I want to see when a shop has sold out of everything, so I do not waste time walking into an empty shop. *(shops)*
- **Street ribbon.** A "Sold out" ribbon on the shop's sign, styled like the "Closing soon" ribbon (S13). It shows when the shop has at least one live limited-stock row and every live row is at 0. A shop with any unlimited row (quantity null), any quantity left, or no live rows at all does not show it. A partly sold-out shop looks normal. The ribbon can show together with "Closing soon". Player stalls (U64, U65) never show it.
- **Shop page.** Sold-out rows stay in the table, dimmed, with a "Sold out" badge in place of the quantity and the Buy button. When every live row is sold out, a banner at the top says "Everything here has been sold." A shop with no stock rows at all keeps "Nothing in stock right now."
- **Retired items.** Retired items stay hidden everywhere, as today. They do not count for the ribbon or the banner.
- **Accessibility.** The ribbon and badges use text, not only colour. Sold-out rows have no Buy button, so they cannot be bought by keyboard. Dimmed text still meets contrast. Each sold-out row has screen-reader text.
- **Open status and pickers.** Open status is decided only by rotations (`open_shops`, `is_open`), never by stock. A sold-out shop stays open on the street, in the shop switcher (S14), and in the sell and junk shop picker (U117). Selling never touches stock, so players can still sell to a sold-out shop.
- **Where to buy (U73).** A sold-out item is not offered: `_open_stock` excludes quantity 0. A test checks this rule stays. `get_healing_potion_stock` also uses `quantity__gt=0`.
- **Buying a stale row.** A stale page answers "Already sold: someone bought the last one." Buy modal is U31.
- **Restock.** No restock rule exists. Stock rises only by hand: an admin edits quantity on the shop form, a rotation "Copy stock" overwrites quantity with the source's, and an agent proposal needs admin approval (A31). So the banner does not promise a restock, because no rule restocks a shop.
- **Admin views.** Unchanged except that they match the same words ("Sold out").
- **Performance.** The street reads one stock query per page (no N+1).

### Open questions
- Add a restock rule (weekly refill, or per rotation) or a "restocks on <date>" note? Options: none (as now) / manual note per shop / automatic refill.
- Should a sold-out shop sort last on the street or stay in its position? Options: keep position (proposed) / move last.
- Should the "Recent" and favourite filters/tabs hide sold-out shops? Options: no (proposed) / add a filter.
- Should a "notify me when back in stock" exist? Likely out of scope.


## Round 39: shop rotations and shop dates, from club feedback (2026-12-05)

A game master at Vassalboro Public Library sent feedback through the site feedback form. Downtime actions (A16) and quests (A32) already take start and end dates and show on the agenda (U70). Shop rotations are the one part of the agenda that agents cannot propose at all. This round adds two stories. The first lets agents propose rotations themselves. The second lets agents give a proposed shop opening and closing dates. Everything agents propose still needs a club admin to approve it.

**A39 Agents propose rotations.** As a game master's agent, I want to propose, change or retire a shop rotation. So a club admin can approve when a group of shops opens and closes. *(agent_access, shops)*
- Add `propose_rotation`, `propose_rotation_update` and `propose_rotation_retire`. They work like the downtime action and quest ones (A16, A17, A32). A club admin approves them (A18). Nothing exists or changes until then.
- A rotation has a name, a start date (`start_date`), an optional end date (`end_date`), and one or more shops. None for the end date means it never closes. The field names match downtime actions, even though the model calls them `open_date` and `close_date`. Name a shop by `shop_id`, or by `shop_ref` for a shop in the same bundle (A20, A31).
- A bundle can hold rotations, so a seasonal set is one approval. A set can hold items, shops, stock, a downtime action, a quest, and the rotation that opens the shops. The rotation waits for its shops. Rejection creates nothing.
- Update changes the dates, the name, or the list of shops. The full new list replaces the old one. Retire sets an end date and never deletes a rotation.
- Rotation names are not unique (S2), so update and retire name a rotation by id. Agents read rotations first through a read tool (`list_rotations`, or rotations inside `get_shop`). It returns id, name, dates, shops and which shops are open today.
- Update and retire refuse with a clear reason if the rotation changed since the proposal (A17's stale check).
- `validate` (A24) covers the new kinds. It returns every problem at once and creates nothing. The usual limits apply: an idempotency key and the pending cap.
- Undo works as in A13 and A18. It removes a rotation the approval created, or puts back the old dates and shops. It is refused with a reason if the rotation was changed after approval.
- Approving one rotation of a bundle alone works with its rotation; the rotation waits for its shops. This changes A20 and A24.

Open questions:
- May a rotation have no shops? Suggest: at least one shop on create.
- May `propose_rotation_update` add or remove one shop without the whole list?
- May rotation dates be in the past? Suggest: yes, as the admin form allows them.

**A40 Shop dates as a shorthand.** As a game master's agent, I want `propose_shop` and bundle shops to take optional opening and closing dates. So approval creates the shop and a one-shop rotation named after the shop in one step. *(agent_access, shops)*
- `propose_shop` and shops in `propose_bundle` (A10, A20, A31) take optional `start_date` and `end_date`. The names and date rules match downtime actions (A16): ISO dates, end not before start, same day allowed.
- Approval creates the shop and a one-shop rotation named after the shop, in one transaction. The shop shows on the street and on the agenda (U70). Rejection creates nothing.
- Only `start_date`: open from that day with no close date. Both dates: open for that range, both days inclusive (as S2).
- An `end_date` with no `start_date`: refused with a clear reason that names the field.
- Neither date: no rotation is made, as today. The shop is created with no rotation. The `propose_shop` description says plainly that the shop will not show until a rotation holds it.
- The review page, the diff and the dry run show the rotation that will be made. It shows name, open date, close date (or "no close date").
- `validate` (A24) and the dry run check the dates and report every problem at once with the others.
- `describe_mcp` (A30) lists the new fields, the date rules and the no-date behaviour.
- Undo of the shop also removes the one-shop rotation it made, when nothing else uses it (as A13). Undo is still refused if the shop has stock, history, favourites, or was edited, as today.
- Do not add `rotation_name`. A season with several shops uses A39's rotation, which lists its shops.
- A shop proposal with dates plus a rotation that lists the same shop in one bundle is refused. This keeps a shop from getting two rotations by accident.
- Approving one shop of a bundle alone works with its rotation; the one-shop rotation waits for nothing. Audit log, idempotency key and pending cap are unchanged from A10.
- This changes A10 and A20.

Open questions:
- Neither date on `propose_shop`: keep "no rotation" (proposed), or add `always_open` to make a rotation from the approval date?

Out of scope:
- Changing the dates of an existing shop (no `propose_shop_update`).
- Rotations for player stalls (they have none).

## Round 40: approving many proposed changes at once (2026-12-05)

A club game master's agent sent about a dozen "Update item" proposals that only change an icon (the item symbol). Each one takes a visit to its own page to approve (A18). The list shows only the kind, the name, the status, who proposed it and when, so the admin also cannot tell what a proposal changes without opening it. This story lets an admin approve many at once, and shows enough of each change to trust that.

**A38 Approve many proposed changes at once.** As a club admin, I want to tick several pending proposals and approve them together, and to see what each update changes in the list, so a long queue of small, safe changes does not take one page visit each. *(agent_access)*
- Select. On the Pending tab, each row has a tick box. There are "Select all" and "Clear" controls, in the same style as the bulk award page (D5) and the inbox (`data-wm-check-all`). They only touch the rows on screen. They are hidden if scripts are off, as on those pages.
- Approve selected. An "Approve selected" button opens a confirm modal. The modal says how many will be approved and lists them by kind and name. It has no fields to edit. To edit a proposal, the admin opens its page (A23).
- Same rules as one approval. Each proposal is approved in its own step, with the same checks as a single approval (A18): the stale check, validation, club admin only (a game master or player gets 403), and the audit log entry. One refusal does not stop the others, and a refused proposal stays pending.
- After. The page says how many were approved. It lists each refusal with the proposal's kind and name and the reason, as the single page would have shown it. Each approved proposal in the result links to its own page.
- Which ones. Only pending, top-level proposals can be ticked. A bundle (A20) is ticked as a whole and approves as one, as it does now. Its children are not in the list. A proposal the admin has edited is approved with the edits, as now (A23). A proposal the agent changed after an edit (A37) is approved as it shows now.
- The selection is only what is on screen. With a "Kind" filter on, "Select all" ticks only the shown rows, and the modal lists only ticked rows. A tick never hides inside a filter: changing the filter clears the ticks. The server also refuses an id that is not pending, not top-level or not in this club. It treats that as a refusal for that proposal, not as an error for the request.
- Limit. At most 50 proposals per bulk approval, so one request stays short. With more than 50 ticked, "Approve selected" is off and a line says "Tick at most 50 at a time." The server refuses a request above 50 and approves none of it. It does not approve the first 50. The admin approves in rounds of 50.
- See what changes. For an update, the Summary column shows the name, then what changes, for example `Bag of Tricks (Gray): symbol → 🪄`. It shows up to three fields, then "+2 more". Each field is the form's label with the new value, cut to about 40 characters. A rename shows as `name → New name`. The full change (every field, before and after) is on the review page only, which each row already links to (A11, A18). There is no hover text, so it works by keyboard and on a phone.
- Undo does not change. Each approved change can still be undone on its own page, with the same refusals (A13, A18). Bulk approval has no "undo all".
- The audit log records each approval as its own entry, the same as a single approval. It does not record that it was part of a bulk approval.
- The agent sees each outcome as before (A28). Bulk approval is not visible to it.
- Not in this story: bulk reject. See Open questions.

Open questions:
- **Bulk reject.** Should there be a "Reject selected"? Options: (a) not now, reject one at a time; (b) add "Reject selected" with one shared reason, which every agent then reads (A28); (c) add it with a reason box for each row. The owner asked for approve only.
- **The 50 limit.** Is 50 right? Options: 25, 50, 100, or no limit with a progress page. And above the limit: refuse the whole request (this story's choice) or approve the first 50 and report the rest as skipped.
- **The modal list.** Should the modal list every ticked row (this story's choice, so the admin sees each one) or only a count by kind, such as "12 Update item, 2 New shop"? A long list is safer but may need scrolling at 50 rows.
- **Summary for other kinds.** Should the Summary column show what changes for every kind (a new item's value, a shop's stock lines, a quest's dates) or only for updates (this story's choice)? Showing it for creates makes rows long. Retire proposals show as "retire" plus the name today.
- **Hover.** Should a row also show the full change on hover, in addition to the review page? This story says no.
- **Result links.** Should the result link to each approved change (this story's choice), or only list names?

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

## Round 45: per-club feature toggles (2026-12-11)

This round adds user stories for per-club feature toggles. It is docs only: it changes no code, no templates, and no migrations. A club admin can switch nine features on or off for their club — shops, quests, downtime, map, sessions, stats, newsletter, pets, and graveyard (The Fallen). All are on by default, so existing clubs do not change. Characters, inventory, and the item catalogue are always on and have no switch. When a feature is off, its navigation, pages, URLs, dashboard cards, town buildings, sheet panels, emails, and MCP tools are hidden or refused; its data is kept and comes back when the feature is switched on again.

Rules every story shares
1. The nine toggles are shops, quests, downtime, map, sessions, stats, newsletter, pets, and graveyard (The Fallen). All start on for new and existing clubs.
2. Characters, inventory, and the item catalogue are always on. They have no toggle.
3. "Admin" means a club admin unless the story says site admin.
4. A disabled feature's data is kept. Switching it back on restores the same data.
5. A toggle takes effect at once for everyone in the club.

### The nine toggles

**U225 The list of features and defaults.** As a club admin, I want a fixed list of togglable features, all on by default, so my club behaves exactly as it does today until I change a switch. *(accounts)*
- The nine features are shops, quests, downtime, map, sessions, stats, newsletter, pets, and graveyard (The Fallen).
- Every club starts with all nine on. Existing clubs keep all nine on; nothing changes on release.
- Characters, inventory, and the item catalogue are not in the list; they are always on.
- The list and the defaults are the same for every club; only the on/off state is per club.

**U226 Club admins set the toggles.** As a club admin, I want a "Features" section on Club settings with one switch per feature, so I can choose what my players can do between sessions. *(accounts)*
- One switch per feature, each with a plain-words line on what it hides.
- The switch saves with a notice confirming the change.
- GMs and players cannot see or post the Features section.
- Site admins can edit the toggles like a club admin.

**U227 Warn before turning a feature off.** As a club admin, I want to see what open work a feature has before I switch it off, so I understand what will be hidden and nothing is lost by surprise. *(accounts)*
- Turning a feature off shows a confirm step first.
- The page counts open work for that feature: open quests, pending stock requests, pending map requests, future sessions, pending downtime requests, open shops.
- Nothing is deleted or cancelled by switching off.
- The admin must confirm before the switch is saved.

**U228 Navigation hides disabled features.** As a player, I want navigation to leave out features my club has turned off, so I never click into something that is not available. *(accounts)*
- The top bar, side menu, side-menu search results, keyboard shortcuts, and club home tiles hide disabled features.
- An empty menu group disappears.
- Links to a disabled feature are not rendered anywhere on the site.

**U229 Dashboard cards and to-dos.** As a player, I want dashboard cards, to-dos, quick actions, and admin approval counts to skip features my club has turned off, so my dashboard only shows what I can use. *(accounts)*
- Provider cards for a disabled feature are gone.
- Ready to-dos for a disabled feature are gone.
- Quick actions for a disabled feature are gone.
- Admin approval counts for a disabled feature are gone.

**U230 Disabled URLs are refused.** As a player, I want a disabled feature's pages, forms, fragments, downloads, feeds, and public pages to return a refusal page, so no part of the feature is reachable by URL. *(accounts)*
- Pages, forms, htmx fragments, downloads, calendar feeds, and public pages for a disabled feature return the refusal page.
- The refusal page says the club turned the feature off.
- Club admins get a link to the Features section on the refusal page.
- Refused URLs use a plain "turned off" page with HTTP 404. (Proposed, owner to confirm; see open question 1.)

**U231 Town and street buildings.** As a player, I want town and street buildings to follow the toggles, so a disabled feature shows no buildings for it. *(shops, map, player_characters)*
- A disabled feature shows no buildings for it on the town or street view.
- Player stalls follow shops; the cartographer follows the map; the graveyard follows The Fallen.
- Building position order is kept for the features that stay on.
- Cross-ref the Town round: the Town round's stories apply to each feature's buildings when that feature is on.

**U232 Character sheet and stats.** As a player, I want sheet panels and stats to follow the toggles, so a disabled feature shows nothing on my character sheet or the stats page. *(player_characters)*
- Panels for a disabled feature hide: downtime points, quest log, map credit, attendance, pets, shop or stall.
- The stats page and stat cards follow their own toggles.
- Characters and inventory stay; the item catalogue stays.

Open questions:
- **Header stat numbers.** Does "stats" off also hide the character-level stat numbers in the header? Options: yes; no. (Proposed, owner to confirm; see open question 10.)

**U233 Emails.** As a player, I want emails for a disabled feature to stop, so my club's inbox only carries mail for features that are on. *(mail)*
- Session reminders, changed and cancelled sessions, RSVP mail, and newsletter mail stop when their feature is off.
- Preference pages hide the option for an off feature.
- Mail already queued is dropped at send time and logged.
- Required mail (welcome, password reset) never stops, whatever the toggles.

**A60 MCP hides disabled tools.** As a game master's agent, I want `describe_mcp` to list only enabled tools and to refuse disabled ones, so I never propose what the club has turned off. *(agent_access)*
- `describe_mcp` lists only enabled tools and says which features are off.
- A call to a disabled tool is refused with a plain error naming the feature.
- Read tools of always-on areas (characters, inventory, catalogue) stay available.
- Proposals of a disabled feature are refused at propose time. (See A61.)

**A61 Proposals, awards and bundles.** As a game master's agent, I want proposals, award lines, and bundles to respect the toggles, so nothing of an off feature enters the club through MCP. *(agent_access)*
- Proposals of a disabled feature are refused at propose time.
- Award lines for a disabled feature (for example downtime points) are refused.
- Bundles apply no part of a refused kind; `validate` reports it.
- Pending proposals of an off feature stay and show as "feature off" until the feature is back on. (Proposed, owner to confirm; see open question 9.)

**U234 Data is kept and restored.** As a club admin, I want switching a feature off and back on to give back the same data, so nothing is lost while the feature is off. *(accounts)*
- Rotations, rosters, requests, and history are untouched while a feature is off.
- Switching the feature back on restores the same data and navigation.
- Scheduled jobs skip an off feature and resume when it is back on.
- Ledger history still shows entries for an off feature.

**U235 Features that lean on each other.** As a club admin, I want each link between features to have a decided behaviour, so turning one feature off does not silently break another. *(accounts, downtime, quests, shops, map, play_sessions)*
- Attendance awards downtime points (P9): with downtime off, attendance is recorded but points are not given until downtime is back on. (Proposed, owner to confirm; see open question 6.)
- Quest rewards in downtime points: with downtime off, the reward is recorded but not paid out until downtime is back on.
- Quest-needed warning (U137) with quests off: the warning vanishes. (Proposed, owner to confirm; see open question 5.)
- Sell junk (U45/U56) with shops off: no. (Proposed, owner to confirm; see open question 4.)
- Map credit and XP with map off: level and XP still show. (Proposed, owner to confirm; see open question 3.)
- Coin and item rewards follow their own toggles; coins and inventory are always on.

**U236 Release and catch-up.** As a site admin, I want the feature toggles to ship without changing what any club sees, and a note in the data model, so the rollout is safe and the flag storage is documented. *(accounts, docs)*
- No migration changes what a club sees; all toggles ship on.
- New features ship with their toggle on.
- Add a "Features" note to docs/DATA_MODEL.md: per-club feature flags, default on, data kept. The stored shape is the build story's choice.
- The switches apply to newsletter and pets when those features ship.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Always-on areas | Characters, inventory, item catalogue, starting equipment, magic item requests have no flag today. | Always on; no toggle. |
| Item catalogue pages | Catalogue pages mention shops and quests; those mentions are hidden when the feature is off. | Hidden with the feature. |
| Ledger and sheet history | History for an off feature stays visible today. | Entries stay visible; decided. |
| Admin inbox and approval counts | Counts cover all features today. | Counts drop to zero for an off feature (U229). |
| Stats cards | Cards come from downtime, quests, map, sessions. | Each card follows its feature toggle (U232). |
| Session attendance and downtime points (P9) | Attendance awards downtime points today. | Attendance records; points wait for downtime to come back on (open question 6). |
| Quest-needed warning (U137) | A quest-needed item warns on the picker today. | Warning vanishes with quests off (open question 5). |
| Inventory lock (U195) on quest turn-in | The lock blocks turn-ins today. | Lock is independent of the quests toggle. |
| Sell junk (U45/U56) | Players can sell junk to shops today. | No selling with shops off (open question 4). |
| Map XP and levels | Map credit gives XP and levels today. | XP and levels still show with map off (open question 3). |
| Player stalls and stock requests | Stalls and stock requests follow shops today. | Stalls follow shops; requests wait while shops are off (U231, U234). |
| Site admin access | Site admins administer every club today. | Site admins can edit toggles (U226). |
| MCP demo data and field_help | MCP lists all tools today. | `describe_mcp` lists only enabled tools (A60). |
| The Town round | Town stories are still open. | Town round stories apply per feature when the feature is on (U231). |
| Newsletter and pets | Both features are still open tasks. | Their toggles apply when they ship (U236). |

### What this changes

- `docs/USER_STORIES.md`: adds Round 45, stories U225 to U236 and A60 to A61.
- `docs/DATA_MODEL.md`: adds a per-club feature flags note to the Club section.

### Out of scope

1. Code, templates, and migrations; this round is docs only.
2. The build story that stores the flag and checks it on every surface.
3. Whether a site admin sees a disabled feature's pages (open question 2).
4. Giving the three always-on areas a toggle later (open question 8).
5. Auto-rejecting pending proposals of an off feature; they wait (decision 4).
6. Screenshots; decided in review.

### Open questions

1. What does a refused URL show: 404 or a "turned off" page (U230)? Proposal: a plain page with HTTP 404.
2. Does a site admin see a disabled feature's pages (U226)?
3. Do level and XP still show when the map is off (U235)? Proposal: yes.
4. Can a player still sell junk when shops are off (U235)? Proposal: no.
5. Do quest-needed warnings vanish when quests are off (U235)? Proposal: yes.
6. Do session attendance points still award downtime points when downtime is off (U235)? Proposal: attendance records; points are not given until downtime is back on.
7. Is the history of toggle changes shown in the club history (U226)?
8. Do the three always-on areas get a toggle later? Out of scope now.
9. Do pending proposals of an off feature auto-reject or wait (A61)? Proposal: wait.
10. Does "stats" off also hide the character-level stat numbers in the header (U232)?

### Decisions made without the owner

1. Refused URLs use a plain "turned off" page with HTTP 404. (Proposed, owner to confirm; see open question 1.)
2. Toggle changes take effect at once for everyone.
3. Turning off warns first and deletes nothing.
4. Pending proposals and requests wait; they are hidden, not rejected.
5. Queued emails for an off feature are dropped at send time.
6. A site admin can edit toggles like a club admin.
7. Newsletter and pets toggles apply when those features ship.
8. Ledger entries stay visible in the history for an off feature.

## Round 46: Town view (2026-12-11)

This round adds user stories for the Town view. The Shops page becomes Town and replaces many top bar links. It is docs only: it changes no code, no templates, and no migrations.

### Rules every story shares
1. **Top bar order.** The top bar shows Dashboard, Character, Town, Sessions, Stats, in that order. Visual order equals collapse priority. Quests, Downtime, Map, and The Fallen leave the top bar but stay in the side menu. Labels drop first, then links drop, as today (U58).
2. **One building per action and per open quest.** One building per live downtime action and one per open quest. "Open" means live and not full (same as the quest board). Ended quests disappear. Upcoming and ended downtime actions show no building. The downtime screen and quest board stay and are linked from Town.
3. **One street, one order.** Shops, quests, downtime actions, cartographer, and graveyard are all ordered in the Street editor in one combined order. New ones are added at the end. Blank lots keep working (U60, U65, PR 911).
4. **Building types.** New building types include roads out of town, caravans leaving, animal tenders, building sites, and similar decorative art. The same list is available for every kind of place. Admins pick them.
5. **One scale.** People are never as tall as buildings in other art. Measurable rule: figure height at most half of the shortest existing building. Same canvas ratio and monochrome-mask style as `shops/static/shops/buildings`.
6. **Kind signs and filter.** Each kind has a labelled, coloured sign with an icon (Shop, Quest, Downtime, Cartographer, Graveyard, Player stall), never colour alone. Contrast in both themes. Screen-reader name follows "Quest: <name>". Players can filter by kind with chips in the URL.
7. **Stalls and toggles.** Player stalls stay at the end of the street and follow shops. A disabled feature shows no buildings and no chip. Town shows while at least one building kind is on (extends U231).

### Stories

**U237 Shops page becomes Town.** As a player, I want the Shops page to become the Town page, so the old Shops URL and links land on Town and shop pages' "Leave" button goes to Town. *(shops)*
- Page title, heading, and URL name stay working.
- Old Shops links and shortcuts land on Town.
- Shop pages' "Leave" goes to Town.
- Acceptance: `GET /shops/` returns 200 and shows the Town street; a shop page's "Leave" link goes to `/shops/`.

**U238 Top bar has five links.** As a player, I want the top bar to show Dashboard, Character, Town, Sessions, Stats in that order, so the most-used pages are always reachable. *(site-wide)*
- Visual order equals collapse priority.
- Labels drop first, then links drop, as today (U58).
- `shortcut_order` on The Fallen, Quests, Downtime, Map is a build detail.
- Acceptance: top bar renders exactly those five links in that order at desktop width; collapse order matches.

**U239 Side menu keeps the rest.** As a player, I want Quests, Downtime, Map, and The Fallen to stay in the side menu, so I can still reach them. *(site-wide)*
- Town entry replaces Shops in the side menu.
- Keyboard shortcuts and command palette still reach them.
- Acceptance: side menu contains Quests, Downtime, Map, The Fallen, and Town; no Shops entry; shortcuts and palette work.

**U240 A building per downtime action.** As a player, I want one building on the street for each live downtime action, so I can click through to it. *(shops, downtime)*
- One building per live action (status = live).
- Upcoming and ended actions show no building.
- Clicking the building opens the downtime action page.
- Building shows the action's name.
- Acceptance: a club with two live actions shows two downtime buildings; an upcoming action shows none; clicking opens the action page.

**U241 A building per open quest.** As a player, I want one building on the street for each open quest, so I can click through to it. *(shops, quests)*
- "Open" = live and not full (same as the board).
- Ended quests vanish.
- Upcoming and full quests show no building.
- Clicking the building opens the quest page.
- Building shows the quest's name.
- Acceptance: a club with three open quests shows three quest buildings; a full quest shows none; an ended quest shows none.

**U242 Click through the town.** As a player, I want every building to be a link with a hover/focus lift and tooltip, so I can explore the town. *(shops, quests, downtime)*
- Every building is a link with a hover/focus lift and tooltip.
- Downtime screen and quest board link to Town and back.
- "Find in town" on a quest or action highlights its building.
- Acceptance: keyboard tab order follows street order; hover/focus lifts the building; tooltip shows the name; "Find in town" scrolls to and highlights the building.

**U243 One street, one order.** As a club admin, I want the Street editor to list every kind in one order, so I can drag to reorder shops, quests, downtime actions, cartographer, and graveyard together. *(shops)*
- Single drag-and-drop list across all kinds.
- Saved order is the single source of truth.
- New ones are added at the end.
- Blank lots keep working (U60, U65, PR 911).
- Acceptance: the editor shows all kinds interleaved; drag reorders across kinds; save persists the combined order; blank lots render as before.

**U244 Each place has a chosen building.** As a club admin, I want a building field on shops (exists), quests, downtime actions, cartographer, and graveyard, so each place shows its chosen building. *(shops, quests, downtime, map)*
- Building field on quests, downtime actions, cartographer, graveyard.
- Default for old rows.
- Form shows preview like U47.
- Acceptance: each form has a building picker with preview; existing rows get a sensible default; saving persists the choice.

**U245 New building types.** As a club admin, I want new building types (road out of town, caravan leaving, animal tenders, building site, and similar), so I can pick them for quests, downtime actions, and other places. *(shops, quests, downtime)*
- Same list for every kind of place.
- Admins pick them.
- Art is original and generic.
- Acceptance: the building picker includes the new types; they render at the same scale; they are available for all kinds.

**U246 One scale.** As a player, I want people in the art to never be as tall as buildings, so the street looks consistent. *(shops, quests, downtime)*
- Measurable rule: figure height at most half of the shortest existing building.
- Checked by a test over the art files.
- Same canvas ratio and monochrome-mask style as `shops/static/shops/buildings`.
- Acceptance: a test passes measuring figure height versus building height; all art uses the same canvas ratio.

**U247 Fixed cartographer building.** As a player, I want a fixed cartographer building while the map is on, so I can open the maps index from town. *(shops, map)*
- One per club while the map feature is on.
- Opens the maps index.
- Cannot be deleted or duplicated.
- Acceptance: cartographer building appears when map is on; clicking opens the maps index; it cannot be deleted or duplicated in the editor.

**U248 Fixed graveyard building.** As a player, I want a fixed graveyard building while The Fallen is on, so I can open The Fallen page from town. *(shops, player_characters)*
- One per club while The Fallen (graveyard) feature is on.
- Opens The Fallen page.
- Cannot be deleted or duplicated.
- Acceptance: graveyard building appears when The Fallen is on; clicking opens The Fallen page; it cannot be deleted or duplicated in the editor.

**U249 Move the fixed buildings.** As a club admin, I want to set the cartographer and graveyard positions in the Street editor like any other building, so I can place them where I want. *(shops)*
- Positions set in the Street editor like any other.
- Building type editable.
- Defaults after the shops, before player stalls.
- Acceptance: the editor allows moving cartographer and graveyard; building type can be changed; on release they default after shops, before stalls.

**U250 Kind signs.** As a player, I want each kind to have a labelled, coloured sign with an icon, so I can tell a quest building from a shop building. *(shops, quests, downtime, map, player_characters)*
- Signs for Shop, Quest, Downtime, Cartographer, Graveyard, Player stall.
- Never colour alone.
- Contrast in both themes.
- Screen-reader name "Quest: <name>".
- Acceptance: each building shows its kind sign with label, colour, and icon; screen reader reads "Quest: Wolf hunt"; both themes pass contrast.

**U251 Filter by kind.** As a player, I want chips for each kind to filter the street, so I can see only quests or only shops. *(shops, quests, downtime)*
- Chips for each kind, multi-select, in the URL.
- Works with existing tabs (All, Player Shops, Favorites).
- Empty state when no buildings match.
- No sideways scroll on phones.
- Acceptance: selecting Quest chip shows only quest buildings; URL reflects filter; combining with tabs works; phone wraps with no scroll.

**U252 Stalls and toggles.** As a player, I want player stalls to stay at the end of the street and follow shops, and a disabled feature to show no buildings. *(shops, quests, downtime, map, player_characters)*
- Player stalls stay at the end and follow shops.
- Disabled feature shows no buildings and no chip.
- Town shows while at least one building kind is on (extends U231).
- Acceptance: stalls render after all club buildings; shops off hides shop buildings and shop chip; Town stays visible while any kind is on.

**U253 Existing clubs on release.** As a club admin, I want existing clubs' shop positions and filler unchanged on release, and new buildings appended after the shops, so no player sees a shop move. *(shops)*
- Shop positions and filler unchanged.
- New buildings appended after the shops.
- No player sees a shop move.
- Acceptance: an existing club's street looks identical for the shop section; new kinds appear after the last shop.

**U254 Phone and keyboard.** As a player, I want the street to wrap on phones with no sideways scroll, tab order to follow street order, art to be decorative, and signs to be text. *(shops, quests, downtime, map, player_characters)*
- Rows wrap, no sideways scroll.
- Tab order follows street order.
- Art is decorative; signs are text.
- Acceptance: phone width wraps rows; tab order matches visual order; signs remain readable when images are off.

**A62 Agents set buildings.** As a game master's agent, I want `propose_quest` and `propose_downtime_action` to carry a `building` field, and `describe_mcp` to list all building types, so agents can propose buildings for quests and downtime actions. *(agent_access, quests, downtime)*
- `propose_quest` and `propose_downtime_action` carry `building`.
- `describe_mcp` lists all building types (extends A33).
- Blank means the kind's default.
- Shops gain the new types.
- Acceptance: MCP propose calls accept `building`; `describe_mcp` returns the full building type list; omitting `building` uses the kind's default.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Shop `street_position`, min/max gap, stall gap (U60, U65) and blank-lot PR #911 | One order for shops only; filler lots from gaps | One order across kinds; owner decision on whether gaps stay per club or become real entries in the one order |
| Quest board "taken down" and Full quests (`quests/views/play.py`) | Board shows ended/faded; ended vanish | Town shows only open quests; board stays |
| Downtime play page filters now / upcoming | Page filters live vs upcoming | Town shows live actions only; page stays |
| Shop colour (U47) | Colours the building | Keeps colouring; kind sign has its own colour |
| Round 45 toggles (U228, U231) | Town follows toggles | U231 already says Town stories apply per feature |
| A33 shop look choices on MCP | Shops have building choices | Extended by A62 |
| Existing 10 buildings and 10 silhouettes | Shops use them | Kept; silhouettes are shop keepers only |
| Keyboard shortcuts and menu search | Reach all pages | Still reach the moved links |
| Side-menu icon groups (U167 later change) | Groups exist | Town heading gains Town; check `MENU_GROUPS` |

### What this changes
- `docs/USER_STORIES.md`: adds Round 46, stories U237 to U254 and A62.
- `docs/DATA_MODEL.md`: adds a Town note to the shops/Club section.

### Out of scope
1. Code, templates, and migrations; this round is docs only.
2. The build stories that add building fields, extend the Street editor, and render the new art.
3. Exact kind sign colours and icons (owner picks at build time).
4. Whether roads and caravans may be decorative with no link (open question 4).
5. Screenshots; decided in review.

### Open questions
1. Do upcoming quests and actions show a building, greyed, for GMs and admins? Proposal: no.
2. Does a full quest (max completions reached) keep a building? Proposal: no, same as the board's "Full" notice.
3. Exact scale number for people versus buildings. Proposal: at most half of the shortest existing building.
4. Can every building type be used for every kind (a caravan as a shop)? Proposal: yes. Roads and caravans may be decorative with no link? Needs owner view.
5. Does the cartographer link to the map index or to one chosen map when a club has several? Proposal: the index.
6. When all five features are off except none, is Town hidden? Proposal: Town hides when no kind has buildings.
7. Kind sign colours and icons: proposed Bootstrap icons shop, journal-text, hourglass-split, map, flower1; the owner picks colours.
8. Do gaps (blank lots) stay a club setting, or become real "blank" entries in the one order? (PR #911 overlap.)
9. Does the Town show decorative art (roads, caravans) that is not a place at all? Proposal: no, only chosen buildings.
10. Does a player stall need a kind filter chip apart from the "Player Shops" tab? Proposal: yes, both reach the same result.

### Decisions made without the owner
1. Round 46 and U237+/A62+ numbering.
2. "Open quest" = live and not full; upcoming and ended actions show no building.
3. Fixed buildings sit after shops and before stalls on release.
4. Town stays visible while any building kind is on.
5. Old Shops URL and links go to Town.
6. Kind sign colours decided at build time.
7. Art scale rule is a testable ratio (figure height at most half of shortest building).
8. Every proposal above that the owner did not give.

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

## Round 48: mini adventures in downtime actions (2026-12-11)

This round adds user stories for mini adventures in downtime actions. It is docs only: it changes no code, no templates, and no migrations. It builds on the downtime action (D2), the weighted pick and wheel (D3), the ledger note (D9), the action detail table (D10), the replay (D11), character stats (U116), death and archive (U138-U147), item tags (U204, U205), the Town view (U240), the agenda (U70), feature toggles (Round 45), and the MCP downtime tools (A16-A19, A23, A24).

The owner wants to overhaul downtime actions so that instead of one loot table, a player goes through a few choose-your-own-adventure prompts with prerequisites that lead to outcome loot tables. Show only chosen "potential awards", for example "wolf pelts, wolf teeth + 2 other potential items", with secret awards behind some paths.

### Rules every story shares
1. **Optional adventure.** An adventure is optional on a downtime action. A plain action with one table keeps working, and so does every existing action.
2. **A tree of prompts.** A prompt has choices. A choice leads to another prompt or to an outcome table. Each prompt is reached from one choice (no loops, no merging). At most 4 prompts on any path, at most 6 choices per prompt.
3. **Gates.** A choice has at most one gate: an item the character holds, an item tag (the character holds an item with that tag), or an ability score at or above a fixed value (1 to 30). No dice, no skills, no item boosts. These may come later (out of scope).
4. **Item and tag gates show locked.** Item and tag gates show as locked with the requirement ("Needs: Wolf bait", "Needs an item tagged Light"). An ability-gated path is hidden when not met, and its awards are not counted.
5. **Gate checks the sheet as it is now.** Nothing logs stat or item changes. No other anti-abuse measures.
6. **Points spent at start, choices cannot be undone.** Points are spent when the adventure starts. Choices cannot be undone. Progress is saved, so leaving and coming back resumes at the same prompt.
7. **Awards shown and secret.** The action lists the awards the GM chose to show, plus "+ N other potential items". Other awards stay secret until they are won.
8. **The end is the same as today.** A weighted pick in the outcome table, the wheel (D3), the reward, and the ledger.

### Stories

**D12 An adventure is optional.** As a club admin, I want an action to work with or without an adventure, so plain actions with one table keep working exactly as before. *(downtime)*
- The action form has an "Add an adventure" section. Without it, the action behaves exactly as D2: one table, one spend, wheel.
- Existing actions are unchanged.
- Acceptance: a plain action spends points and picks one entry as before; an action with an adventure starts the adventure instead of the single-table pick.

**D13 Build an adventure.** As a club admin, I want to build an adventure tree of prompts, choices, gates, and outcome tables, so the action becomes a choose-your-own-adventure. *(downtime)*
- The club admin form lets the admin add prompts (text), choices (label, optional hint, optional gate, goes to: new prompt or outcome). Limits from rule 2: at most 4 prompts on any path, at most 6 choices per prompt.
- Every prompt needs at least one ungated choice, so nobody is stuck. Every path must end in an outcome with at least one entry.
- Saving validates the whole tree and lists all problems at once (like A24). Only club admins can edit.
- Acceptance: a loop, an empty outcome, an all-gated prompt, a 5th prompt, and a 7th choice are each refused; a valid tree saves and reopens as saved.

**D14 Outcome tables.** As a club admin, I want each outcome to be a weighted table like D2, plus a "Show to players" tick per entry, so I control what players see. *(downtime)*
- Each outcome has a table: label, weight, coins, items, order (as D2), plus a "Show to players" boolean per entry, default on.
- Chances are shown to the admin as percentages.
- Acceptance: two outcomes with different tables; an entry with the tick off is flagged secret.

**D15 Walk through an adventure.** As a player, I want to start an adventure on the Downtime page, see one prompt at a time, make choices, and reach a wheel and reward, so the adventure plays like a mini game. *(downtime, player_characters)*
- On the Downtime page (U25 character) the player taps "Start the adventure": a confirm modal shows the cost; points are spent; the first prompt shows with its choices; each pick shows the next prompt; the last pick shows the wheel for that outcome, then the reward.
- One prompt at a time. Works without JavaScript (plain pages).
- Acceptance: a 3-prompt path ends in a result; the balance dropped once, at the start.

**D16 Gated choices.** As a player, I want choices with gates to show as locked or hidden based on what my character has or can do, so I know why I cannot pick them. *(downtime, player_characters)*
- Item gate: the character holds at least 1 of the item; stacks count; the item is not used up.
- Tag gate: the character holds at least 1 item with the tag.
- Ability gate: the ability score (Strength...Charisma) is at or above the fixed value; a blank score counts as not met (U116).
- Item and tag gates show as locked with the requirement and cannot be picked. Ability-gated choices are hidden when not met.
- The server re-checks at the moment of the pick, so a stale page cannot pick a locked choice.
- Acceptance: each gate type, met and unmet; a locked choice picked by a crafted request is refused; a hidden choice is absent from the page.

**D17 Choices cannot be undone.** As a player, I want my choices to be final, so the adventure has weight and I cannot retry a path. *(downtime)*
- No back button, no restart, no refund. Reload or leave: the Downtime page shows "Continue <action>" for that character and resumes at the same prompt.
- One unfinished run per character and action. A character who is dead or archived cannot continue (U138-U147) until fixed; points stay spent. A run may finish after the action's end date.
- Acceptance: reload at prompt 2 shows prompt 2 with the earlier pick listed; no way to change it; starting again is a new spend.

**D18 Potential awards on the action.** As a player, I want the action card and detail to show the awards the GM chose to show, plus "+ N other potential items", so I know what I might get without seeing secret awards. *(downtime)*
- The action card and detail list the shown awards by name, then "+ N other potential items" where N is the number of secret entries counted across the paths the character can see.
- Replaces the D10 table for adventure actions (no chances shown). Plain actions keep the D10 table.
- Acceptance: "Wolf pelts, wolf teeth + 2 other potential items"; with N = 0 no "+" text.

**D19 Potential awards on each choice.** As a player, I want each choice to show the awards reachable through it, so I can weigh my options. *(downtime)*
- Under each choice a "Loot hints" row of item icons, no names: up to 4 icons in a shuffled order, then "+N more". A screen reader hears "Loot hints: N possible rewards".
- The shuffle is seeded by the run, so it stays the same on reload. Dedupe by name.
- A locked choice shows its hints too. A hidden (ability) choice shows nothing.
- A secret award counts toward the total but shows no icon.
- Acceptance: two sibling choices show different icons; a locked choice shows lock and hints; more than 4 rewards show "+N more".

**D20 Secret awards.** As a club admin, I want secret awards to stay secret until won, so players cannot read them in the page source. *(downtime)*
- A secret entry's name, items, and coins are not sent to the page (not just hidden by CSS) until won.
- On the wheel its slice reads "?" and is neutral; the result reveals it.
- Agent read tools (A64) hide it from non-admin readers (agents propose for admins, so they see all; players' pages and player-facing JSON must not).
- Acceptance: page source of a player view has no secret name.

**D21 The result remembers the path.** As a player, I want the result and history to show the choices I made, so the adventure tells a story. *(downtime, ledger)*
- DowntimeResult stores the choices made. Result modal and character history show the path in plain words.
- Ledger note: "Downtime: Hunt the wolves - Follow the tracks, Wait at the ford - Wolf pelts". No link (D9). Club ledger filter for downtime still works. Replay (D11) replays the same result.
- Acceptance: the result modal lists the prompts and choices in order; the ledger note includes the path.

**D22 Existing actions and toggles on release.** As a club admin, I want every existing action to spend as before, so the release changes nothing for clubs that do not use adventures. *(downtime)*
- No change to existing data. Downtime off (Round 45) hides adventures; in-progress runs are kept and restored.
- Town (U240) building, agenda (U70), and "has no rewards" rules unchanged.
- Acceptance: after release every action spends as before.

**A64 Agents read and propose adventures.** As a game master's agent, I want to read and propose downtime actions with nested adventures, so a GM can set up adventures through their agent. *(agent_access, downtime)*
- `propose_downtime_action` and update accept an optional nested `adventure` (prompts, choices, gates by item id or tag name or ability name and value, outcomes with entries and a `shown` flag). `get_downtime_action` returns it.
- Same limits as D13; `validate` (A24) reports all problems; admin review shows before/after and the preview (A23); nothing applies until approval; items in a bundle by temp id (A20).
- `describe_mcp` documents it.
- Acceptance: a valid 2-prompt proposal reviews and approves; a loop is refused with every problem named.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Optional adventure | `DowntimeAction` + `DowntimeEntry` only; `downtime.services.spend()` picks one entry at once | spend() stays for plain actions; adventures start a run |
| Points spent at start | `spend()` already writes the spend entry before the pick | Same entry kind, new source text |
| Wheel (D3) draws every entry label | Every entry gets a slice | Secret entries need "?" labels (D20) |
| D10 table shows chances | Table with weight percentages | Not for adventure actions |
| D9 ledger note, no link | Note with action and entry | Longer note with the path |
| Gates | `Item.tags` + `ItemTag` (U204/U205, tag retire rule open, Round 44); `Character.strength...charisma` null or 1-30 | "Holds are not a separate record" so owned = held (DATA_MODEL); inventory lock does not matter because gates consume nothing |
| U25 one character everywhere | The run belongs to the top-bar character | Run uses the selected character |
| Dead/archived (U138-U147) | `life.require_can_act` on spend | Also on every pick |
| Agenda (U70), Town (U240), toggles (Round 45) | Unchanged | Unchanged |
| MCP A16-A19, A23, A24 | Extended by A64 | Adventure fields added |
| Anti-abuse | A player can change a score or buy an item to pass a gate | Accepted by the owner |

### What this changes
- `docs/USER_STORIES.md`: adds Round 48, stories D12 to D22 and A64.
- `docs/DATA_MODEL.md`: adds a note for adventure prompt, choice, gate, outcome table, and adventure run under downtime.

### Out of scope
1. Code, templates, migrations; the build story.
2. Skills, rolls, and item boosts.
3. Consuming a gate item.
4. Shared outcome tables.
5. Loops and merged paths.
6. Several gates on one choice.
7. Anti-abuse measures.
8. Art.

### Open questions
1. **Does "other potential items" count entries or distinct items?** Proposal: entries.
2. **May one outcome table be shared by several paths?** Proposal: no, each path owns its table.
3. **May a choice carry two gates (item AND score)?** Proposal: one for now.
4. **Edit or delete a prompt or choice while runs are in progress or used.** Proposal: text always editable; delete refused while a run stands on it or a past result used it.
5. **Should gate items be used up as an option later?** Proposal: later, not now.
6. **Retired tag or retired item as a gate.** Proposal: still counts; the form marks it retired (follows Round 44 open question).
7. **Should secret slices show "?" on the wheel, or should the wheel show only shown entries' slices?** Proposal: "?".
8. **Do locked choices show their awards?** Proposal: yes.
9. **A character that cannot continue (dead/archived): refund points?** Proposal: no.
10. **Plain actions may also hide entries?** Proposal: yes with the same flag; then D10 shows shown rows, "+ N other", and no chances.

### Decisions made without the owner
1. Round 48, D12 to D22 and A64 numbering (main ends at U267, D11, A63).
2. Tree shape with no loops or merges; limits 4 prompts and 6 choices per prompt.
3. One gate per choice: item, tag, or ability.
4. At least one ungated choice per prompt; every path ends in an outcome with at least one entry.
5. Gate item is not used up; blank ability counts as unmet.
6. Secret awards are not sent to the page; wheel shows "?" slices.
7. Progress saved and resumed; no refund; run finishes after end date.
8. N counts entries; plain actions keep D10 chances.
9. Saving validates the whole tree and lists all problems.
10. Locked choices show their awards; hidden choices show nothing.
11. Agents get A64 with the usual admin approval and bundle temp ids.

## Round 49: pets (2026-12-12)

This round adds user stories for pets. It is docs only: it changes no code, no templates, and no migrations. A character can own any number of pets and keeps one pet active. Players visit their pets in a corral. They can mark a pet "show to others", and one shared view lists every shown pet. A pet gives a small situational boon, written as text. Game masters award pets and copy them. Players can rename their pets and sell the ones they do not want. It builds on the character sheet (U35), the ledger (U8), death and archive (U138-U147), the game master adjustments (U14), the feature toggles (Round 45, U225, U234-U236), and the side menu (Round 46, U239).

### Rules every story shares
1. **Pets are not items.** A pet is its own record. It is not in the item catalogue, the inventory, shops, stalls, quests, or the ledger's item lines.
2. **One owner.** A pet belongs to one character. A character has any number of pets and at most one active pet.
3. **Each pet is unique.** A pet has a name, a kind, a symbol or a picture, a description, boon text, and a value. Copying makes a new, separate pet (U273).
4. **Boons are text.** The app applies no bonus. The boon is shown on the sheet and in the corral for the table to use.
5. **Who does what.** Game masters and club admins create, award, copy, edit, remove, and reassign pets. Players can rename, activate, show, hide, and sell their own pets.
6. **Selling is a simple exchange.** The pet goes and the character gets a club-set percentage of its value (default 50). It is not through a shop. No player can give or trade a pet to another player yet.
7. **Awards are direct.** Only a game master or club admin awards a pet. There is no ticket item. Quests and downtime actions do not give pets yet.
8. **Death keeps the pet.** If a character dies, the pet stays in the corral. A game master can reassign it.
9. **The toggle.** The pets switch (Round 45) turns all of this off and on. Data is kept (U234).

### Stories

**U270 Pets are their own thing.** As a club admin, I want pets kept apart from items, so a pet is never sold at a shop, turned in to a quest, or lost in a bag. *(pets)*
- Pets have their own pages and their own data. No pet shows in the item catalogue, inventory, shop stock, junk, stalls, containers, or quest and downtime item lists.
- Acceptance: after a pet is awarded, the character's inventory and the ledger's item lines are unchanged.

**U271 What a pet has.** As a game master, I want each pet to carry a name, a kind, a symbol or picture, a description, boon text, and a value, so every pet feels unique. *(pets)*
- Name (required, up to 80 characters). Kind (required, free text such as "squirrel"). Description (optional). Boon text (optional, up to 300 characters). Value (coins in copper, 0 or more, as item values in I1).
- A pet needs a symbol (an emoji, as items in U44) or a picture. See open question 1 for the picture.
- Two pets may have the same name or kind. Each is a separate record.
- Acceptance: a pet with a blank name or kind is refused; a pet with a boon of 301 characters is refused; a pet with value 0 saves.

**U272 Create and award a pet.** As a game master or club admin, I want to create a pet and award it to a character in one step, so a player can have it at once. *(pets)*
- The form has the fields of U271 and a required character. There is no unowned pet (open question 2).
- A character that is dead or archived is refused (U146).
- The pet is owned by that character. If the character has no active pet, the new pet is active (U276).
- Players cannot reach this form. The server refuses a player's request.
- Acceptance: a game master awards a pet; it shows in that character's corral and history (U286); a player's request is refused.

**U273 Copy a pet.** As a game master, I want to copy a pet and award the copy to another character, so two players can each have their own squirrel. *(pets)*
- "Copy" on a pet opens the create form (U272) filled with the same fields. The game master picks the character and may change any field.
- The copy is a new pet with its own history. A change to one pet never changes the other. The copy is not shown to others until its owner ticks it (U279), and it starts inactive unless the character has no active pet.
- Acceptance: copy "Nutkin" to a second character; rename one; the other keeps its name.

**U274 Edit or remove a pet.** As a game master or club admin, I want to edit any field of a pet and remove a pet, so I can fix a mistake or take back a pet that should not exist. *(pets)*
- Editing writes one history entry (U286).
- "Remove" takes the pet out of the corral and the shared view. The record and its history stay, marked removed. A removed pet cannot be edited or sold.
- No coins are paid for a removal.
- Acceptance: a removed pet is gone from the corral and the shared view; its history still lists the award.

**U275 Rename your pet.** As a player, I want to rename my pet, so it has the name my character gave it. *(pets, player_characters)*
- The owner can change only the name. A game master or club admin can change the name too (U274).
- The same limits as U271 apply.
- A dead owner cannot rename (U285).
- Acceptance: a player renames; the new name shows in the corral, on the sheet, and in the shared view; a player cannot change the boon.

**U276 One active pet.** As a player, I want to keep one pet with me at a time, so my sheet shows the pet my character travels with. *(pets, player_characters)*
- A character has at most one active pet. "Make active" on another pet switches it. The old pet becomes inactive.
- The first pet a character gets becomes active. If the active pet is sold or removed, no pet is active until the owner picks one.
- A player can also set "No active pet".
- Acceptance: two pets; switching active leaves exactly one active; selling the active pet leaves none.

**U277 The pet on the sheet.** As a player, I want my character's active pet and its boon on my character sheet, so I remember it at the table. *(pets, player_characters)*
- A "Pet" panel shows the symbol or picture, name, kind, and the boon text. A link goes to the corral.
- The panel shows for a character with no active pet as "No active pet" with a link to the corral, when the character owns any pet. A character with no pets shows no panel.
- Nothing changes any number on the sheet.
- The panel hides when the pets feature is off (U232).
- Acceptance: the boon text shows as written; no ability score, coin, or weight changes.

**U278 The corral.** As a player, I want a corral page listing the pets my character owns, so I can visit them. *(pets, player_characters)*
- It follows the selected character (U22, U25). Each pet shows its symbol or picture, name, kind, description, boon, value, "Active" badge, and "Shown to others" badge.
- Each pet has buttons: Make active, Rename, Show to others (U279), Sell (U281).
- With no pets the page says "No pets yet. Your game master can award one."
- The side menu has a "Corral" link (U239). The top bar does not change.
- Acceptance: a character with 3 pets lists 3; a character with none shows the empty message.

**U279 Show to others.** As a player, I want to mark a pet "show to others", so the club can see it. *(pets, player_characters)*
- Each pet has a "Show to others" switch, off by default. The owner turns it on or off. It saves at once.
- Showing is separate from being active. Any pet, active or not, can be shown.
- Acceptance: switch on; the pet is in the shared view (U280); switch off; it is gone from it.

**U280 The shared view.** As a player, I want one view that lists every pet marked "show to others", so I can see the club's pets. *(pets)*
- One page for the club, in the side menu as "Pets". Every member of the club can open it.
- Each card shows the symbol or picture, name, kind, description, boon, and the owner character's name. It does not show the value (open question 5).
- Sorted by pet name. It is read only.
- Pets of archived characters and removed pets are not listed. A pet of a dead character stays listed, with the "Died <date>" badge of its owner (U143).
- Acceptance: three shown pets of two characters list; an unshown pet is absent; the page has no value.

**U281 Sell a pet.** As a player, I want to sell a pet I do not want, so my character gets coins for it. *(pets, ledger, player_characters)*
- "Sell" on a pet opens a confirm modal: the pet, its value, the club's percentage, the coins the character gets, and the character's name. Confirming sells it.
- The coins are the pet's value times the percentage, rounded down to a whole copper piece. A pet that would bring 0 coins cannot be sold; the button says why.
- The sale is one ledger entry of kind sale, with a coin line and no item line, and a note such as "Sold pet: Nutkin (squirrel), 50% of 10 gp". The pet leaves the corral and the shared view. Its record stays, marked sold, with the coins and percentage.
- The sale is instant. There is no game master approval.
- A character that is dead or archived cannot sell (U285). The server refuses a request sent by hand.
- Acceptance: a pet of 1000 cp at 50% pays 500 cp once; a second request on the same pet is refused; the ledger lists the sale; the pet is gone from the corral.

**U282 The club sets the sale percentage.** As a club admin, I want to set the percentage that a pet sells for, so the club decides how much a pet is worth back. *(accounts, pets)*
- Club settings has a "Pets" section with "Pets sell for ___ % of their value". It is a whole number from 0 to 100. It starts at 50 for every club.
- Only club admins and site admins can change it. It saves with a notice.
- The percentage applies at the moment of sale. A change does not touch earlier sales.
- The section hides when the pets feature is off.
- Acceptance: set 25; a pet of 1000 cp sells for 250 cp; set 0; the Sell button says the sale would pay nothing.

**U283 No shops, no trading, no other awards.** As a club admin, I want pets kept out of every other way of moving things, so the first version stays simple. *(pets, shops, quests, downtime)*
- A pet is not sold, bought, or bartered through a shop or a player stall. No shop percentage applies.
- A player cannot give, trade, or lend a pet to another player.
- A pet is not a quest or downtime reward, and there is no "pet ticket" item.
- Acceptance: no shop page offers a pet; no quest or downtime form has a pet field; the only ways a pet changes owner are U272, U273, and U284.

**U284 Reassign a pet.** As a game master or club admin, I want to move a pet to another character, so I can settle a death or fix a mistake. *(pets)*
- "Reassign" on a pet picks a character of the same club that is living and not archived.
- The pet becomes inactive and not shown. It becomes active only if the new owner has no active pet. The old owner's active slot is cleared if it was this pet.
- It writes one history entry with both characters (U286).
- Acceptance: reassign a pet of a dead character; it shows in the new owner's corral; it is gone from the old one.

**U285 Death and archive.** As a player, I want a pet to stay when its character dies, so nothing is lost until a game master decides. *(pets, player_characters)*
- A dead character's pets stay in its corral. They stay active, shown, and listed as before.
- A dead character's owner can view the corral but cannot rename, switch active, show, hide, or sell. A game master or club admin can still edit, remove, and reassign (U274, U284).
- If a death is undone (U139), the owner can act again.
- An archived character's pets stay with it, hidden from the shared view. Unarchiving brings them back (U145).
- Acceptance: a dead character's player gets a refusal on sell and rename; the game master reassigns the pet.

**U286 Pet history.** As a game master, I want a short history on each pet, so I know where it came from. *(pets, ledger)*
- One entry for each: awarded, copied (from which pet), renamed, edited, made active, shown or hidden, reassigned, removed, sold. Each has who, when, and the old and new values for renames, edits, and reassigns.
- The history shows on the pet's page for game masters, club admins, and the owner.
- The sale's coins are also in the ledger (U281). Other entries are not.
- Acceptance: award, rename, and sell a pet; three entries show in order.

**U287 Pets and the feature toggle.** As a club admin, I want the pets switch to hide all of this, so a club that does not want pets sees nothing. *(accounts, pets)*
- When pets are off: no Corral or Pets link, no sheet panel, no club setting, no award, copy, or sell, and the pet URLs are refused with the "turned off" page (U230).
- Pets, histories, and the sale percentage are kept. Switching pets on again restores the same corral, active pet, and shown marks (U234).
- "Pets" in the Features card (U226) lists open work as "No open work" until the build gives it a count.
- Acceptance: switch off; the corral URL gives the refusal page; switch on; the same pets show.

**U288 Existing clubs on release.** As a club admin, I want existing clubs to see no change except an empty corral, so release is quiet. *(pets)*
- No club has pets on release. The percentage starts at 50.
- The demo club and new club seed data (Round 45, PR 982) may add two or three demo pets so the feature can be seen.
- Acceptance: after release, every club shows "No pets yet" and no existing page changes.

**U289 Phone, keyboard, and screen reader.** As a player, I want the corral and shared view to work on my phone and by keyboard, so I can use them anywhere. *(pets)*
- Cards stack on a phone with no sideways scroll. Every button and switch works by keyboard. The sell modal traps focus and returns it.
- A pet's picture has alternative text (its name and kind). "Active" and "Shown" are words, not colour alone.
- Acceptance: tab through a corral card and sell with the keyboard; the view fits at phone width.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Pets are not items | Items live in the catalogue with a ledger line (I1, U3) | A separate record and pages (U270) |
| Selling | Shops buy items at a percentage (S1, U45); stalls (U64) | A separate exchange with its own club percentage; one `sale` ledger entry with no item line (U281, U283) |
| Death | A dead character can still sell junk (U141) and cannot buy (U140) | A dead character cannot sell a pet, so the game master can reassign it (U285) |
| Archive | An archived character is hidden from lists (U144) | Its pets are hidden from the shared view (U285) |
| Awards | Agent awards skip dead and archived characters (U146); game master adjustments (U14) | Direct award only; dead and archived refused (U272) |
| Feature toggle | Pets is one of nine switches (U225, U236) | Everything follows it (U287) |
| Town and top bar | Five top bar links (U238); extras in the side menu (U239) | Corral and Pets go in the side menu only |
| Sheet | Panels follow the toggles (U232) | A Pet panel is added (U277) |
| Agent access (MCP) | Many tools exist | No pet tools (open question 9) |
| Files | The app stores no uploaded files | Picture needs a decision (open question 1) |

### What this changes
- `docs/USER_STORIES.md`: adds Round 49, stories U270 to U289.
- `docs/DATA_MODEL.md`: adds a pets note under player_characters (pet, pet history) and a club sale percentage note under accounts.

### Build status
The pet feature is now built. Demo pets, admin registration, separation tests, and documentation updates are complete.

### Out of scope
1. Code, templates, migrations; the build story.
2. Trading, gifting, or lending between players.
3. Pet tickets and pet rewards from quests or downtime.
4. Any rule that applies the boon (bonuses, dice, stats).
5. Shops that sell pets.
6. MCP tools for pets.
7. Pet picture upload, unless open question 1 says otherwise.
8. Pets that grow, level, die, or have needs.

### Open questions
1. **Picture storage.** The app stores no uploaded files today. Proposal: the first build ships the symbol (emoji); a picture is a later story once file storage exists.
2. **Unowned pets.** A pet always has an owner. Should a game master keep a pool of unowned pets? Proposal: no; copy and award instead.
3. **Undo a sale.** Proposal: a game master can undo a sale. It uses the ledger reversal, and the pet comes back to the old owner.
4. **Dead owners.** Proposal: they cannot sell. The game master reassigns or removes the pet.
5. **Value in the shared view.** Proposal: hidden from other players. The owner and game masters see it.
6. **A pet not for sale.** Proposal: no flag. A value of 0 means no sale.
7. **Many pets.** There is no cap. Proposal: the corral and shared view show 24 per page.
8. **Reassign and showing.** Proposal: a reassigned pet starts hidden and inactive.
9. **MCP.** Proposal: no pet tools now; a later round.
10. **Telling a player.** Proposal: no email and no inbox message when a pet is awarded; it shows in the corral and the pet's history.
11. **Rounding.** Proposal: round down to a whole copper piece.

### Decisions made without the owner
1. Round 49, stories U270 to U289 (main ends at U269).
2. A pet always has an owner; create and copy both pick a character.
3. Picture waits for file storage; the symbol is an emoji.
4. Length limits: name 80, boon 300.
5. The percentage is a whole number 0 to 100, set per club in Club settings, applied at the moment of sale.
6. Sale coins round down; a pet that pays 0 cannot be sold; a sale is instant with one `sale` ledger entry.
7. Dead and archived characters cannot sell, rename, or switch pets; game masters still can.
8. A dead character's pets stay shown; an archived character's pets are hidden from the shared view.
9. No active pet after the active one is sold or removed; the owner picks.
10. A reassigned pet starts inactive and hidden.
11. The shared view hides value; it shows for every club member.
12. Remove keeps the record and pays nothing.
13. Corral and Pets go in the side menu; the top bar does not change.
14. No MCP tools and no award notice.

## Round 50: the club newsletter (2026-12-12)

Newsletter stories U290–U312 are built. Each session gets a pre-session issue and a post-session issue. The post issue carries the session recap plus suggested deaths and notable awards. A game master publishes each issue. Members read it on the site, in an archive, or in print. The newsletter can also go out by email. It builds on the sessions and wrap-up (Round 25, Round 31/33), the recap field on `PlaySession`, player RSVPs (Round 25), the ledger and item rarity, quests and rotations, the mail system (E-stories), the feature toggles (Round 45, U225, U236), and the side menu (Round 46, U239).

### Rules every story shares
1. **Two issues per session.** One pre issue and one post issue. Cancelled sessions have none.
2. **"The GM" is any game master or club admin.** Sessions have no GM field. All of them share the work and all get the reminder.
3. **A draft starts when a GM first opens the issue.** A missing draft counts as "not published". No job creates drafts.
4. **The recap is one field.** The post issue uses `PlaySession.recap`. Editing it in the issue or the wrap-up updates the same field.
5. **Suggestions match by the session's local day.** Deaths come from `CharacterStatusChange` (kind `died`). Awards come from `LedgerEntry` kind `award` with a rare-or-better item. The ledger has no session link.
6. **The GM keeps or drops each suggestion.** Dropped items stay dropped on refresh. The GM may add own lines.
7. **Publish freezes the content.** Publish records who and when and copies the chosen items into the issue. Later data changes do not rewrite it.
8. **Members only.** The issue page and the archive are for club members. The archive link sits in the side menu only.
9. **The newsletter toggle (Round 45) gates everything.** Off hides pages, archive, links, reminders and mail. Data is kept.

### Stories

**U290 Two issues per session.** As a game master, I want each session to have a pre-session issue and a post-session issue, so the club gets a newsletter before and after we play. *(sessions, mail)*
- One issue is one session plus one kind (pre or post). Cancelled sessions have none.
- Acceptance: a session with two issues shows both kinds; a cancelled session shows none.

**U291 Draft on first open.** As a game master, I want the issue to start as a draft when I first open it, so I can work on it without publishing. *(sessions)*
- A missing draft counts as "not published". No background job creates drafts.
- Acceptance: opening a new issue creates a draft; the dashboard shows it as unpublished until published.

**U292 Recap field shared with wrap-up.** As a game master, I want the post-session issue to use the session's recap field, so I edit it in one place. *(sessions)*
- The recap is `PlaySession.recap`. Editing it in the issue or the wrap-up checklist updates the same field.
- Acceptance: change the recap in the issue; the wrap-up row shows the new text. Change it in wrap-up; the issue shows the new text.

**U293 Suggested deaths.** As a game master, I want the post issue to suggest characters that died on the session day, so I do not miss any. *(sessions, player_characters)*
- Matches `CharacterStatusChange` kind `died` on the session's local day (club time zone). Shows name, level or class line, death note.
- Acceptance: a character with a death status change on the session day appears in the suggestions; one that died the day before does not.

**U294 Suggested awards.** As a game master, I want the post issue to suggest award entries from the session day that have an item of rare or better, so I can include notable loot. *(sessions, ledger, items)*
- Matches `LedgerEntry` kind `award` on the session day with an item whose rarity is rare, very_rare, or legendary. The ledger has no session link; the match is by date, as the wrap-up loot check does. Shows item, character.
- Acceptance: an award entry on the session day with a rare item appears; one with an uncommon item does not; one on a different day does not.

**U295 Keep or drop suggestions.** As a game master, I want to keep or drop each suggested death and award, and add my own lines, so the issue reflects what I want to highlight. *(sessions)*
- Each suggestion has a keep/drop toggle. Dropped items stay dropped when suggestions refresh. The GM may add free-text lines.
- Acceptance: drop a suggested death; refresh the page; it stays dropped. Add a custom line; it appears in the issue.

**U296 Pre issue: session details.** As a game master, I want the pre issue to show the session's date, time, place, and notes, so players know when and where. *(sessions)*
- Uses the session's `starts_at`, `ends_at`, `location`, and `notes`.
- Acceptance: the pre issue displays all four fields from the session.

**U297 Pre issue: RSVPs.** As a game master, I want the pre issue to list RSVPs by player, grouped yes, maybe, no, and not answered, so everyone sees who is coming. *(sessions, accounts)*
- Uses `PlayerRSVP` (one answer per member per session, Round 25). Groups: yes, maybe, no, not answered. Shows the member's display name. "Not answered" means members with no RSVP.
- Acceptance: an RSVP of yes puts the member in the yes group; a member with no RSVP appears in not answered.

**U298 Pre issue: new quests.** As a game master, I want the pre issue to list quests that start after the last session and up to this session, so players see what is new. *(sessions, quests)*
- Quests with `start_date` after the previous session's start (or ever, if none) and on or before this session's start.
- Acceptance: a quest starting between the last session and this one appears; one starting before the last session does not; one starting after this session does not.

**U299 Pre issue: closing shops.** As a game master, I want the pre issue to list shops whose rotation closes between now and the next session, so players know their last chance to buy. *(sessions, shops)*
- Shops in a rotation with a `close_date` after now and before the next session's start (or no next session).
- Acceptance: a shop closing tomorrow appears; one closing after the next session does not; one with no close date does not.

**U300 Preview before publish.** As a game master, I want to preview the issue in the same layout as the published page and the print, so I see exactly what members will see. *(sessions)*
- Preview matches the page layout and the print layout.
- Acceptance: the preview shows the masthead, all sections, and no edit controls.

**U301 Publish freezes content.** As a game master, I want publishing to record who and when and copy the chosen items into the issue, so later data changes do not rewrite the newsletter. *(sessions)*
- Publish sets `published_at`, `published_by`, and stores a frozen copy of the selected deaths, awards, and custom lines.
- Acceptance: publish an issue; change a character's death note; the published issue still shows the old note.

**U302 Correct a published issue.** As a game master, I want to correct a published issue and save it again without re-emailing, so I can fix a typo quietly. *(sessions, mail)*
- Saving a published issue updates the frozen copy. The email is not queued again.
- Acceptance: edit a published issue; save; the page shows the change; no new email is sent.

**U303 Issue page: members only.** As a member, I want the issue page to be members only with a masthead, so I know what I am reading. *(sessions, accounts)*
- Non-members are refused. The masthead names the club, the issue kind (pre or post), the session title, and the session date.
- Acceptance: a non-member gets a refusal page; a member sees the masthead with all four pieces.

**U304 Archive of published issues.** As a member, I want an archive of all published issues, newest first, with a filter for pre or post and a page of 12, so I can browse past newsletters. *(sessions)*
- Link only in the side menu. No top bar link.
- Acceptance: the archive lists published issues only; the filter toggles pre/post; pagination shows 12 per page.

**U305 Print layout.** As a member, I want a print layout with no menus and black on white, so I can print a clean newsletter. *(sessions)*
- The print CSS hides navigation, actions, and backgrounds. Page breaks do not split a block (masthead, each section).
- Acceptance: print preview shows no top bar or side menu; a long section does not break across pages; output is black on white.

**U306 Email an issue at publish.** As a game master, I want an optional tick at publish to email the issue, default off, using the existing mail system with kind `newsletter`, so members who opted in receive it. *(sessions, mail)*
- Uses the mail queue, the suppression list (`DoNotEmail`), and the one-click unsubscribe link. The `newsletter` toggle (Round 45) gates the feature.
- Acceptance: publish with the tick on; an `EmailMessage` kind `newsletter` is queued; with the tick off, none is queued.

**U307 Newsletter email preference.** As a member, I want a newsletter email preference, default on, shown in my email preferences, so I choose whether to receive the newsletter. *(mail, accounts)*
- `EmailPreference.Kind` gains `newsletter`. Default on. Respects the club's newsletter feature toggle.
- Acceptance: the preferences page shows a Newsletter toggle; a new member has it on; switching it off stops newsletter emails.

**U308 GM dashboard reminder.** As a game master, I want a dashboard reminder from 2 days after the session until the post issue is published, so I do not forget. *(sessions, accounts)*
- Appears for every game master and club admin. Stops when the post issue is published or after 14 days (the wrap-up window).
- Acceptance: a session ended 3 days ago with no post issue; the dashboard shows a reminder. Publish the post issue; the reminder disappears.

**U309 GM reminder email.** As a game master, I want a reminder email once, 2 days after the session, to every game master and club admin, sent only if the post issue is not yet published. *(sessions, mail)*
- Sent once per session. Deduped with `NoticeSent` (kind `newsletter_reminder`, key includes the session id). No email goes out if the post issue is already published at the 2-day mark.
- Acceptance: a session ends; 2 days later each GM and admin receives one email. Publish the post issue before day 2; no email is sent. A second run sends no duplicate.

**U310 Newsletter feature toggle.** As a club admin, I want the newsletter switch to hide pages, archive, links, dashboard reminder, and mail when off, while keeping data, so a club can disable the feature cleanly. *(accounts, sessions, mail)*
- Follows the Round 45 pattern. Sections follow their own switches: quests off = no quests section; shops off = no shops; sessions off = no newsletter.
- Acceptance: switch newsletter off; the issue URLs give the refusal page; the archive link disappears; the dashboard reminder stops; switch on; the same issues reappear.

**U311 No backfill at release.** As a club admin, I want existing clubs to see no reminders for old sessions at release, so release is quiet. *(sessions)*
- No backfill. The reminder covers only sessions that end after release.
- Acceptance: a club with sessions that ended before release shows no reminders for them.

**U312 Phone, keyboard, and screen reader.** As a player, I want the issue page, archive, and print to work on my phone, by keyboard, and with a screen reader. *(sessions, site-wide)*
- Cards stack on a phone with no sideways scroll. Tab order is logical. Headings and lists are announced.
- Acceptance: the issue page, archive, and print layout work at phone width; tab order is logical; screen reader announces headings and lists.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Two issues per session | Sessions exist with recap, RSVP, quests, shops | New `NewsletterIssue` model links session + kind (pre/post) |
| GM = any game master or club admin | Sessions have no GM field; permissions are separate | All GMs and admins share the issue; all get the reminder |
| Draft on first open | Wrap-up creates no drafts | Draft created when a GM first opens the issue |
| Recap shared with wrap-up | `PlaySession.recap` exists, used in wrap-up (Round 31/33) | One field, edited in either place |
| Suggested deaths by session day | `CharacterStatusChange` kind `died` with `date`; `died_on` on Character | Match by session's local day, as wrap-up matches loot by session day |
| Suggested awards: rare or better items | `LedgerEntry` kind `award` with date (no session link); `Item.rarity` | Match by session day; filter rarity rare, very_rare, legendary |
| Keep/drop, add custom lines | No prior equivalent | Suggestions refresh until publish; frozen copy after |
| Pre issue: date, RSVPs, quests, shops | `PlaySession` fields, `PlayerRSVP`, `Quest.start_date`, `Rotation.close_date` | Queries as described in stories |
| Preview matches page and print | Character sheet and item cards have print views (U35, U38) | Same template, different CSS context |
| Publish freezes content | No prior equivalent | Copy chosen items into issue on publish |
| Correct without re-email | Mail system has `NoticeSent` dedupe | Save updates frozen copy; no new `EmailMessage` |
| Members only, masthead | Club-scoped views standard | Refuse non-members; show club, issue, session, date |
| Archive with filter and pagination | Other club lists use page size 50; the archive picks its own size of 12 | Newest first; filter pre/post; page of 12; side menu only |
| Print layout | Character sheet print (U35) and item cards (U38) | No menus/buttons; block page breaks; black on white |
| Email at publish, optional | Mail system has queue, kinds, suppression, unsubscribe | Kind `newsletter`; tick at publish default off; gated by toggle |
| Newsletter email preference | `EmailPreference` has reminder, notice | Add `newsletter` kind; default on |
| Dashboard reminder 2 days after | Wrap-up shows last ended session within 14 days | Reminder from day 2 until publish or 14 days |
| Reminder email once, deduped | `NoticeSent` used for session reminders | Kind `newsletter_reminder`; key includes session id; skipped if post issue published |
| Toggle hides all | Nine toggles exist (Round 45) | Newsletter toggle gates pages, archive, links, reminder, mail |
| No backfill, release only forward | Pets (Round 49) and graveyard follow this | Reminders only for sessions ending after release |

### What this changes
- `docs/USER_STORIES.md`: adds Round 50, stories U290 to U312.
- `docs/DATA_MODEL.md`: under play_sessions adds **Newsletter issue** (proposed, Round 50): session, kind (pre/post), status, published_at/by, frozen content, kept/dropped suggestion flags. Under mail adds kind `newsletter`, a newsletter email preference, and a reminder dedupe kind.

### Out of scope
1. Code, templates, migrations; the build story.
2. Public link outside the club (for non-members).
3. Death window beyond the session day (manual add only).
4. Awards other than items (coins, points, pets).
5. MCP tools for issues.
6. Pictures in the newsletter.

### Open questions
1. **Public link outside the club (for non-members)?** Proposal: no.
2. **Death window: session day only, or until the next session?** Proposal: session day, plus a manual add.
3. **Awards other than items (coins, points, pets)?** Proposal: items only.
4. **Should RSVP names show, or counts only?** Proposal: names, as the Answers card does.
5. **Should the wrap-up checklist get a "Newsletter published" row?** Proposal: yes, a fourth counted row only when the newsletter is on. Changes `wrapup_status` total from 3.
6. **A reminder to players when a pre issue is published?** Proposal: none beyond the optional email.
7. **Should a GM-only note (`gm_notes`) ever appear?** Proposal: never.
8. **Pre issue reminder if not published?** Proposal: none.
9. **Reminder after 14 days: stop, or keep?** Proposal: stop at 14 days.
10. **Email recipients: all members or only those with RSVP not "no"?** Proposal: all members who have not opted out.
11. **MCP tools for issues.** Proposal: later round.
12. **Do GMs who turned off reminder emails still get the 2-day newsletter reminder?** Proposal: yes, it is a duty notice like the existing notice kind.

### Decisions made without the owner
1. Round 50, U290 to U312.
2. "The GM" = any game master or club admin (sessions have no GM field). All of them get the reminder.
3. Drafts are made on first open. No job creates drafts.
4. Suggestions match by the session's local day, as wrap-up's loot check does. The ledger has no session link.
5. "Rare or better" = rare, very rare, legendary item awards.
6. Suggestions refresh until publish. After publish the issue is a frozen copy.
7. Members only. No public link.
8. Email is a tick at publish, default off, sent once. Corrections never re-send.
9. Reminder: dashboard and email at 2 days after the end; email once and only if the post issue is not published; dashboard until published or 14 days (wrap-up window).
10. No backfill of old sessions. No reminders for sessions that ended before release.
11. Archive and issues go in the side menu; the top bar does not change.
12. No MCP tools and no pictures.

## Round 51: spell scrolls for the club catalogue (2026-12-12)

**U313 Add spell scrolls to the catalogue.** As a club admin, I want to add spell scrolls to my club's item catalogue, one ordinary item per spell, tagged by spell level and school, so I can offer scrolls without typing each one in by hand. *(items)*
- The import is opt-in: a club admin runs "Add spell scrolls"; nothing changes for clubs that do not.
- The admin picks spell levels (cantrips to level 3 preselected) and sees an editable price per level before importing.
- Each scroll is named "Spell Scroll: <spell>", priced and rated by level (SRD 5.2.1 scroll costs, doubled), is a scroll magic item, is "Not allowed as starting equipment", and is described by level and school only.
- Re-running adds only the missing scrolls and never overwrites an edited item; added and skipped scrolls are reported.
- Every scroll is tagged "spell scroll", its spell level and its school, reusing existing tags by lower-case name.
- Only the admin's club is changed. The SRD 5.2.1 CC-BY-4.0 attribution is shown on the import page.
- The import page works on a phone.
- GET never writes; the admin guard covers GET and POST.

**U314 A note pill on the character sheet.** As a player, I want to see my note on each item in my inventory, so I don't have to open every one to remember what it says. *(player_characters)*
- A row with a note shows a note pill under the item name, with the start of the note on one line (about 40 characters) and "…" if it is cut off.
- Clicking the pill opens a pop-up with the full note, keeping line breaks. For the owner it is the existing edit form; for a game master or club admin who is not the owner it is read-only. The pill replaces the filled note icon and the inline note text under the name. A row without a note keeps the "Add note" button.
- The printed sheet shows the full note; the pill is hidden on paper.
- It works on a phone screen and does not widen the table; no new column is added. Without JavaScript the pill links to a plain page.
- Who can see and change notes, and the 1,000-character limit, do not change. The app never runs HTML in a note.

**U315 A banner when magic starting items are left.** As a player, I want a clear banner when my character still needs magic starting items, so I do not miss it. *(player_characters, starting_equipment)*
- A banner near the top of the character sheet says "You have magic starting items to choose", with a "Choose magic items" button to the magic step. It replaces the small icon button in the toolbar.
- It shows while at least one slot is left to fill, including before the step is opened and after a request is declined.
- It hides once every slot is picked or waiting on an admin, or starting items are marked done.
- The owner, club admins and game masters see it.
- If the inventory lock notice also applies, one combined notice shows, not two. It fits at 390 and 1280 wide and does not print.

## Quests

**Q1 Item quests.** As a club admin, I want to make quests where players can turn in items to get rewards, so we can inspire players to collect interesting items. *(quests, items, player_characters)*
- Players turn items in themselves; no admin has to approve it.
- Turned-in items can be used up, and the player specifies a quantity.
- Only items can be turned in, not coins; coins are for buying things.
- Rewards can be coins, items, or both.

**Q2 Effective dates.** As a club admin, I want effective dates for quests, so some quests will time out without being completed. *(quests)*
- A quest has a start date and an end date, so quests can be made before they go live.

**Q3 Completion limits.** As a club admin, I want to set limits on how many total times a quest can be completed at the club level and how many times a single character can complete it. *(quests)*

**Q4 Quests per club.** As a site admin, I want quests to be defined at the club level, so different clubs' quests do not bleed into each other. *(quests)*

## Shops: stories from your answers

**S1 Shop pricing.** As a club admin, I want each item to have a value, and each shop to have a default sell percentage (what players pay) and a separate default buy percentage (what the shop pays players) of that value, which I can override item by item within a shop, so that a shop can sell most items at 100% of their value but sell rope at 50%. *(shops, items)*
- Players can sell items to a shop at that shop's buy percentage of the item's value, unless the item has an override in that shop.
- An override applies only within the shop it is set in.

**S2 Shop rotations.** As a club admin, I want shop rotations with start and end dates, where a shop can appear in more than one rotation, so that I can set rotations up before they go live. *(shops)*
- A rotation only sets when its shops open and close.
- A shop's inventory is an ongoing list that carries over between rotations, and stock quantities are kept per shop, not per rotation.

**S12 Shop street position editor.** As a club admin, I want a drag-and-drop grid showing each lot on my club's street (club shops, player stalls, and filler buildings), so that I can set the shops' street positions visually instead of editing numbers on a form. *(shops)*
- Only club shops are reorderable; player stalls are shown as context and cannot be dragged.
- Dragging a shop onto another shop reorders the shop sequence.
- Saving writes street_position to each of the club's shops in the new order, starting at 0, and redirects back with a success message.
- Player stalls and shops of other clubs are not changed by saving.

## Carried over from the first draft

These still apply and are not covered above. Keep, change, or drop them. C6 (correct a mistake) was merged into U14.

**C1 Browse items.** As a player, I want to see the items a shop currently has, with prices and any remaining quantity, so that I can decide what to buy. *(shops)*

**C2 Buy an item.** As a player, I want to buy an item for one of my characters so that the price comes out of that character's coins. *(shops, player_characters)*
- The purchase fails with a clear message if the character cannot afford it.
- A purchase is all or nothing: no half-finished purchases.

**C3 Last one wins.** As a player, I want a clear "already sold" message when someone else buys the last unit first. *(shops)*
- Two players buying the last unit at the same moment never both succeed.

**C4 Live shop.** As a player, I want the shop screen to reflect what I have just bought or sold, without me having to reload. *(shops)*
- The shop updates when the page loads and after the player's own purchase or sale.
- It does not refresh on a timer while the page sits open, so an expanded "Preview contents" stays open until the player closes it.

**C6 Price changed.** As a player, if an item's price changes between when I open the "Buy" modal and when I confirm, I want to be told the new price and asked to confirm again, rather than being charged a price I did not agree to. *(shops)*
- The buy modal shows the price the player was shown.
- Submitting with a stale price re-opens the modal at the new price with a warning; no purchase happens until the player confirms at the new price.

**C5 Ledger.** As a player, I want to see a history of every time each of my characters gained or lost items or coins, newest first, with a note on what happened (for example `sold to <shop name>` or `awarded by game master <name>`), so I can see where things came from and went. *(player_characters)*

**C7 Nightly backup.** As an admin, I want a nightly copy of the database stored outside the server so that a server or account problem does not lose a club's data. *(site-wide)*

**C8 Predictable cost.** As an admin, I want the hosting bill to stay at the fixed monthly price so that I am never surprised by a charge. *(site-wide)*

## Items: proposed story

**I1 Homebrew items.** As a club admin, I want to add my own items to my club's catalogue (name, description, traits and other details, price) so that my club can use homebrew items that other clubs never see. *(items)*

## Map: decisions and stories

Decided: maps stay very basic. No art. A club can have several hex maps (for example one per world). Storage is kept simple, and tiles are drawn with plain colors and symbols. A map grows without limit in every direction. Its first tile, "safe town", sits at position 0,0, and other tiles are placed by their position relative to it. A tile with nothing defined on it shows blank. Game masters see the whole map; players see only the tiles their characters have visited and the locations they have found (M16).

**M1 Several maps.** As a game master, I want to create more than one hex map for my club so that each world gets its own map. *(map)*

**M2 Unlimited growth.** As a club admin, I want maps to grow in size indefinitely, with "safe town" at 0,0 and locations added at any other position, so that exploration is never boxed in. Tiles with no location or encounter appear blank. *(map)*

**M3 Several locations per tile.** As a game master, I want more than one location on a tile (for example a town and some nearby ruins), and I want each tile to show how many locations it holds. *(map)*

**M4 Mark locations.** As a game master, I want to give a location a name, a color, and a symbol so the map shows what is there at a glance. *(map)*

**M5 Player notes and GM notes.** As a game master, I want separate player notes and GM notes on every location, so I can leave tips for other game masters while players who can see the location (M16) see only the player notes. *(map)*

**M6 Record encounters.** As a game master, I want to add encounters to a location during play and afterwards, noting what the players ran into and what they did, so the map is a record of places players could return to. Players see a location and its encounters only once a character they are viewing the map as has found it (M16); visiting the tile is not enough. *(map)*

**M7 Track visits.** As a game master, I want to record which characters have been to which tiles, picking several characters at once for a party. *(map, player_characters)*

**M8 Player map.** As a player, I want to look at the digital map for my club and choose some or all of my own characters to see where they have been, so I can look back and find where something happened. *(map, player_characters)*
- The map starts filtered to the character selected in the top bar (U22).
- I can change the filter to any of my characters, one or several. This overrides the top-bar selection on the map only; it does not change the character I act as elsewhere.
- With several characters picked, I see every tile any of them visited and every location any of them found.
- Game masters and club admins who own characters can filter the same way, alongside the views in M10.

**M9 Print the map.** As a game master or player, I want to print the map I can see, to bring to the table. A player prints the view for the characters they selected in M8. *(map)*

**M10 Two views for game masters.** As a game master, I want to see and print one copy of the map with everything visible and another copy showing only what my players can see, so I can check what they know and put the right map on the table. For the players' copy I pick the group of characters that make up the party, the same way a player picks theirs in M8. *(map, player_characters)*

**M11 Target level.** As a game master, I want to set a target level on a location, in bands of two challenge ratings (CR 1-2 up to CR 19-20), so players and game masters know roughly how strong it is and how much XP to award the party for discovering it and for exploring it. The app shows the XP amounts; it does not track anyone's XP. *(map)*

**M12 Ask for credit.** As a player, I want to ask for a tile to be marked visited, or for a location to be marked discovered, explored, or found (M16), by one or several of my characters, based on how a session went. The game master or club admin approves or declines, much like an item request. Nothing is declined automatically, so a character left out of a credited group by mistake can be added by asking. *(map, player_characters)*
- A player can ask about an unfound location shown as "?" on a visited tile (M16) by picking that placeholder, without learning anything more about it. The usual ask is a found mark or explored credit; discovered credit is for a character left out of the first group by mistake.
- Players cannot ask for first discovery. A location nobody has discovered yet does not appear at all, and only a game master or club admin records its first discovery (M14). A player who thinks it was missed tells the game master, for example through a message (U13).

**M14 Discovered or explored.** As a game master, I want to record which characters discovered a location and which explored it, so the XP for each is clear. Only the first group to discover a location gets discovery credit, and only one group gets explored credit, which can be a different group that comes later if the first failed or avoided it. Later characters who visit are not added to either. A game master or club admin can correct either credited group, adding or removing characters. Recording either also marks the tile as visited for those characters. *(map, player_characters)*

**Parties.** A "party" is not a record. It just means the list of characters I pick for a given day or action (M7, M10, M14). We do not track sessions or who played in them, though that may change later.

**M15 Where to go back.** As a player, I want the map to clearly mark locations my characters have found that nobody has explored yet, and to show each location's target level, so we can see which places to return to once we are stronger. Everyone who can see a location sees the characters credited with discovering and exploring it. *(map)*

**M16 Hidden until found.** As a game master, I want a location to stay hidden from players until a character they are viewing the map as has found it, even when that character has visited the tile, so the map does not give away what is still out there. *(map, player_characters)*
- A character has found a location if it is credited with discovering or exploring it (M14), or if it has a found mark. A game master or club admin can give one or several characters a found mark on a location. It gives no XP and does not change either credited group; it only lets those characters see the location. This covers characters who arrive after another party already discovered or explored it. Found marks can be removed to correct mistakes.
- On a tile the viewer's characters have visited, a location that someone has discovered (any character, from any player, holds discovery credit) but that the viewer's characters have not found shows as an unnamed "?" placeholder. It reveals only that something is there: no name, symbol, notes, encounters, target level, or credited characters. Players can ask for credit on it (M12).
- A location that nobody has discovered yet is left out completely, with no placeholder.
- A tile's location count (M3) counts the found locations and the "?" placeholders the viewer can see, never undiscovered ones. A visited tile whose locations are all undiscovered looks like an empty visited tile.
- Game masters and club admins see every location in their full view, and their players' view (M10) follows this same rule for the characters they pick.
- Printing (M9) follows the same rule as the screen, placeholders included.

**M13 XP table.** As a club admin, I want the XP amounts for each target level to be editable for my club, starting from the West Marches table, so a club can use its own numbers. *(map)*

The default table, as you gave it:

| Target level | Discovering | Exploring |
|---|---|---|
| CR 1-2 | 75 | 225 |
| CR 3-4 | 200 | 400 |
| CR 5-6 | 2,825 | 8,475 |
| CR 7-8 | 5,000 | 15,000 |
| CR 9-10 | 7,500 | 22,500 |
| CR 11-12 | 9,000 | 27,000 |
| CR 13-14 | 10,000 | 30,000 |
| CR 15-16 | 13,750 | 41,250 |
| CR 17-18 | 17,500 | 52,000 |
| CR 19-20 | 22,500 | 67,500 |

Worth checking against your source: CR 5-6 jumps from 400 to 2,825, and most rows are exactly 3 times discovering (CR 3-4 is 2 times, CR 17-18 is 52,000 rather than 52,500). Because M13 makes the table editable, a typo is easy to fix later.

Still to settle for the map:

- **Tile grid.** Positions will be hex coordinates; the exact scheme is a design detail for later, not a story.

## Agent access (MCP): proposed stories

MCP (Model Context Protocol) is a standard way for an AI agent to call a list of named actions on another program. The app would publish a small set of actions, and a game master's agent connects to them and uses them on the GM's behalf. These stories are drafts for you to cut or change.

Design principles:

- The agent acts as the game master who connected it, with that GM's permissions in one club and nothing more.
- The agent **proposes**; the game master **confirms** on the site. Nothing changes a balance or an inventory until the GM confirms. Agents misread notes, and the ledger is append-only, so a mistake is cheaper to catch before it lands.
- **Everything is propose-then-confirm** in the first version; no change applies directly.
- Applied changes go through the same rules and ledger as anything a GM does by hand, and are marked as recorded through an agent.
- Shop proposals are approved by club admins, not game masters (differs from items, A5).

**A1 Connect my agent.** As a game master, I want to connect my agent by signing in to the app with my own account, choosing one club, and approving the connection, so I do not have to copy secrets around. I can see my connected agents, when each was last used, and revoke any of them. For agent software that can only use a fixed token, I can create a personal token for one club instead, which I can also revoke. *(agent_access, accounts)*

**A2 Look things up.** As a game master's agent, I want to list the club's characters and search its item catalogue, so I can match names in session and loot notes to real records. It cannot see player emails, messages, or other clubs. *(agent_access)*

**A3 Propose awards from notes.** As a game master, I want my agent to turn my session and loot notes into a proposed batch of awards (coins or items for named characters, each with a note and a date), so I do not type them in by hand. Nothing is applied yet. Sending the same batch twice does not create two. *(agent_access, ledger)*

**A4 Review and confirm.** As a game master, I want to see the proposed batch on the site, fix or remove lines, and confirm it, so that the awards are applied to the ledger with my name and the note "recorded through an agent". *(agent_access, ledger, player_characters)*

**A5 Propose new items.** As a game master, I want my agent to propose a new catalogue item (name, description, traits, value) when loot is not in the catalogue, instead of guessing a match, and I or a club admin approve it before it can be awarded or stocked. *(agent_access, items)*

**A6 Undo a batch.** As a game master, I want to reverse a confirmed batch in one step, which adds reversing ledger entries and leaves the history intact. *(agent_access, ledger)*

**A7 Map updates from notes (coming soon).** As a game master, I want my agent to propose visits, discovered or explored credit, and encounters from my session notes, reviewed and confirmed the same way (M7, M12, M14). This is planned for soon after the first version, not part of it. *(agent_access, map)*

**A9 Agent reads the club's shops.** As a game master's agent, I want to list the club's shops. I want to read one shop's details, so I can see what each shop sells. It is read only and club scoped. The results show each shop's stock rows: item name, quantity, bundle units, and percent overrides. *(agent_access, shops)*

**A10 Agent proposes a new shop.** As a game master's agent, I want to propose a new shop with `propose_shop`. The club reviews it before the shop exists. The proposal follows the shop form rules. Name is required and unique in the club, case-insensitive. Text limits apply. Sell and buy percents run from 0 to 1000. No shop exists until a club admin approves. An optional idempotency key returns the same proposal when repeated. A pending proposal with the same name from the same connection returns the same proposal. At most 20 pending shop proposals per connection. *(agent_access, shops)*

**A11 Admin reviews with before and after.** As a club admin, I want to list proposed changes with a status filter. I want to open a detail page with a before and after table. I check the shop before I decide. The proposal result links to the detail page. Club admins only. A game master or player gets 403. *(agent_access, shops)*

**A12 Admin approves or rejects.** As a club admin, I want to approve or reject a pending shop proposal. So an approved shop is created and a rejected one is not. A decided proposal cannot be decided again; the app shows an info message. Every step is written to the token audit log: propose, approve, reject, undo. *(agent_access, shops)*

**A13 Admin undoes an untouched shop.** As a club admin, I want to undo an approved shop proposal. Undo deletes the shop only if it is untouched. The app refuses if the shop was edited. It refuses if the shop has stock, rotations, favourites, or ledger entries. It refuses if the shop is already gone. The refusal message says why. There is no Retire feature and no hidden flag. The app never deletes data that has history. *(agent_access, shops)*

**A14 Approvals dropdown entry.** As a club admin, I want the approvals dropdown to show "Proposed changes" with the pending count. So I can open the proposed changes list from any page. Club admins only. *(agent_access, shops)*

**A15 Agent reads the club's downtime actions.** As a game master's agent, I want to list the club's downtime actions with their current status (live, upcoming, ended), and read one action by id. It is read only and club scoped. *(agent_access, downtime)*

**A16 Agent proposes a new downtime action.** As a game master's agent, I want to propose a new downtime action (name, description, cost in points, start and end dates) with `propose_downtime_action`. The club reviews it before the action exists. The proposal follows the downtime action form rules. Name is required and unique among active actions in the club, case-insensitive. Text limits apply. Cost is 1 or more. The end date is not before the start date. No action exists until a club admin approves. An optional idempotency key returns the same proposal when repeated. A pending proposal with the same name from the same connection returns the same proposal. At most 20 pending proposals per connection. *(agent_access, downtime)*

**A17 Agent proposes editing or retiring a downtime action.** As a game master's agent, I want to propose changing named fields of an existing downtime action (`propose_downtime_action_update`) or retiring one by setting its end date (`propose_downtime_action_retire`). The action is identified by name, case-insensitive. Nothing changes until a club admin approves. Actions are never deleted; retiring sets an end date. *(agent_access, downtime)*

**A18 Admin reviews and decides downtime action proposals.** As a club admin, I want to open a downtime action proposal's detail page with a before and after table, for create, update, and retire. I want to approve or reject it, and undo an approved one. Approval applies in one transaction and refuses with a clear reason if the action changed since the proposal. Undo restores the snapshot and refuses with a clear reason if the action was edited or used since, or has entries. Every step is written to the token audit log: propose, approve, reject, undo. Club admins only; a game master or player gets 403. *(agent_access, downtime)*

**A59 Agent pages long MCP lists.** As a game master's agent, I want to page through long read lists with `offset` and `limit`, so I can reach rows past the first 100. Each read list returns `total`, `has_more`, `offset` and `limit`, and I page to the end by repeating with `offset += limit` until `has_more` is false. I can filter the item catalogue by rarity, magic type, value range and missing weight, and ask for a compact item row. *(agent_access)*

**A69 Agent reads character options.** As a club admin's agent, I want to read the species, classes and backgrounds of my club, with their order and whether each is active, so I can plan changes. *(agent_access, character_options)*

**A70 Agent proposes character option changes.** As a club admin's agent, I want to propose adding, renaming, reordering, deactivating or reactivating a species, class or background. A club admin approves or undoes the proposal on the review page. Renaming updates the text on characters. Undo is refused when the option changed since, or when a character or starting entry uses an option I added. Only a club admin's connection can propose these changes; a game master's connection is refused with a plain sentence. *(agent_access, character_options)*

**A71 Agent bundles new character options with their starting equipment.** As a club admin's agent, I want to propose a new class or background together with its starting equipment entry in one bundle, so a new option arrives complete. The entry names the new option, so the option need not exist first. One review approves all of it in order, and undo reverses all of it. A name that repeats an existing or sibling option is refused, with every problem listed. Only a club admin's connection can propose a bundle with character options. *(agent_access, character_options)*

Not included: players' agents, spending a player's coins, and anything outside the connecting GM's club.

## Later

- **Top bar placement**: a separate story to adjust how the top-bar shortcuts are placed as more are added (Character stats, U174, joins the bar after Map). Owner will write it after the Character Stats stories are built.
- **Downtime action limits and prerequisites**: rules such as a cap on uses per character, a cooldown, or a requirement that a character meet something first (hold an item, reach a level, or have done another action). Not in Round 32. Players spend points freely for now (A22). If this comes back, keep any requirement a check only, so items are still spent at quests.
- **lore**: out of scope for now. The world notes in the [dnd-world-keeper](https://github.com/bernvaughn/dnd-world-keeper) repo should eventually live in this app instead of that separate repo, so they are more available. When it comes up, decide whether some lore can be game-master-only.
- **Donate button**: which service it points to is still to be decided; dig into it later.

## Decisions so far

- **Permissions.** The site admin is separate from club permissions. Club admin and game master are separate permissions that one account can hold together. The donate button and the backup and cost stories are the site admin's; everything else is club-level.
- **Login without email.** The app never sends email. Admins create accounts and hand out one-time temporary passwords, people choose their own on first sign-in, and admins reset passwords for members of their club when they administer every club that person belongs to, and the site admin handles the rest (U18-U20). Email addresses identify accounts and are never mailed.
- **Agent access.** A game master's agent connects through MCP, proposes batches of awards from notes, and the game master confirms them on the site (A1-A4, A6). It also proposes new items, shops, and downtime actions, which a club admin approves on one review list (A5, A10-A18, Round 32). Nothing changes until someone confirms. Map updates from notes (A7) are still to come. Some GMs use Claude and some use Meta's Muse.
- **Clubs.** Each club's data is separate, and the email whitelist belongs to a club. A person can have characters in several clubs; a character never moves between clubs. Game masters can own characters and play when they are not running a session, and club admins can hand a character from one player to another (U16).
- **Items.** Each club has its own item catalogue (the `items` app), so clubs can add their own homebrew items. The `shops` app holds inventories that point at the catalogue, with a stock amount per item, and handles buying and selling. A shop only sees its own club's items.
- **Shop prices.** Each item has a value. Each shop has a default sell percentage and a separate default buy percentage of that value, which can be overridden item by item within the shop (S1).
- **Rotations.** A rotation only sets when its shops open and close, and a shop can be in several rotations. A shop's inventory is an ongoing list that carries over between rotations, with stock quantities kept per shop (S2).
- **Coins.** Stored as copper and shown as copper, silver, gold, and platinum (10 copper = 1 silver, 10 silver = 1 gold, 10 gold = 1 platinum). No platinum is shown under 10,000 gp; from 10,000 gp up the normal split is used (U30). Each denomination has its own colour, always with its label (U29).
- **Ledger.** The `ledger` app records every gain or loss of items or coins for a character, with a note and a date.
- **Who sees what.** A character's inventory and coins are visible to its owner, game masters, and club admins, and game masters keep that view even while they play a character of their own. A player's email is visible to club admins only. On the map, game masters and club admins see everything; players see only the tiles their characters have visited and only the locations those characters have found (M16).
- **Quests.** Players turn in items themselves, with a quantity, and only once they have everything the quest asks for (no partial turn-ins); turned-in items are always used up; coins cannot be turned in; rewards can be coins, items, or both; quests have start and end dates.
- **Message content.** Mostly free text, with an optional choice of which of the sender's characters it is about. They live in `accounts` for now; a separate messaging app may make sense later.
- **Printing.** A printout is a cheat sheet of item name, description, traits, and other details, not a record of ownership.
- **Buying and selling.** A shop can buy items it does not sell, but an item is purchasable only if the shop already sells it (bought items do not become stock on their own).
- **Always-open shops.** A rotation with no close date.
- **One-of-a-kind items.** There are none as a special kind. A unique item is an ordinary club catalogue item that a shop stocks one of, or that a game master gives out once.
- **Messages.** Admins can mark a message handled or closed. There are no in-app replies; the admin talks to the player at the next session.
- **Map visits.** Recorded per character, not per player.
- **Map shape.** Maps grow without limit. Safe town is at 0,0. Empty tiles are blank. A tile can hold several locations and shows how many. Locations have separate player and GM notes, and encounters belong to locations and are added during play or afterwards. Players see a location and its encounters only once a character they are viewing the map as has found it; visiting the tile is not enough (M2-M6, M16).
- **Shop and character pages.** A shop page is a banner in the shop's preset colour with a preset shopkeeper silhouette over a counter-style item table (U34). A character page is a printable character sheet (U35).
- **Look.** The Bootswatch Journal theme (MIT) for Bootstrap 5 across the whole site, served by the app, with compact tables and forms on dense pages (U21).
- **Navigation.** The most-used pages are icon shortcuts in a one-row top bar (U58, U59). Every page is also in the side menu, grouped by use: Home, Characters, Items and shops, Quests, Map, Sessions, Downtime and money, Club, Mail, Agent access, Account, and Site admin (`MENU_GROUPS` in `accounts/navigation.py`). Links show only for people who may use them, and role-only links are coloured with a legend (U167, U168). The club name, the person's name, the selected character, approvals, and log out never collapse into the hamburger menu (U27, U32, U121).
- **Modals.** Buying (U31), map tiles (M17), and inbox grants (U28) open in modals. Each still has a plain page that works without JavaScript.
- **Inbox grants.** Club admins can grant coins, items, and map credit from a message, through the same rules and ledger as manual adjustments and map credit, and mark the message handled in the same step (U28).
- **Target level and XP.** A location has a target level band; the XP table is editable per club and shown for reference (M11, M13). Each location has one credited discovery group (the first) and one credited explored group (which may differ). Game masters and club admins can correct them, and everyone who sees the location sees the credited characters (M14, M15). Players can ask for visits, discovered, or explored credit, which a game master or club admin grants, with no automatic declines (M12). A party is only a list of characters picked at the time, not a stored record.
- **Magic item type.** Catalogue items carry an optional magic item type (Armor, Potion, Ring, Rod, Scroll, Staff, Wand, Weapon, Wondrous item) instead of a yes/no wondrous tag; treasure themes come later (U91).
- **Slips and cards.** Slips and item cards share the adventurer's-pass look: double border, notched corners, wordmark font. Players can print one card per item type or one per item (U87, U88, U90).
- **Footer and item details.** Every page has a small footer with copyright and credits, never printed (U94). Item details open from an "i" icon beside the name; items have a GM-only details field that players never see (U95, U96).
- **Containers.** Any item can be a container (`is_container`). Slots have chance, weighted options, quantity ranges, and unknown flags. Opening writes an `opened` ledger entry and a `ContainerOpening`. Previews go through `loot_preview()`; unknowns are masked to `???` for players and agents. Nesting allowed (max depth 3, no cycles). Existing packs migrated by idempotent `seed_pack_containers` command. Agent `search_items` returns `is_container` and masked `loot`. Residual: an unknown slot's content item is a normal catalogue item; its name may appear elsewhere without revealing it is in a box.
- **Death and archive (U138-U147).** Dead and archived are separate states on a character. Players can mark their own characters dead. Dead characters cannot buy, spend, or turn in, but can sell junk and keep a stall, which shows a memorial. Coins from the stall keep going to the dead character and just collect there, unusable for now; a way to use them may come later. A replacement character may claim starting equipment as usual. Archived characters are hidden everywhere and cannot act until unarchived. Neither removes any data.
- **Play sessions (P1-P11).** Sessions are club-scoped calendar entries in the club's time zone, with no seat cap. RSVPs are per player, and attendance is per character (round 25). Sessions do not repeat (round 25). Attendance can optionally award downtime points once (P9).
- **Email (E1-E11).** Email goes through Resend's HTTPS API only. It never replaces a flow that works without it: admins can still hand out temporary passwords and reset passwords. Emails carry one-time links, never passwords. Required emails are the welcome link and password resets; session reminders and notices are optional per person and club. Round 20 supersedes the earlier "no email for now" decision.
- **Item names (U148-U153).** A variant item is named "Variant (Kind)", for example "Drum (Musical Instrument)". Renames keep the same item record, so nothing a player owns changes. The store sells "Map Case" and "Scroll Case" separately, and the Diplomat's Pack rolls each of its two cases between them. Existing clubs catch up with a dry-run-by-default command.
- **Weight (U154-U156).** Weight is information only and never blocks anything. Default capacity is 15 times Strength, with a per-character override.
- **Player-written items (U159-U163).** A free-text inventory entry with a name and quantity, no value, and no sale. Admins review, promote, merge, or match them to catalogue items, and the player gets a note.
- **Where things are spent.** Items are spent at quests, coins at shops, and downtime points at downtime actions. A downtime action costs downtime points only, and only its start and end dates limit it. Points are loosely about days, but the site does not tie them to days (A22).
- **Left for later.** Lore and the donate service.

**A65 Agent sees where an item is used.** As a game master's agent, I want to call `get_item_usage(item_id)` to see everywhere an item is referenced, so I can warn the club before retiring or renaming it. *(agent_access, items)*
- Returns a structured report with lists (capped at 25 rows each) and totals for: container loot slots, shop stock, quest requirements, quest rewards, downtime rewards, starting equipment lines.
- Also returns aggregate counts only: characters holding the item (and total units), player stalls offering it, pending starting equipment requests, magic starting slots referencing it, pending batch lines naming it.
- GM-only unknown container slots are hidden from callers who cannot see GM details.
- The same data powers warnings in `propose_item_retire`, `propose_item_update` (when renaming), `validate`, and the admin review page.
- Warn only: approval is never blocked, and no reference is changed automatically.

**A66 Item updates and retires in a bundle.** As a game master's agent, I want `propose_bundle` to accept `item_updates` and `item_retires` alongside new items, so I can retire "Rope" and rename "Hempen rope (50 ft)" to "Rope" as one proposal an admin approves in one step. *(agent_access, items)*
- Validation runs the children in order, so a name freed by an earlier retire or rename can be used by a later update or new item.
- Approval applies all children in one transaction; undo reverses them in reverse order and restores both items.
- Approving one child alone is refused while a child it depends on is pending, and the refusal names that child.
- At most one update or retire child may target the same item name; a bundle still holds at most 25 children.

**A67 An item leaves an empty container behind when consumed.** As a player, I want consuming a potion to offer "Keep the empty vial", ticked by default, so the empty item lands in my inventory in the same action. *(items, player_characters)*
- An item can set what it leaves behind (another item of the same club) and how many per unit (1–99, default 1), on the item form, in the admin, and via `propose_item` / `propose_item_update` (`leaves_behind_item_id`, `leaves_behind_qty`; blank clears on update; bundles use `leaves_behind_ref`).
- An item cannot point to itself or another club's item; retired targets and loops are refused. Enchanted (generated) items inherit both fields from the base.
- The Consume action shows the keep box when the empty item is set and not retired. Ticked, the same ledger entry adds `qty × units` of the empty item; unticked adds nothing. GM/admin consume is unchanged. Retiring or renaming an empty item others point at shows a where-used warning.

## Round 52: what is new (2026-12-14)

**U316 Read what is new from the version number.** As a user, I want to click the version number in the footer and read what is new, so I know which features were added. *(accounts)*
- The footer version links to a changelog page, grouped by version with its release date, newest first. The running version is marked.
- Each entry is one or two plain sentences about what a person can now do. Entries for game masters or club admins only are marked.
- Readable signed in or out. It shows no club data and nothing secret. It fits 390 and 1280 wide.

**U317 The changelog stays current by itself.** As a maintainer, I want one source for the changelog that gets its versions without manual edits. *(core, deploy)*
- Entries are files in `changelog/entries/`, with past releases in `changelog/past_releases.toml`. The page and the MCP tool both read them through `core.changelog`. Nothing calls GitHub at run time.
- A change that users or agents can see adds its entry in the same PR (AGENTS.md).
- At deploy, `python -m core.changelog stamp --tag vX.Y.Z` gives each entry the first tag that added it. A stamp failure only warns. Unstamped entries show as "Not released yet".

**A68 Agent reads what is new.** As an agent, I want to read the changelog through MCP, so I can use new features when I propose things. *(agent_access)*
- A read-only tool returns the same entries, optionally only those since a given version, paged like other list tools.
- Entries that change what an agent can propose name the tool or field that changed.
- `whoami` and `describe_mcp` report the current version and point to the changelog tool.

**U318 A shop's buy mode and buy list.** As a club admin, I want to set what a shop buys, so a specialist shop only takes what suits it, and can pay well for things it never sells. *(shops)*
- Each shop has one buy mode. Everything (default) buys any item at its buy %, as today. Whitelist only buys only items on its buy list; stocked items are not included unless also listed, and an empty list buys nothing. Stocked only buys only items the shop also sells; a sold-out item still counts.
- The buy list is kept apart from stock. Each entry is an item with an optional buy % override. A shop with a buy list and no stock works. Changing the mode never deletes entries or stock overrides.
- The buy % comes from the buy list entry, else the stock override, else the shop default. The list is used only in Whitelist only mode.
- The server refuses a refused item in every way of selling: the sell modal, selling one item, selling several, and selling junk from the shop page and from the dashboard. Player shops do not change.

**U320 See what a shop will buy.** As a player, I want to see what a shop will buy, so I do not try to sell something it refuses. *(shops)*
- On the shop page, "Your inventory" shows only items the shop will buy, with no Sell button on the rest. A line such as "3 items this shop won't buy are hidden" shows whenever any are hidden.
- Sell junk on the shop page offers only junk the shop buys and says how many were left out. When the shop buys none, it says so and hides the Sell button.
- Prices shown use the same buy % as the sale.
- It fits 390 and 1280 wide.
- "Sell junk" from the character sheet lists only open shops that buy at least one junk item. Each shop shows the junk it won't take, and a line says how many open shops buy none of it. When no open shop buys any, it says so. With one such shop it opens that shop's Sell junk at once.
- The dashboard quick action sells to the best open shop that buys at least one junk item, and says how many items were left out.

**U319 Buy list by item tag, with bulk tagging.** As a club admin, I want a buy list entry for an item tag, so a jeweler can take every gem with one entry instead of 53. *(shops, items)*
- A buy list entry can be an item tag (club item tags, U204), with an optional buy % override. It covers every item with that tag, including items tagged later. Tags match, never the free-text traits field.
- The buy % is the item entry, else the tag entry (the highest if several match), else the stocked item's override, else the shop default. Tag entries count only in Whitelist only mode.
- A retired tag is ignored for matching and its entry is kept.
- The shop form can add and remove tag entries.
- Bulk tagging: in the item catalogue, select several items (for example everything matching a search) and add a tag to all of them at once. Only people who can edit items.
- Shop departments use the same tags, so a "Gem" tag serves both. Works at 390 and 1280 wide.

**A72 Agents set a shop's buy mode and buy list.** As a game master's agent, I want to set a shop's buy mode and buy list, so I can propose specialist shops. *(agent_access, shops)*
- `propose_shop` and bundle shops accept the buy mode and buy list entries (items by id or bundle temp id, tags by name, optional buy %).
- `propose_shop_stock` can change the mode and buy list of an existing shop (add, change, remove).
- `get_shop` returns the mode and the buy list.
- `validate` checks them and reports all problems.
- Admin review shows before and after. Nothing applies until approved. Undo restores the earlier mode and list.
- `describe_mcp` documents it.
- Buy list entries name an item by id (or bundle temp id) or a tag by name, with an optional buy %. `propose_shop_stock` adds, changes and removes entries by item id or tag name.

**U321 Buy mode and buy list on the shop form.** As a club admin, I want to choose a shop's buy mode and manage its buy list on the shop form, so I can set up specialist shops. *(shops)*
- The shop form has a Buy mode choice: Everything, Whitelist only, Stocked only (U318).
- A saved shop shows its buy list. Items are added and removed with the shared item picker, each with an optional buy %. An entry without a buy % shows that the default applies: the stock line's buy %, else the shop's buy %.
- An item can be on the list once. Items of another club and retired items cannot be added. A retired item's entry stays and is marked.
- Changing the mode keeps every entry. When the mode is not Whitelist only, the form says the list is kept but not in use. In Whitelist only mode with an empty list, it says the shop buys nothing.
- The stock table's Buy price uses the same rules as a sale, and says when the shop will not buy an item.
- It fits 390 and 1280 wide.

## Round 53: session defaults (2026-12-14)

**U320 A default location for new sessions.** As a club admin, I want to set a default session location, so nobody types the same place for every new session. *(sessions)*
- Session settings has an optional "Default session location" field, up to 200 characters.
- The new session form starts with it filled in. It can be changed or cleared before saving.
- Editing a session never changes its location. Changing the setting does not change existing sessions.
- Any other way of creating a session uses the default when it gives no location. With no default set, nothing changes.

## Round 54: trait pills (2026-12-14)

**U322 Item traits as colored pills.** As anyone looking at an item, I want its traits shown as pills, so they are easy to read and look the same everywhere. *(items)*
- Each trait shows as its own pill wherever traits appear: item details pop-up and page, character item card, both item pickers, the catalogue, and the agent proposal page. Enchanted items show the merged traits.
- Traits are stored as comma separated text. Saving from a form or an agent proposal joins a list; it never stores a printed list. Editing stays a text field.
- Each trait has a stable default color from a fixed palette, with readable contrast. The pill always shows the trait name, so color never carries the meaning alone.
- Club settings has a "Trait colors" section. A club admin picks a palette color for a trait or resets it to the default. Matching ignores case. Each club has its own colors.
- Item tags (shop departments, buy lists) do not change. It fits 390 and 1280 wide.
- Superseded by U323: traits are retired in favor of tags, so the trait pills and the "Trait colors" section are not built.

**U323 One list of labels on items.** As a club admin, I want one list of labels on items (tags), so I do not keep traits and tags in step. *(items)*
- A migration turns each trait of an item or enchantment into a tag of that club. Names match ignoring case and reuse existing tags. A retired tag is reused and stays retired.
- A value in brackets goes into the description and the rest is the tag: "Thrown (range 20/60)" becomes the tag "Thrown" and "range 20/60" is added to the description. A trait longer than 40 characters goes into the description. No text is lost.
- An enchantment trait becomes a tag the enchanted item gains. The enchantment's require rules do not change.
- The migration prints, per club, the tags it created and the existing tags that gained items.
- The item form, enchantment form and admin no longer have a traits field.

**A73 Agents propose item tags.** As a club admin's agent, I want to propose "tags" on an item instead of "traits". A tag that does not exist yet is shown in the proposal and created only when an admin approves. *(agent_access, items)*

## Round 55: map terrain (2026-12-14)

**M20 Set a tile's terrain.** As a game master or club admin, I want to set or clear one terrain on a tile, so the map shows the land. *(map)*
- The terrains are fixed: forest, plains, hills, mountains, water, swamp and desert. A tile has at most one.
- Only game masters and club admins can set it. A tile with a terrain is stored even with no location.

**M21 See terrain on the map.** As anyone who can see a map, I want each visible tile to show its terrain with a pattern, a name and a legend, so I can tell forest, plains, mountains and water apart. *(map)*
- Hidden tiles reveal nothing about terrain, on screen, in print and in the session pack.
- It fits 390 and 1280 wide.

**M22 Paint terrain on many tiles.** As a game master or club admin, I want to pick several tiles and give them one terrain in one step. *(map)*
- The same step can clear the terrain of the picked tiles.

**A74 Agent reads terrain.** As a game master's agent, I want to list maps and read the terrain of a map window. *(agent_access, map)*

**A75 Agent proposes terrain.** As a game master's agent, I want to propose terrain for several tiles, so a club admin can approve it in one review. *(agent_access, map)*
- A proposal covers up to 200 tiles.

## Round 56: character features, level choices and subclasses (2026-12-14)

This round adds user stories for character features, level choices and subclasses. It is docs only: it changes no code, no templates, and no migrations. The sheet shows skills, saving throws, the proficiency bonus, and the features of the character's class, subclass, species, background and feats. A level that asks for a choice prompts the player, and the app records the pick. It is a convenience, not a rules engine. It builds on the sheet (U35), the character options (A70, A71), the SRD credit on spell scrolls (U313), and death and archive (U138-U147). Multiclassing is a separate epic.

### Rules every story shares
1. **A convenience, not a rules engine.** The app adds the ability modifier and the proficiency bonus. It works out feature uses and the level-table row from the feature's number fields only (see Round 74). It does not work out AC, HP, attacks, damage or combined spell slots. Feature text says those.
2. **Summaries, not rule text.** Seeded feature summaries are at most 400 characters, written from the SRD PDF.
3. **SRD only.** Seed content is the SRD 5.2.1 under CC-BY-4.0. A name that is not in the SRD gets no seeded features.
4. **Seeding is explicit.** `seed_srd_features --club <slug>|--all` is a dry run unless `--apply` is given. New clubs get the content when they are created.
5. **Credit is shown.** The SRD credit shows under the features panel.
6. **Proficiency bonus.** It is `2 + (level - 1) // 4`. A blank level counts as level 1 and says so.
7. **Expertise doubles.** A proficient skill adds the bonus once. Expertise adds it twice.
8. **Blank scores show a dash.** A skill or save with a blank ability score shows a dash, not a number.
9. **Features follow level.** Class and subclass features show up to the class level. Species and background features show up to the total level.
10. **Choice kinds.** A choice is a skill, expertise, a feat (by category), a feature option, or a subclass. Each pick has an optional note of up to 200 characters.
11. **Grants.** A feature can grant skill and save proficiencies. They add to the sheet with their source shown.
12. **Owners cannot undo a pick.** The owner makes a pick once. Only a game master or club admin changes or clears a saved pick.
13. **History.** Every make, change and clear is recorded and shown.
14. **Inactive picks stay.** A pick on a feature that is no longer active is hidden and kept.
15. **Subclass by feature.** A subclass is chosen through a class feature. The SRD uses level 3. A class has at most one active subclass-choice feature.
16. **Dead and archived characters.** They show their build but take no new picks.
17. **Club admin content.** Only club admins manage subclasses, feats and features. Others get a 404.
18. **Delete or archive.** Content with no pick can be deleted. Content with a pick is archived.
19. **Notice on screen only.** The "choices to make" notice does not print.
20. **Who sees it.** The new panels follow the sheet's `can_view` rules.
21. **No new toggle.** An empty features panel is hidden. No new club feature switch is added.
22. **Agents.** Agents read the content and the build. They create and update content only through a club admin connection. They never delete, and never make picks or marks.
23. **Limits.** Names are up to 80 characters. Descriptions are up to 4000. A feature level is 1 to 20. A choice count is 0 to 10.

### Stories

**U324 Skills, saving throws and proficiency bonus on the sheet.** As a player, I want the sheet to show my proficiency bonus, six saving throws and 18 skills with their modifiers, so I do not keep a second sheet. *(character_build)*
- Each row shows the modifier and where its proficiency came from.
- A blank level shows "Level not set. Showing level 1." A blank ability score shows a dash.
- Acceptance: a level 5 character with Strength 16 and proficient Athletics shows Athletics +6.

**U325 Mark extra proficiencies by hand.** As a player, I want to mark a skill or save as proficient or expert, so the sheet covers what the app does not model. *(character_build)*
- A mark has a kind (skill or save), a key, a level (proficient or expertise) and a note of up to 200 characters. The Skilled feat is one example.
- A character has one mark per skill or save.
- Acceptance: marking Stealth as expertise doubles the bonus on the Stealth row.

**U326 Features on the sheet.** As a player, I want the features from my class, subclass, species, background and feats listed on the sheet, so I can read what I can do. *(character_build)*
- Each feature shows its source. The panel prints. An empty panel is hidden.
- The SRD credit shows under the panel.
- Acceptance: a level 5 Champion Fighter sees the Champion features up to level 3 and no level 7 feature.

**U327 A notice and a page for choices to make.** As a player, I want a notice and a page for the choices my levels ask for, so I do not lose a pick. *(character_build)*
- The notice shows at the top of the sheet on screen and says how many choices are waiting.
- The page lists each pending slot. A pick can carry a note of up to 200 characters.
- Acceptance: a character with two open slots shows "2 choices to make" and the page lists both.

**U328 Existing characters fill in past choices.** As a player with an older character, I want to fill in the choices for levels I already passed, so the sheet is complete. *(character_build)*
- Slots appear for every past level of the character's class.
- Acceptance: an existing level 4 character shows its pending picks.

**U329 Pick a subclass.** As a player, I want to pick a subclass at the level my class asks for, and see its features, so my build is on the sheet. *(character_build)*
- The pick is a class feature choice. In the SRD it is level 3.
- Acceptance: a level 3 Fighter picks Champion, and the Champion features show on the sheet.

**U330 Correct a pick; history shows it.** As a game master or club admin, I want to change or clear a saved pick, and see who changed what, so a mistake is fixed and traced. *(character_build)*
- The owner cannot change a saved pick. A game master or club admin can.
- The history lists make, change and clear, with who and when.
- A pick on a feature that is no longer active is hidden and kept.
- Acceptance: a player cannot change a saved pick, and a game master's change shows in the history.

**U331 Club admin manages subclasses.** As a club admin, I want to add, edit, archive and delete subclasses of a class, so my club has its own. *(character_options)*
- A subclass has a name (unique per class, ignoring case) and a description.
- A subclass with a pick is archived, not deleted.
- Acceptance: a game master who opens the page gets a 404.

**U332 Club admin manages feats.** As a club admin, I want to add, edit, archive and delete feats, so players can pick them. *(character_options)*
- A feat has a category (origin, general, fighting style, epic boon or other), a prerequisite, a repeatable flag and a description.
- A feat with a pick is archived, not deleted.
- Acceptance: a feat with a pick cannot be deleted and can be archived.

**U333 Club admin manages features, grants, choices and options.** As a club admin, I want to edit the features of a species, class, subclass or background, so the sheet shows my club's rules. *(character_options)*
- A feature has one source, a level from 1 to 20, and a description.
- It can grant skills and saves. It can carry a choice: a kind, a count from 0 to 10, and a choose-from list.
- A feature with an option choice has its own options.
- Acceptance: a subclass choice on a species feature is refused.

**U334 SRD 5.2.1 content for new and existing clubs, with attribution.** As a club admin, I want the SRD features seeded, so my players have a working sheet. *(character_options)*
- It seeds features for the SRD classes, subclasses, species, backgrounds and feats. It matches the club's existing species, classes and backgrounds by name. It never creates one. Exception: it creates a missing Goliath species (catch-up for clubs made before Goliath was a default).
- A non-SRD name gets nothing.
- The command is `seed_srd_features --club <slug>` or `--all`. It is a dry run unless `--apply` is given. New clubs get it at creation.
- Summaries are at most 400 characters.
- The credit reads, word for word as `items.spell_scrolls.SRD_ATTRIBUTION`:
  > This work includes material from the System Reference Document 5.2.1 ("SRD 5.2.1") by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.
- Acceptance: a dry run changes no data, and a run with `--apply` twice adds nothing the second time.

**U335 New panels and pages work at 390 and 1280.** As anyone using a phone or a desktop, I want the new panels and pages to fit, work by keyboard and print. *(character_build, character_options)*
- They fit 390 and 1280 wide. Every control works by keyboard. The sheet panels print, and buttons do not print.
- Acceptance: the features panel at 390 wide has no sideways scroll.

**A76 Agents read subclasses, feats and features.** As a club admin's agent, I want `list_subclasses`, `list_feats` and `list_option_features`, so I can read the content. *(agent_access)*
- Acceptance: each tool lists the club's active and archived rows.

**A77 Agents read a character's build.** As an agent, I want `get_character` to return a `build` block, so I can see the sheet. *(agent_access)*
- The block has the total level, the proficiency bonus, saves, skills, features and pending choices.
- Acceptance: a character with a pending slot shows it in `build`.

**A78 Agents propose subclasses and feats.** As a club admin's agent, I want to create and update subclasses and feats, so I can draft content. *(agent_access)*
- Only a club admin connection can. A game master's connection is refused.
- A row is retired with `is_active`. There is no delete.
- Acceptance: a game master's connection is refused with a clear message.

**A79 Agents propose features.** As a club admin's agent, I want to create and update features, so I can draft content. *(agent_access)*
- The same rules as A78 hold, and the same limits as U333.
- Acceptance: a feature at level 21 is refused.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Passive perception | A manual field on the sheet | It stays manual |
| Ability scores | Entered by hand | They stay manual. Picks never change them |
| Sheet panels | Follow `can_view` | The new panels follow it |
| Dead and archived | `life.can_act` blocks actions | Picks are blocked the same way (U146) |
| Option admin | `option_admin_required` guard | Reused. Others get a 404 |
| Delete blockers | Used rows block delete | A row with a pick is archived |
| SRD credit | Shown with spell scrolls (U313) | The same text is reused |
| MCP content | Club admin only (A70) | The same here |
| Club feature switches | `accounts.features` | No new switch |

### What this changes
- `docs/USER_STORIES.md`: adds Round 56, stories U324 to U335 and A76 to A79.

### Out of scope
- Multiclassing (a separate epic).
- Spells and spell slots.
- AC, HP, attacks and damage.
- Ability score changes from picks.
- Choices inside a feat.
- Picks and proficiency marks over MCP.
- Bundles for the new kinds.
- A feature toggle.
- Text that is not from the SRD.

### Decisions made without the owner
1. **New ids.** The epic spec used Round 55, U323-U334 and A73-A76. Main already uses U323, A73-A75 and Round 55 (terrain). This round uses Round 56, U324-U335 and A76-A79 in the spec's order.
2. **Who may mark a proficiency (U325).** The spec does not say. The sheet slice decides.
3. **Seed matching.** The seed matches by name and never creates a species, class or background.
4. **Seed data.** Summaries come from the SRD 5.2.1 PDF.
5. **Subclass level.** The SRD uses level 3. A club sets its own.
6. **Notice.** It shows on screen only.
7. **No toggle.** An empty panel hides itself.
8. **Agents.** They never delete, and never pick or mark.
9. **Limits.** The limits in rule 23 apply to every form and tool.

## Round 55: public demo (2026-12-14)

Stories U340 to U347 are built.

**U340 Try the demo.** As a curious visitor, I want to open the demo site and press one button to try the app without an invite, so I need no sign-up and no email. *(sandbox)*
- The demo runs as a second instance with `DJANGO_DEMO_MODE=1`. With it unset, the live site works as before and the `/demo/` pages answer 404.
- The demo has its own database, cookie names and host-only cookies.
- One press of the button creates a visitor and a player membership. The visitor cannot see another sandbox.
- The visitor can end the demo, which deletes the sandbox.

**U341 Demo is full, and one IP.** As the site owner, I want at most 10 demo sandboxes to exist and one IP address to claim only a few, so the demo cannot grow without limit. *(sandbox)*
- Each sandbox has a slot from 1 to 10. A slot is unique, and the database refuses slot 0, slot 11 or a repeated slot.
- When all slots are taken, a new visitor sees a plain "demo is full" answer with status 503.
- One IP address may claim 3 sandboxes in 24 hours. Past that the visitor sees status 429.

**U342 Sandbox expiry and deletion.** As the site owner, I want a sandbox to expire after 1 hour idle or 24 hours of age, so old demo data is deleted. *(sandbox)*
- A spare sandbox never expires.
- A claimed sandbox expires at the earlier of 1 hour after last use and 24 hours after the claim.

**U343 Ready club and one character.** As a visitor, I want a sandbox club to be ready when I press the button, and one character to play, so I land in the demo club at once. *(sandbox)*
- A timer keeps 2 spare sandbox clubs prepared, seeded with a demo club, items, shops and quests.
- A claim takes a spare and does no seeding.
- A visitor makes one character. A second try goes back to the first one. The character starts with 3 downtime points.

**U344 Demo lockdown.** As the site owner, I want risky pages to be closed on the demo, so visitors only reach the shop, character, quest and downtime pages. *(sandbox)*
- Print, export, feed, calendar, agent, OAuth, admin, feedback, newsletter, password and token pages answer 404.
- The demo sends `X-Robots-Tag: noindex` and a robots file that disallows all.

**U345 No email in the demo.** As the site owner, I want the demo to send no email, so the demo cannot be used to spam anyone. *(sandbox)*
- In demo mode the mail backend is the disabled backend and mail is switched off.
- No page of the demo asks for an email address or sends a message.

**U346 Demo request limits.** As the site owner, I want limits on requests and storage on the demo, so one visitor cannot overload the server. *(sandbox)*
- A visitor gets status 429 above 60 requests or 15 posts a minute, and a sandbox allows 300 writes.
- A body over 32768 bytes gets status 413. The daily transfer and the database size have a cap.

**U347 Demo install notes.** As the site owner, I want install notes for the demo instance, so I can run it as a second service. *(sandbox)*
- `docs/DEPLOY.md` describes the second service, its database, secret key and limits.

## Round 57: multiclassing (2026-12-15)

This round adds user stories for multiclassing. It is docs only: it changes no code, no templates, and no migrations. A character splits its levels between classes, for example "Fighter 3 / Wizard 2". It builds on level (U50), level up (U115), Round 56 (U324-U335, A76-A79), the club switches (U225-U236), death and archive (U138-U147), stats (U179, U180) and starting gear (U97, U103).

### Rules every story shares
1. **Storage.** The first class stays on the character. Added classes are stored apart. The first class level is the total level minus the added levels.
2. **No data migration.** Existing characters are single class characters.
3. **Added classes.** Only listed club classes can be added. A custom (typed) class can only be the first class. An added class never repeats the first class.
4. **Need a first class.** A character with no class, or with a blank level, cannot add a class.
5. **Prerequisites are not checked.** The level up form says: "Multiclassing usually needs 13 in the main ability of both classes. The app does not check this."
6. **Level up.** One class select shows for each gained level. It defaults to the first class. It shows only when there is a choice. With no choice the form stays the same as today. The owner levels up.
7. **Switch.** A tenth club switch, "Multiclassing", is on by default. When it is off, level up and the Classes page offer no new class. Characters keep their added classes and can still level them.
8. **Classes page.** It shows each class and its level. You can set levels (0 removes an added class), add a class, and add a note of up to 200 characters. The total level becomes the sum, 1 to 20. The owner, game masters and club admins can use it (`can_edit_character`). The owner of a dead or archived character cannot (`life.can_act`). Staff can.
9. **Edit form guard.** With added classes, the level field reads "Total level". A save fails with a plain message that points to the Classes page when it leaves the first class below 1, clears the level, clears the first class, or sets the first class to an added class.
10. **History.** Every level up, Classes page save and edit form change of level or first class writes one row. Rows list newest first with who and when. The coin ledger is not touched.
11. **Class level and total level.** Class and subclass features use the class level. Species and background features and the proficiency bonus use the total level.
12. **Class role.** A class feature has the role any, first or added. SRD "Core <Class> Traits" are first. Each SRD class gets a "Multiclass <Class> Traits" feature (added, level 1). Bard, Ranger and Rogue get a one-skill choice there.
13. **Existing clubs.** `seed_srd_features --all --apply` adds the Multiclass Traits and marks Core Traits as first. It changes a role only from any to first on SRD Core Traits.
14. **One subclass per class.** Each is picked through that class's subclass feature at that class level.
15. **Inactive picks stay.** Removing an added class hides its picks and keeps them.
16. **Starting gear.** It comes from the first class at the total level. An added class gives none.
17. **Display.** A single class character shows what it shows today. A multiclass character shows "Fighter 3 / Wizard 2": the first class, then added classes in the order added.
18. **Stats.** The class card counts a character under each of its classes. Species and class pairs use the first class. The level card uses the total level.
19. **Agents.** Agents read classes. They set a feature's class role on a club admin connection only. No tool changes class levels.
20. **Archived class.** An added class on an archived club class still counts. Level up offers it only to characters that already have it.
21. **Not a rules engine.** The app does not work out hit points, spell slots, multiclass spellcasting or prerequisites.

### Stories

**U349 Level up into a class.** As a player, I want to pick which class gains a level, so my character can multiclass. *(player_characters)*
- The select defaults to the first class and shows only when there is a choice.
- The form shows the prerequisite line from rule 5.
- Acceptance: a level 4 Fighter levels up into Wizard and shows "Fighter 4 / Wizard 1". With no choice the form is unchanged.

**U350 Correct class levels on the Classes page.** As a game master, I want to set each class level on one page, so I can fix a wrong split. *(player_characters)*
- Setting a level to 0 removes an added class. A note of up to 200 characters can go with the change.
- Acceptance: a game master moves a level from Wizard to Fighter. The owner of a dead character is refused.

**U351 See the level history.** As a player, I want a history of level changes, so I can see who changed what and when. *(player_characters)*
- Level up, the Classes page and the edit form each write one row.
- Acceptance: the move in U350 shows in the history with who and when, newest first.

**U352 Edit the total level safely.** As a player, I want the edit form to keep my class levels whole, so a save does not break the split. *(player_characters)*
- With added classes the field reads "Total level".
- Acceptance: a save that leaves the first class below 1 fails with a message that points to the Classes page.

**U353 Features, choices and subclasses follow each class level.** As a player, I want each class to show its own features, so the sheet matches my split. *(character_build)*
- Each class and subclass uses its class level. The proficiency bonus uses the total level.
- Acceptance: a Fighter 3 / Wizard 3 picks a subclass for each class, and each shows features up to its class level.

**U354 First class and multiclass traits.** As a player, I want the first class to give its saving throws and full level 1 traits, and an added class to give only its multiclass traits, so I follow the SRD. *(character_options, character_build)*
- A feature has the class role any, first or added.
- Acceptance: a Fighter who adds Wizard gets Wizard multiclass traits and no Wizard saving throws.

**U355 SRD multiclass traits for new and existing clubs.** As a club admin, I want the SRD multiclass traits seeded, so my club has them. *(character_options)*
- New clubs get them on creation. Existing clubs get them from the seed command.
- Acceptance: `seed_srd_features --all --apply` run twice adds nothing the second time. Bard, Ranger and Rogue get a one-skill choice.

**U356 A club turns multiclassing off.** As a club admin, I want a switch for multiclassing, so my club can keep single class characters. *(accounts, player_characters)*
- Off means no new class on level up or the Classes page.
- Acceptance: with the switch off, level up offers no new class. A Fighter 3 / Wizard 2 keeps both and can level either.

**U357 Existing characters keep their class.** As a player, I want my current character to stay as it is, so nothing is lost. *(player_characters)*
- Acceptance: an existing level 5 Fighter shows "Fighter" and level 5, as before.

**U358 Every page shows all classes.** As a player, I want every page to show all my classes, so the split is clear everywhere. *(player_characters, accounts, play_sessions, downtime, newsletter)*
- This covers the lists, dashboard, selector, print pack, attendance, downtime award, newsletter and stats.
- Acceptance: each shows "Fighter 3 / Wizard 2". Stats count the character under each class. Single class pages look the same.

**U359 Starting gear comes from the first class.** As a player, I want starting gear from my first class, so gear stays simple. *(character_build, starting_equipment)*
- Acceptance: a Fighter 4 / Wizard 1 gets Fighter gear for level 5 and no Wizard gear.

**U360 New pages work at 390 and 1280, by keyboard and in print.** As a player on a phone or a keyboard, I want the new pages to work, so I can use them anywhere. *(player_characters)*
- Acceptance: the Classes page at 390 wide has no sideways scroll. Every control works by keyboard.

**A80 Agents read a character's classes.** As an agent, I want classes in the character tools, so I can see the split. *(agent_access)*
- Acceptance: `get_character` returns `classes` and `class_summary`. `list_characters` returns `level` and `class_summary`.

**A81 Agents set a feature's class role.** As a club admin's agent, I want to set `class_role` on a feature, so I can draft class traits. *(agent_access)*
- Only a club admin connection can. A game master's connection is refused.
- Acceptance: `class_role` on a species feature is refused.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Level up | The owner levels up (U115) | Same. The owner also picks the class |
| Edit form level (U50) | A plain level field | It reads "Total level" with added classes and is guarded |
| Club switches (U225-U236) | Nine switches. Off keeps data (U234) | A tenth switch. Off keeps added classes |
| Dead and archived | `life.can_act` blocks actions (U146) | The same on the Classes page |
| Features follow level | Round 56 rule 9 | Per class level. Species and background use total level |
| Saving throws | From the class (U324) | From the first class only |
| Subclass pick | Through a feature (U329) | One per class |
| Inactive picks | Hidden and kept (U330) | The same for a removed class |
| SRD seed | `seed_srd_features` (U334) | Adds multiclass traits, marks Core Traits |
| Feature admin | U333, A79 | Adds the class role |
| Starting gear | First class (U97, U103) | Unchanged |
| Stats | Class card and level card (U179, U180) | Each class counts. Level card uses total |
| MCP build block | A77 | Unchanged. Classes are added beside it |
| Status change history | Append-only | Level history is append-only too |
| Coin ledger | Coin changes only | Not touched |

### What this changes
- `docs/USER_STORIES.md`: adds Round 57, stories U349 to U360 and A80 to A81.

### Out of scope
- Hit points, spell slots and multiclass spellcasting.
- Prerequisite checks.
- Multiclass at creation. Add a class on the Classes page after creation.
- MCP tools that change levels.
- Bundles.

### Decisions made without the owner
1. **New ids.** The epic spec left the ids open. U348 is held by an open branch, so this round uses U349-U360 and A80-A81 in the spec's order.
2. **Round number.** Main has no Round 57 now, so this is Round 57.
3. **Titles.** The "(A series)" note in the spec is not part of the A80 and A81 titles.
4. **Placement.** The round sits after the last round in the file.

## Database and feature notes

- **Trade/Transfer models removed from database.** The `Trade` and `TradeLine` models were dropped (player_characters migration 0010) and `LedgerEntry.Kind.TRADE`/`TRANSFER` were dropped (ledger migration 0004). `JunkMark` remains. Old ledger notes stay as text.
- **No trades or transfers between characters.** Players cannot give or send items or coins to another character, including their own. Otherwise a player could make many characters, feed everything to one, and sell it for unlimited coins. Game masters and club admins can still give and take items by manual adjustment (U14).
- **Stacked items (U123-U131).** One pool of whole units per character and item. Bundle size lives on the shop line, not on the item, so a shop can sell the same item in several bundle sizes, each with its own stock. Combining is automatic, and every action takes a unit count, so there is no split or combine feature. Sale prices come from the total units sold.
- **Player shops (U64/U65) remain unchanged** and continue to provide the safe player-to-player economy via fixed-price buying and selling.

## Still open

Nothing right now. Lore and the donate service are left for later (see Later).

## Round 58: item tags as colored pills (2026-12-15)

**U361 Item tags as colored pills.** As anyone looking at an item, I want its tags shown as colored pills everywhere, so they are easy to read and look the same. *(items)*
- One shared pill partial shows item tags on the details pop-up and page, character item cards, both item pickers, the catalogue and the agent proposal page.
- Every tag gets a stable default color from a small fixed palette with readable contrast. Color is never the only information.
- A club admin picks a palette color, or resets to default, on the existing Item tags page.
- Colors are per club. Acceptance: the same tag name in two clubs can have two colors.

**U362 Inventory shows tags and a favourites divider.** As a player, I want item tags and a divider between my favourites and the rest in the inventory table, so I can scan it. *(characters)*
- Each item row shows its tags as pills under the name.
- A divider sits between favourites and the other rows only when both kinds exist.

## Round 62: weekly release in a busy week (2026-12-15)

**U362 Weekly release copes with a busy week.** As the site owner, I want the weekly release to work when many commits piled up, so I do not publish by hand. *(ops)*
- It reads every page of the compare result and takes the head from the tip of `main`.
- It finds merged PRs with one list call, and keeps the feature / enhancement / story-title bump rule.
- A truncated file list is never called "docs only".
- More than 1,000 commits stops with the number and "Release by hand".

## Round 63: live site behind Cloudflare (2026-12-14)

**U348 Live site behind Cloudflare.** As the site owner, I want app.downtimemarket.com behind the Cloudflare proxy, so floods and bots stop before the server. *(deploy)*
- Caddy refuses peers outside Cloudflare's ranges and passes CF-Connecting-IP, so per-IP limits still work.
- Versioned static files are cached for a year, and HTML is not cached.
- `docs/DEPLOY.md` gives the owner's steps, checks and rollback.

## Round 64: starting equipment template header (2026-12-15)

**U392 Edit and Delete on a starting equipment template.** As a club admin, I want Edit and Delete buttons on a template page, so I can change or remove the template. *(starting_equipment)*
- The header shows exactly Edit and Delete, and both links work.
- The header shows no empty buttons.
- A check stops any template passing `secondary` to the page header as text.

## Round 65: Downtime filters above the board (2026-12-15)

**U393 Downtime job filters above the board.** As a player, I want the job filters above the job board and a filter for adventure or simple jobs, so the board holds only jobs. *(downtime)*
- The Cost, Type and Availability groups sit above the chalkboard in the normal page style.
- Type has Adventure and Simple. Both or neither shows all jobs. The Reward type filter is gone and old links still load.
- "N choices waiting" stays on the board. Filters still update the job list with htmx and keep the URL.

## Round 66: adventure card with one Start Adventure button (2026-12-15)

**U394 One Start Adventure button and collapsible rewards.** As a player, I want an adventure card with one clear button and rewards I can open, so the card is clean and the confirm page reads in order. *(downtime)*
- An adventure card shows one Start Adventure button in place of "Take the job", and keeps the find-in-town icon.
- Possible rewards sit in a closed details on the card and on the confirm page. Secret and hidden awards never show.
- The confirm page is one column: heading, cost, rewards, then Start Adventure and Cancel.

## Round 67: agents set the gold instead of the kit (2026-12-15)

**A82 Agents read and set the gold instead of the kit.** As a club admin's agent, I want to read and set the "gold instead of a kit" amount on class and background entries, so I can set up Option B without typing each amount in site admin. *(agent_access, starting_equipment)*
- `list_starting_equipment` returns `gold_option_cp` (copper, null when only the kit is offered) on each class and background entry.
- Both propose tools, bundle children and `update_pending_proposal` accept `gold_option_cp`. Omitted keeps the amount, null clears it, and a whole number of 1 or more sets it. Other values are refused.
- The review page shows the gold amount before and after, and undo restores it.

## Round 75: calendar link reset (2026-12-16)

**U482 Reset the calendar link safely.** As a club admin, I want a clear warning and an email to members when I reset the calendar link, so nobody's calendar stops updating without notice. *(play_sessions, mail)*
- A confirm page says the reset unsubscribes everyone, that each person must subscribe again, and to deactivate a person first.
- "Email club members about this" is ticked by default. It sends one email to each current member and shows the count.
- The email says why the calendar stopped and links to the calendar page. It never holds the new link.
- When email is off or in demo mode, the reset still works and nobody is notified.

## Round 68: lower-case item tags (2026-12-16)

**U408 Item tags are lower case.** As a club admin, I want item tags to be lower case, so that tag lists look consistent. *(items, agent_access)*
- A new or renamed tag is saved in lower case, from the tag form, from an approved agent proposal and from the seeds.
- A migration lower-cases the tags that exist. Enchantment rules, shop departments and shop buy lists keep using the same tags.
- Proposals filed before the change still approve, and re-running a seed adds no duplicate tag.

## Round 69: custom values link to new options (2026-12-16)

**U517 Custom species, class and background link to options added later.** As a club admin, I want a custom species, class or background that a player typed to link to the option I add, so that the sheet shows its features without a re-save. *(character_options)*
- A service lists the custom values on sheets, grouped by spelling, with a suggested match.
- Adding or matching an option links every pending sheet in the club, sets the name and notifies each player.
- A class that the character already added is skipped, so the added classes stay valid.
- Keeping a custom value clears it from the list and leaves the sheet as it was.

## Round 83: agents propose tags (2026-12-16)

**A90 Agents propose a new tag, retiring a tag and deleting an unused tag.** As a club admin, I want my agent to propose tag changes that I approve, so tags stay tidy without me typing each one. *(agent_access, items)*
- `propose_tag` makes a lower-case tag. A name that exists, ignoring case, is refused when proposed and when approved.
- `propose_tag_retire` and `propose_tag_delete` work only on a club admin's connection. A game master's connection can propose a new tag only.
- A delete is refused, when proposed and again when approved, if an item (retired too), an enchantment rule, a shop department, a buy list entry, an adventure choice gate or another pending proposal uses the tag.
- A refused approval changes nothing and the proposal stays pending. A club admin can still delete a used tag in the app.
- A bundle can hold `new_tags`. Items and enchantments in the same bundle use them, so one approval creates each tag once and tags the items. Approval, "Waiting for" and undo follow tag name order.

## Round 79: item tags use spaces (2026-12-16)

**U519 Item tags use spaces.** As a club admin, I want tag names to use spaces instead of underscores, so tags read well. *(items, agent_access)*
- Saving a tag turns underscores into single spaces and collapses repeated spaces, from the tag form, the Django admin, an approved agent proposal and the seeds.
- Migration 0024 renames tags that use underscores. If the spaced name already exists in the club (ignoring case), items, enchantment rules, shop departments, buy lists and adventure gates move to the existing tag, then the old tag is removed.
- The seeds use `giant slayer`, `dragon slayer` and `flame tongue`; re-running a seed adds no duplicate tag, changes no existing enchantment and does not recreate a tag an owner deleted. Pending proposals filed with the old underscore spelling still approve after the migration.

## Round 87: species traits carry the right rules edition (2026-12-16)

**U518 Species traits follow the rules edition.** As a club admin, I want species traits to carry the right rules edition, so that characters don't get bonuses or traits from the wrong rules. *(character_options, character_build)*
- Half-Elf and Half-Orc stay available in both editions. Only their "Ability Score Increase" is 2014, so a 2024 character does not get ability scores twice.
- The three Goliath features (Giant Ancestry, Large Form, Powerful Build) are 2024. Goliath stays available in both editions. 2014 clubs add their own Goliath traits.
- Aasimar is available in both editions. Orc stays 2024.
- A migration retags existing clubs and changes only rows that still hold the seeded values. An admin-edited row stays as it was. A seed re-run adds no duplicates and undoes nothing.
- Recorded picks are kept, such as a Giant Ancestry pick.

## Round 59: level choices, save together and decide later (2026-12-15)

**U363 Save all level choices at once.** As a player, I want one Save on the choices page, so I am not stuck saving one card at a time. *(character_build)*
- One Save saves each filled card and leaves the rest open.
- One bad card shows its own error and does not stop the others.

**U364 Decide a level choice later.** As a player, I want to put a pick off, so I can come back to it. *(character_build)*
- "Decide later" moves a pick to a quiet Waiting list. It can be picked or put back at any time.
- The sheet and the Downtime page show "N choices waiting".

**U365 Wait for a subclass or feat the club has not added.** As a player, I want to wait for the option I want, so I can pick it once my club adds it. *(character_build)*
- The pick says "Not available yet. Ask your club admin to add it, then choose here."
- It offers the new subclass or feat once the admin adds it, with no other step.
- A subclass choice no longer waits: see U409. Feats still wait.

## Round 60: rules edition (2026-12-15)

**U366 New clubs get 2024 starting kits, with 2014 kept inactive.** As a club admin, I want the default starting equipment to follow the 2024 rules and the old kits kept off, so new characters get the current kits. *(starting_equipment)*
- A new club gets an active "2024 D&D Default" template with SRD 5.2.1 kits.
- The old kits sit in an inactive "2014 D&D Default" template.

**U367 Class kits use Option A.** As a player, I want my class to give its fixed Option A kit, so I do not pick weapons and armour one by one. *(starting_equipment)*
- Each class kit lists its items and its gold.
- The kit data records the Option B gold for a later story.

**U368 Background kits use Option A.** As a player, I want my background to give its fixed Option A kit, so my starting gear matches the book. *(starting_equipment)*
- Backgrounds in SRD 5.2.1 have a kit. Others have none.

**U369 Club rules edition.** As a club admin, I want to pick the club's rules edition, so new characters follow the 2024 or the 2014 rules. *(accounts)*
- The club settings page has a "Rules edition" choice. It defaults to 2024.
- A short note says that existing characters keep their edition.

**U370 Edition in the option admin.** As a club admin, I want to see and set the edition of an option, so the right options show for each edition. *(character_options)*
- Subclass, feat, feature and option forms show the edition.
- The same name can exist once per edition.

**U371 A character keeps its edition.** As a player, I want my character to keep the edition it was made under, so a club switch never changes it. *(player_characters)*
- A new character takes the club's edition.
- Its features, subclasses and feats follow its own edition.

**U372 The 2014 option set is seeded and used only under 2014 rules.** As a club admin, I want the 2014 options to exist but stay off for 2024 characters, so I can switch back without adding data. *(character_options)*
- The seed adds 2014 rows tagged "2014" when that edition is allowed.
- Rows tagged for both editions are never duplicated.

## Round 61: General Store departments (2026-12-15)

**U373 Seeded General Store departments.** As a player browsing the General Store, I want its goods sorted into departments, so the shelves are easy to scan. *(shops)*
- A new club and the demo get ten departments on the General Store, in order: ammunition, packs and kits, spellcasting focus, alchemy, lighting, tools, containers, clothing, camp and food, writing. Every seeded item sits in one of them.
- Departments are club item tags, so admins can rename, reorder or remove them as for any shop.
- The command `seed_shop_departments (--club <slug> | --all) [--apply]` does the same for an existing club. It is a dry run without `--apply` and a second run changes nothing.
- The command never moves an item that already has a department tag. It never renames, removes or reorders a department and never un-retires a tag. It stops at 12 departments.
- The search box and the "I can afford" filter keep working with departments.
- Acceptance: after the command, the seeded General Store shows ten sections and no General section.

## Round 62: marketing home page (2026-12-15)

**U374 Visitors see a home page with the demo, the plans and log in.** As a visitor who is not signed in, I want a home page that offers the demo, the plans and log in, so I know what the site is and where to go. *(accounts)*
- An anonymous visitor at `/` sees a short pitch and three choices: "Try the demo", "See the plans" and "Log in".
- A signed-in person at `/` still sees "Your clubs". In demo mode the home page behaves as before.
- The demo link comes from the `DEMO_SITE_URL` setting. It defaults to `https://demo.downtimemarket.com`.
- Both responses send `Cache-Control: private, no-store` and `Vary: Cookie`.
- Acceptance: the page shows all three choices at 390px and 1280px wide.

## Round 63: plans, owners and club lifecycle (2026-12-15)

**U375 Clubs have an owner and accounts have a plan.** As a site admin, I want every club to have an owner and every account a plan, so limits can follow the owner. *(accounts)*
- `User.plan` is free, plus, max or unlimited. It defaults to free.
- The migration makes the lowest-pk active superuser the Unlimited owner of every club that is not a demo sandbox.

**U376 The site admin sets an account's plan.** As a site admin, I want to set an account's plan, so I can move a person up or down without billing. *(accounts)*
- Only a site admin sets a plan. A downgrade trims nothing.

**U377 A club shows its owner's plan.** As a club member, I want to see the plan my club runs on, so I know its limits. *(accounts)*
- The club shows its owner and the owner's plan.

**U378 An owner cannot own more clubs than the plan allows.** As a site admin, I want an owner kept to the plan's club count, so abuse stays bounded. *(accounts)*
- Free 1 club, Plus 3, Max 10, Unlimited no limit.
- Sandbox clubs never count. Archived clubs do.

**U379 A club cannot grow past its plan's limits.** As a site admin, I want a club kept inside its owner's plan, so one club cannot use unbounded space. *(accounts)*
- Players, characters, items and town entries are limited. Adding is allowed while used plus new is at most the limit.
- The message is one sentence and links to the plans page.

**U380 An over-limit club keeps working but cannot grow.** As a club member, I want an over-limit club to keep working, so a downgrade never breaks play. *(accounts)*
- Only adds of the full resource fail. Nothing is deleted.

**U381 Agent proposals respect the plan's limits.** As a club admin, I want agent proposals to stop at the plan's limits, so an agent cannot grow a club past them. *(agent_access)*
- An agent gets the same sentence as a tool error.

**U382 Quests, map, pets and newsletter need Plus.** As a club admin, I want the Plus features gated by plan, so Free clubs stay simple. *(accounts)*
- A locked switch keeps its stored value, so an upgrade restores it.

**U383 Adventures and agent access need Plus.** As a club admin, I want adventures and agent access gated by plan. *(accounts)*
- Free clubs see a needs-Plus message.

**U384 The plans page shows Free, Plus and Max.** As a visitor, I want a plans page with the three plans, so I can compare them. *(accounts)*
- Prices and limits are marked tentative.

**U385 The owner archives and restores a club.** As a club owner, I want to archive and restore my club, so I can pause it safely. *(accounts)*
- Only the owner or a site admin archives or restores.

**U386 Members see that a club is archived and when it will be deleted.** As a club member, I want an archived club to say when it will be deleted. *(accounts)*
- The archived page returns HTTP 410 and names the delete date.

**U387 Archived clubs are deleted after 30 days.** As a site admin, I want archived clubs purged after 30 days, so storage is reclaimed. *(accounts)*
- The purge is a dry run unless applied. It never deletes a user account.

**U388 The owner offers a club to another owner, who accepts within 7 days.** As a club owner, I want to hand my club to another account, so it can live on. *(accounts)*
- The receiver must be on Plus or above and have room for one more club.
- One pending offer per club. An offer expires after 7 days.

**U389 Both owners get transfer notices, and transfers are logged.** As a club owner, I want an email and a log entry for a transfer, so nothing happens unseen. *(accounts)*
- Email goes to both owners on accept or decline.

**U390 Demo sandbox clubs have no limits.** As a demo visitor, I want my sandbox club free of limits, so the demo shows every feature. *(sandbox)*
- Sandbox clubs, ownerless clubs and DEMO_MODE are Unlimited and never counted.

## Round 64: gold instead of the starting kit (2026-12-15)

**U395 A player takes gold instead of a starting kit.** As a player, I want to take gold instead of my class or background kit, so I can buy my own gear. *(starting_equipment)*
- Class and background are chosen separately; gold gives the coins and none of that kit's items.
- The choice can be changed until the equipment is taken, and the ledger note records it.
- Club admins set the gold amount per entry. A blank amount offers only the kit.

## Round 65: active and deactivated players (2026-12-15)

**U396 See who is new or inactive.** As a club admin or game master, I want the member list to show who is new and who has stopped playing, so I know who to plan around. *(accounts)*
- Active means seen, RSVP, played, downtime or purchase since the second most recent completed session.
- New means no session played since joining; after two missed sessions it becomes inactive.
- Everyone sees New; only admins and game masters see Inactive. The list is ordered active, new, inactive.

**U397 Deactivate a player who has left.** As a club admin, I want to deactivate a player with a reason, so they lose access while the club keeps its history. *(accounts)*
- Roles are removed, characters leave pickers and attendance lists, and they stop counting toward the plan's player limit.
- An admin can reactivate, and adding the same email again also reactivates.

## Round 68: security fixes (2026-12-16)

**U398 Temporary password only for a new account.** As a club admin, I want the reset button to set a temporary password only for an account that never set its own, so I cannot take over someone else's account. *(accounts, mail)*
- For any other account the button emails a reset link that works for 1 hour.
- A site admin always gets a temporary password.

**U399 Rate limits across all workers.** As a club admin, I want rate limits to count across every server worker, so a limit cannot be dodged by retrying. *(accounts)*
- Production keeps its counters in a shared file cache.

**U400 Site admin page uses normal sign-in.** As a site admin, I want the site admin page to sign in through the normal sign-in page, so one set of limits and checks applies. *(accounts)*
- `/admin/login/` redirects to the sign-in page and returns to the admin page after.

**U401 Authenticator app for site admins.** As a site admin, I want to set up an authenticator app and enter a code to sign in, so a stolen password is not enough. *(accounts)*
- A site admin with no device must set one up before any other page.
- A wrong code is limited to 5 tries in 15 minutes.

**U402 Recovery codes for site admins.** As a site admin, I want to sign in with a recovery code when I lose my app, so I am not locked out. *(accounts)*
- There are 10 single-use codes, shown once. New codes replace old ones.

**U403 Typed names show as plain text.** As a player, I want names that people type to show as plain text, so no one can inject HTML into a page. *(items)*

**U404 Password change disconnects agents.** As a player, I want a password reset to disconnect my agents, and a choice to do so when I change my password, so an old agent cannot keep using my account. *(accounts, agent_access)*
- Self change shows "Also disconnect my agents", unchecked, only when a live connection exists.

**U405 Corral and pet pages stay in the club.** As a player, I want only a game master to open another character's corral, and pet pages to show only pets of the current club, so my club's data stays private. *(pets)*
- A pet outside the current club gives 404.

**U406 New password ends sign-in links.** As a player, I want a new password to end every unused sign-in link, so an old email cannot get into my account. *(mail)*

**U407 Reset clears failed attempts.** As a player, I want a completed password reset to clear failed sign-in attempts, so I can sign in right after. *(accounts)*

## Round 75: agents add subclasses by edition (2026-12-16)

**A84 Agents set the edition of a subclass, feat, feature or option.** As a club admin's agent, I want to set the rules edition on the character-option propose tools, so a 2014 row and a 2024 row can both exist. *(agent_access, character_options)*
- `edition` is `2014`, `2024` or `both`. Other values are refused.
- `describe_mcp` lists the allowed `editions`.

**A85 Agent names clash only within an edition.** As a club admin's agent, I want a name to clash only with a row or a pending proposal of the same edition, so 2014 and 2024 Eldritch Knight can coexist. *(agent_access, character_options)*
- A "both" row clashes with every edition.
- The message names the edition of the row that holds the name.

**A86 A subclass proposal carries its features.** As a club admin's agent, I want one subclass proposal to hold all its features, so the admin approves a class in one round. *(agent_access, character_options)*
- A subclass holds at most 30 features. `describe_mcp` lists `max_subclass_features`.

**A87 A bundle holds subclasses, feats and features.** As a club admin's agent, I want one bundle to hold subclasses, feats and features, so a whole class is one review. *(agent_access)*

**A88 The review page groups many features by subclass and level.** As a club admin, I want a long feature list grouped by subclass and level, so I can review it fast. *(agent_access)*

**A89 An edition change warns about characters who picked the row.** As a club admin, I want a warning when an edition change hides a row that characters picked, so I know before I approve. *(agent_access, character_options)*
- The warning counts the characters whose edition the new edition does not cover.

## Round 69: new classes get a subclass choice (2026-12-16)

**U408 New classes get a subclass choice.** As a club admin, I want a class I add to get the feature "<Class> Subclass" at level 3 with a subclass choice, so players can pick a subclass without extra setup. *(character_options)*
- It is made by the site form, an agent proposal and a bundle, with the class's edition.
- Adding the first subclass to a class with no subclass choice makes it too.
- I can change its level, rename it or turn it off. A turned-off choice is not added again.
- SRD classes keep exactly one subclass choice per edition.

**U409 A subclass choice shows only with a subclass.** As a player, I want the subclass choice to show only when my class has an active subclass for my edition, so I do not see a choice I cannot make. *(character_build)*
- No feature row, open choice or "choices to make" notice shows until the class has a subclass.

**U410 Catch-up for existing classes.** As a site admin, I want a command that adds the subclass choice to existing classes, so a custom class such as Pugilist works. *(character_options)*
- `seed_subclass_choices` is a dry run until `--apply` and is safe to run twice.

**A83 Agents' new classes get the subclass choice.** As a club admin's agent, I want a class I propose to get the subclass choice, and undo to remove it, so I need no extra proposal. *(agent_access)*
- The review page shows a "Subclass choice" row.

## Round 73: reliability (2026-12-16)

**U440 A form that moves coins, items or downtime points saves once when it is posted twice.** As a game master or player, I want a form that moves coins, items or downtime points to save once when it is posted twice, so the ledger never pays twice. *(core, player_characters, downtime, accounts)*
- Bulk award, adjust, consume, downtime point awards and inbox grants (single and batch) write once.
- A repeated post writes nothing and says "This was already saved. It was not saved again."
- A failed save does not use up the form, so the person can try again.

**U441 The send button turns off while a form is sending.** As a player or game master, I want the send button to turn off while a form is sending, so a second click does not send it again. *(core)*
- The button that was clicked still sends its value.
- The form works again after the Back button or a finished htmx request.

**U442 Session reminders still go out when the mail run is late.** As a player, I want my session reminder to arrive when the mail run is late, so I do not miss a game. *(mail)*
- A run 30 minutes late still sends each due reminder once. Only the closest due reminder is sent.
- A club with no mail settings uses the default reminder days.
- No reminder goes out for a session that started or was cancelled.

**U443 Each email goes out once and is retried after 1, 5 and 30 minutes.** As a player, I want each email to go out once and be retried when sending fails, so I get it exactly once. *(mail)*
- Two mail runs at the same time send one email.
- A failed send is retried after 1, 5 and 30 minutes, then marked failed.

**U444 Error pages say what went wrong and link home.** As a player or game master, I want error pages that say what went wrong and link home, so I am never stuck on a raw page. *(core)*
- The 400, 403, 404, 500 and expired-form pages use the site's look and have a "Back to home" link.
- The 500 page shows when the database is down.

**U445 A failed action shows a message, and a signed-out person goes to the sign-in page.** As a player or game master, I want a short message when an action fails, and the sign-in page when I am signed out, so I know what to do next. *(core)*
- A failed request shows a message that says what to do next.
- A signed-out person is sent to the sign-in page and comes back to the same page after signing in.

**U446 The owner sees errors in the server log and can turn on error reports and a heartbeat.** As the site owner, I want errors in the server log, and error reports and a mail heartbeat that I can turn on, so I hear about a failure before players do. *(core, mail, deploy)*
- Warnings and errors go to the server log.
- Error reports and the heartbeat are off until a setting turns them on.
- Reports and pings carry no names, email addresses or form contents.

**U447 One mail worker runs all the time and restarts by itself.** As the site owner, I want one mail worker that runs all the time and restarts by itself, so mail keeps going after a crash or a deploy. *(mail, deploy)*
- The worker runs the mail jobs once a minute. A failed run is logged and the next run goes on.
- On stop it finishes the current run. A deploy restarts it with the new code.

**U448 Old sessions, tokens, notices and emails are cleared every day.** As the site owner, I want old sign-in sessions, tokens, notices and emails cleared every day, so the database does not grow forever. *(core, mail, deploy)*
- The job runs daily at 04:15 and catches up after the server was off.
- It keeps form tokens 7 days, and old notices and sent emails 90 days.
- One failed step does not stop the others.

## Round 74: feature uses, recharge and level tables (2026-12-16)

**U449 A feature shows its uses and recharge on the sheet.** As a player, I want a feature to show how many uses it has and when they come back, so I do not search the description for the number. *(character_build, player_characters)*
- The line reads "3 uses, long rest", "1 use, dawn" or "Long rest" alone.
- The app works the number out from the feature's fixed count, the proficiency bonus or an ability modifier (at least 1). A blank ability score shows "Uses: Wisdom modifier (at least 1)".
- The line shows on screen and in print. A feature with no number fields looks as before.

**U450 A feature shows its values for the character's class level.** As a player, I want a feature to show the row of its table for my level, so I see numbers such as "Energy dice: 6d8" at a glance. *(character_build, player_characters)*
- A class feature uses that class's level, a subclass feature uses the level of its class, and a species or background feature uses the total level.
- Below the first row of the table, no line shows.

**U451 A club admin sets a feature's uses and recharge.** As a club admin, I want to set a feature's uses and recharge on the feature form, so my club's features show them. *(character_options)*
- Uses are a fixed number (1 to 20), the proficiency bonus or an ability modifier. Recharge is short rest, long rest, short or long rest, or dawn.

**U452 A club admin sets a feature's table of values by level.** As a club admin, I want to enter a small table of values by level on a feature, so the sheet shows the row for the character's level. *(character_options)*
- A table has 1 to 12 columns and 1 to 20 rows. Levels are 1 to 20 and rise. A blank value shows a dash.

**U453 SRD features come with their uses, recharge and values.** As a club admin, I want seeded SRD features to carry their uses, recharge and level values, so I do not type them. *(character_options)*
- The seeder fills an existing SRD feature only when all five fields are blank.

**U454 A club admin enters spell slots for a casting subclass.** As a club admin, I want to enter spell slots by level for a subclass such as Eldritch Knight, so players see their slots. *(character_options)*
- A slot table is a level table with columns such as "1st" and "2nd". Slots are never combined across classes.

**A83 Agents read and propose a feature's uses, recharge and level table.** As a club admin's agent, I want to read and propose a feature's number fields, so I can draft features with their numbers. *(agent_access)*
- The same checks as the admin form apply. Old proposals without these fields still undo.

## Round 80: security hardening (2026-12-16)

**U520 Club admin mail actions stay inside the club.** As a club admin, I want mail actions to reach only my club's people, so I cannot undo another club's spam complaint or probe addresses. *(mail)*
- Only a site admin clears a complaint flag. A club admin clears a bounce flag.
- An admin sends 3 sign-in emails per person per hour, across both welcome actions.
- The change-email page shows one message for every address.

**U480 OAuth client updates follow the registration rules.** As a game master, I want a change to my agent's OAuth client to face the same checks as a new registration, so a client cannot become a way to guess passwords. *(agent_access, security)*
- A change that adds a grant other than authorization code and refresh token, or a secret-based sign-in method, is refused. Redirect addresses face the same checks.
- Only a current game master or club admin of a club that is not archived can register a client. One person gets 10 registrations or changes an hour.
- The consent page shows the redirect host, says to approve only if you started the connection, and names another person who registered the client.

**U481 The club owner keeps the club admin role.** As the club owner, I want only myself or a site admin to be able to remove my club admin role, so a co-admin cannot lock me out of the club. *(accounts)*
- A co-admin who clears the owner's club admin box gets an error, and the role stays.
- The roles form shows that box as disabled, with the reason, to people who cannot change it.
- Any club admin can still change the owner's game master role.
- The owner and site admins can change the owner's roles as before.

**U484 OAuth settings follow RFC 9700.** As a club admin, I want agent sign-in to follow the current OAuth security rules, so a stolen token does little harm. *(agent_access)*
- The password and implicit grants are off, and a token in the query string is refused.
- Stored access and refresh tokens are kept as hashes only.
- A refresh token unused for 30 days is refused, and a replayed refresh token revokes its family.
- The deploy check fails on any `oauth2_provider` warning.

**U485 Vendored front-end files are checked for advisories.** As a club admin, I want the weekly scan to check the vendored htmx, Alpine, Bootstrap, Bootswatch and Bootstrap Icons files, so a new advisory reaches the Security tab. *(scripts)*
- `static/vendor/manifest.toml` lists each library with its version and paths, and a test fails if a version does not match its file.
- A HIGH or CRITICAL npm advisory is written to the SARIF file and fails the run.

**U483 Club actions need a POST, the exact club, and plain text.** As a club admin or game master, I want merges, newsletter changes, pet refusals and exports to act only on my own club and to treat typed text as text, so one club cannot change another. *(player_items, newsletter, pets, play_sessions)*
- A merge runs only from a POST, and only in the club where it was previewed.
- A newsletter issue is found only in the exact club, even if another club differs only in case.
- A pet refusal is plain text, and the attendance CSV guards cells that start with a tab or return.

## Round 82: safer deploys (2026-12-16)

**U497 A code rollback still works after new columns.** As the site owner, I want every new required column to have a database default, so that I can roll the code back to the last release and the older code can still add rows. *(accounts, player_characters, deploy)*
- Every new NOT NULL column has a `db_default`. A test fails on a new NOT NULL column without one.
- The older release can still add a user, a club and a character.

**U498 A failed deploy returns to the last release by itself.** As the site owner, I want a failed deploy to switch back to the last release, so that a bad release does not leave the site down. *(deploy)*
- A failed migration leaves the old release live.
- A failed `/healthz` or login page check switches back to the previous release and exits 1.
- The database is never restored by itself.

**U499 A stale or damaged backup makes the backup pull fail.** As the site owner, I want the backup pull to fail when the newest backup is old or damaged, so that I learn about a broken backup at once. *(deploy)*
- It fails when there is no backup, or the newest is older than 26 hours (from the file name).
- It fails when the integrity check fails or `sqlite3` is missing.

**U500 The owner can copy backups to S3-compatible storage and ping a monitor.** As the site owner, I want backups copied off the server and a monitor pinged, so that I keep a copy and know when a run did not happen. *(deploy)*
- It is off unless `DOWNTIME_BACKUP_S3_URI` is set. A failed upload fails the run.
- The ping runs after full success only. A failed ping only warns.

**U501 Every pull request checks the migration from the last release.** As the site owner, I want CI to migrate a database from the last release, so that a bad migration shows before a release. *(ci)*
- CI migrates a seeded database from the last release tag with the PR code.
- The old code then writes a user, a club and a character to it.

**U502 Browser tests run every night.** As the site owner, I want the browser tests to run every night, so that a broken page shows within a day. *(ci)*
- They run at 04:00 UTC and by hand, never on pull requests.
- A failed run emails the owner.

**U503 The screenshot script reaches every page it lists.** As the site owner, I want the screenshot script to load every page it lists, so that screenshots are complete. *(scripts)*
- Every listed page loads at 390 px.
- A test fails on any `FAIL` line.

**U504 The owner sees which catch-up commands each club still needs.** As the site owner, I want a report of the catch-up commands each club still needs, so that no club misses one. *(core, deploy)*
- `catch_up_report` lists the missing commands per club.
- A writing run records itself. A dry run does not.
- Each deploy prints the report.

## Round 84: layout fixes (2026-12-16)

**U510 The map legend matches the map.** As a player, I want each legend symbol to look like its map tile, so I can read the map. *(map)*
- Each legend symbol draws like the hex it explains. An empty hex is not filled black.
- Labels stay inside the legend box at 1280px and 390px.

**U511 Character stats read cleanly.** As a player, I want the stats page to be easy to read, so I can compare characters. *(player_characters)*
- The level and the count have a gap between them.
- Bars use the theme colour.
- Every ranked card uses one style: rank, character link and amount.

**U512 Dashboard cards fit their content.** As a player, I want dashboard cards to take their own height, so the page has no large empty boxes. *(accounts)*
- Each card is as tall as its content.
- A card with nothing to show is hidden.

**U513 Shop shelves look like goods on a shelf.** As a player, I want shop items to look like goods on a shelf, so I can scan them fast. *(shops)*
- Each item has a larger icon.
- A magic item shows a rarity colour and the rarity name.
- Details open from a small button in the item's corner.

**U514 Town signs keep whole words on phones.** As a player on a phone, I want town signs to keep whole words, so I can read each shop name. *(shops)*
- At 390px no town sign splits a word such as "Cartographer".

**U515 Item filters fold behind one button.** As a player on a phone, I want the item filters behind one button, so I reach the items without scrolling past every tag. *(items)*
- The search box stays visible.
- All other filters sit behind one "Filters (N)" button.
- The button shows the count of active filters.

**U516 One starting gear notice on the sheet.** As a player, I want one clear starting gear notice on my character sheet, so the page does not contradict itself. *(starting_equipment)*
- When a game master or admin marked the starting items done, "Starting equipment available" is hidden.
- The claim and the notes section stay.

## Round 85: subclass choice lists the club's subclasses (2026-12-16)

**U455 Subclass choice lists the club's active subclasses.** As a player, I want the subclass choice to name the subclasses my club really has, so the text is never out of date. *(character_build, character_options)*
- The sheet and the class feature list show the active subclasses of the class for the character's edition, in sort order.
- With none, the page says so plainly.
- The seeded text no longer names the SRD subclass. A text a club changed stays as it is.

**A84 Agents read the subclasses of a subclass choice.** As a club admin's agent, I want `list_option_features` to list the active subclasses on a subclass choice, so I do not write them in the description. *(agent_access)*

## Round 86: agents read the MCP description by topic (2026-12-16)

**A85 Agents read a short MCP index.** As an agent, I want a short index of the MCP description, so I can read it in one go and find what I need. *(agent_access)*
- `describe_mcp` can return the index: topics with their tools, kinds, limits, allowed values, features, units and the app version, under 15,000 characters.
- Every tool is in exactly one topic. A topic of a turned-off feature is left out.
- The call without arguments still returns everything for now.

**A86 Agents read one MCP topic or tool.** As an agent, I want to read one topic or one tool of the MCP description, so I get only the part I need. *(agent_access)*
- `describe_mcp(topic=...)` returns the topic's tool summaries and rules, under 25,000 characters. Names like "starting equipment" work.
- `describe_mcp(tool=...)` returns the full entry of one tool.
- An unknown name, both arguments, or a turned-off feature gives an error that lists the valid names.

**A87 Agents get the MCP description once, as compact JSON.** As an agent, I want the description sent once as compact JSON, so it does not cost twice the tokens. *(agent_access)*
- The result carries the description once, not as text and as structured content.
- The JSON has no indentation.

## Round 88: small delights (2026-12-16)

**U521 GMs post rumours.** As a game master, I want to post a one-line rumour with an optional map location or quest, so that players learn about hooks between sessions. *(play_sessions)*
- Game masters and club admins post, edit, close and reopen rumours. Players cannot.
- The text is one line, required, up to 140 characters. A location on the club's maps and a club quest are optional.
- The board is at `/<club>/sessions/rumours/` and follows the Sessions feature. A "Rumours" link sits on the sessions calendar page.
- A closed rumour is hidden from players and keeps its interest. Nothing is hard deleted in the app.
- Another club's rumour returns 404.

**U522 Players mark rumours they want to chase.** As a player, I want to mark a rumour "I want to go there", so that the game master knows what I want to do next. *(play_sessions, map, quests)*
- Each open rumour has one toggle button per member: "I want to go there" and "You want to go there – undo".
- Rumours are newest first. Players do not see counts or names.
- A player sees a location name and map link only when one of their characters has found it and the Map feature is on. Otherwise the line reads "Somewhere you have not found yet", with no link and no id in the HTML.
- A quest name shows only when the quest is live for players and the Quests feature is on.

**U523 GMs see rumour interest when they plan a session.** As a game master, I want to see which rumours players want to chase while I plan a session, so that I can prepare what they want. *(play_sessions)*
- The new and edit session pages show the open rumours in a side card, with the count and names of interested members.
- The card sorts by count, highest first, then newest.
- Game masters and club admins also see the counts and names on the rumour board.

**U524 The session page shows the likely party.** As a player or game master, I want to see who is likely to come and what they play, so that we can plan the party. *(play_sessions, player_characters)*
- A section after the answers shows one card per "yes" member: name, then each active character with class, role and level, and the level range, for example "Levels 3–5". It shows only when a member said yes and attendance is not confirmed.
- If the member pressed "Bringing this character", the card shows only that character. A character with no level shows "Level ?". Deactivated members and dead or archived characters never show.
- A header gives the group's level range and role mix, for example "Levels 2–6 · 2 front line, 1 support, 1 caster". "Maybe" answers show only as a count, for example "2 maybe".
- The first class gives the role: Barbarian, Fighter, Paladin → Front line. Bard, Cleric, Druid → Support. Monk, Ranger, Rogue → Striker. Sorcerer, Warlock, Wizard → Caster. Anything else → Flexible.
- A note says: "A preview. The GM records who played when they take attendance."

**U525 Downtime results end with a flavour line.** As a player, I want a short line of flavour with my downtime result, so that a bad roll still tells a small story. *(downtime)*
- An outcome can carry a flavour line of up to 200 characters. The result shows it in italics under the earned line.
- When an outcome earns nothing and has no flavour, the result shows one of about 8 built-in, setting-neutral lines.
- The result id picks the built-in line, so the line stays the same on reload.

**U526 GMs write flavour lines for downtime outcomes.** As a game master, I want to write a flavour line for each downtime outcome, so that results fit my world. *(downtime)*
- Game masters and club admins write flavour wherever they edit an outcome: the plain outcome table and the adventure builder.
- The flavour is optional, up to 200 characters.
- Another club's outcome returns 404.

**A91 Agents propose flavour lines for downtime outcomes.** As an agent, I want to propose flavour lines on downtime outcomes, so that a game master approves them with the rest of the action. *(agent_access, downtime)*
- `propose_downtime_action`, `propose_downtime_action_update`, `propose_bundle` and adventure trees accept an optional `flavour` key, up to 200 characters, on each entry.
- `get_downtime_action` returns the flavour.
- The preview and the diff show it.

**U527 The wheel shows a close roll.** As a player, I want the wheel to show when I nearly got something better, so that a bad roll feels close. *(downtime)*
- The result stores where the roll landed. Older results have no roll and never show a close roll.
- A roll is close when it lands within 15% of the slice's width from an edge, and the neighbour on that side is worth more.
- When close, the wheel stops near that edge and highlights only the better neighbour. A line says "So close! It nearly stopped on <label>.", or "something better" for a secret slice. The line also shows with reduced motion.
- When the roll is not close, no neighbour is highlighted.
- The odds of each outcome do not change.

**U528 Shopkeepers greet you.** As a player, I want the shopkeeper to greet me when I visit, so that the shop feels alive. *(shops)*
- The banner shows a speech bubble next to the keeper. The order is: after a sale, then low stock (a limited item with 1 to 3 left), then a return visit, then a first visit.
- The app records the first and last full page visit of each character to each club shop. Player stalls get no greeting.
- The line stays the same for a day. It updates after a sale made through htmx.
- With no acting character, the banner shows a first-visit line and records nothing.

**U529 GMs write shopkeeper lines.** As a game master, I want to write what a shopkeeper says, so that each shop has its own voice. *(shops)*
- Each shop has four lists of lines: first visit, return visit, after a sale and low stock. Each takes up to 10 lines of up to 120 characters, one per row.
- Game masters and club admins edit them on a "Shopkeeper lines" page. An "Edit lines" link in the banner opens it. The full shop form stays club admin only.
- An empty list uses built-in lines that name the keeper.
- Another club's shop returns 404.

## Round 89: achievements and a year in review (2026-12-16)

**U530 Characters earn achievements from what they did.** As a player, I want my character to earn achievements for what it did, so I have something to be proud of. *(achievements)*
- First steps, Regular, Veteran and Legend come from played sessions and carry the date of the nth played session.
- No achievement gives coins, items, downtime points or XP.

**U531 Existing characters get earned achievements quietly.** As a player, I want achievements that my character already earned to appear without a notice, so a new rule does not flood me. *(achievements)*
- A character with no record, or a rule it was never checked against, gets its achievements marked as backfilled and no notice.
- 25 played sessions on an existing character give four achievements and no notice.

**U532 A player sees a dashboard notice for a new achievement.** As a player, I want a dashboard notice when my character earns an achievement, so I notice it. *(achievements)*
- One notice per check names every new achievement.
- An archived character gets the achievement but no notice.

**U533 Achievements for quests, exploration and level.** As a player, I want achievements for quests, exploration and level, so my progress shows. *(achievements)*
- Each achievement is dated by the record that earned it.

**U534 Achievements for magic items and every shop.** As a player, I want achievements for magic items and for knowing every shop, so my finds count. *(achievements)*
- Starting gear, adjustments and reversed entries never count.

**U535 Achievements on the character sheet.** As a player, I want an Achievements card on my character sheet, so I can read them with their dates. *(achievements)*
- The card groups achievements and shows GM notes.
- With none, it says "No achievements yet".

**U536 A GM gives an achievement by hand with a note.** As a game master, I want to give an achievement with a note, so I can reward what no rule sees. *(achievements)*
- The owner gets a notice. A player cannot give one.
- A GM or admin can remove a GM-given achievement. A rule achievement stays.

**U537 The newsletter suggests new achievements.** As a game master, I want the newsletter issue to suggest new achievements, so I can name them in the post. *(achievements, newsletter)*
- Backfilled rows are left out. The editor can drop each line.

**U538 A character's year in review, printable.** As a player, I want a printable year in review of my character, so I can share it with the club. *(achievements)*
- The page shows coins, best find, places, sessions, quests and achievements for one year.
- A member who is not the owner, a GM or an admin does not see coins or best find.
