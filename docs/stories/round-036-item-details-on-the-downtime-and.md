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

