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

