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

