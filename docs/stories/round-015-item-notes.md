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

