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

