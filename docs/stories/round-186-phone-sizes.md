## Round 186: Phone sizes (2026-12-23)

Pages fit a phone: fields do not zoom, the save bar and long pages are short, and wide tables scroll or stack.

**U900 Tapping a field on a phone does not zoom the page.** As a player, I want a tap on a field to leave the page at its size, so that I do not have to zoom out after every tap. *(core)*
- On a touch or narrow screen every text field, select and textarea is at least 16px.
- The page allows pinch zoom.

**U901 The save bar stays small on a phone.** As a player, I want the sticky save bar to take little room, so that I can see the form above it. *(character_build)*
- At 320 wide the sticky save bar is 72px or less.
- Every action in the bar still works.

**U902 The downtime wheel and its result fit a small or sideways phone.** As a player, I want to see the wheel and what it landed on without scrolling, so that I can spin on any phone. *(downtime)*
- At 844x390 the wheel, the result and "Spin again" show with no scroll.
- At 320x568 the result is in view when the spin ends.

**U903 The sheet's tab strip shows that there are more tabs.** As a player, I want a sign that the tab strip holds more tabs, so that I find the Journal tab. *(player_characters)*
- A tab strip that overflows shows a fade at the edge.
- The current tab is in view on load.

**U904 Long pages are shorter on a phone.** As a player, I want long pages to be short on a phone, so that I scroll less. *(ledger, player_characters, spells, items, accounts)*
- At 320x568 the ledger, character stats, spells, items and club settings pages are 8 screens or fewer.
- No function is removed.
- Print shows everything.

**U905 Every wide table scrolls inside its own frame.** As a player, I want a wide table to scroll in its own frame, so that the page does not slide sideways. *(player_characters, core)*
- The tables on character stats and on starting equipment templates sit in `.wm-table-scroll`.

**U906 GM tables read as cards on a phone.** As a GM, I want my tables to read as cards on a phone, so that I do not scroll sideways to find an action. *(agent_access, shops, player_characters)*
- Below 576px the proposed changes, agent connections, shop manage and archived characters tables show each row as a stacked card with labels and actions.
- The tables use `.wm-stack-table`.
