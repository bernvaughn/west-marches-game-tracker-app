## Round 207: Print and the table (2026-12-23)

A player can play a fight from paper: attacks on every sheet, weapon facts on cards, and fewer wasted pages.

**U1026 Attacks on the character sheet and the table sheet.** As a player, I want to read each weapon's to-hit, damage and properties on the sheet and the paper table sheet, and the proficiency bonus on the table sheet, so that I do not ask the GM what to roll. *(play_tracker, player_characters)*
- A character with no weapon gets no Attacks box.
- The working line ("Dexterity +3, proficiency +2") prints on the character sheet only.
- A caster's page 1 stays one page after the attack rows are added.

**U1027 Weapon and armour facts on item and loot cards.** As a player, I want a weapon card to show its damage, versatile damage and properties with range and mastery, and an armour or shield card to show its AC rule, so that I can use the card at the table. *(items, player_characters)*
- Armour text reads like "AC 11 + Dex".
- A loot card shows the item facts but no owner attack row.

**U1028 A printed table sheet ends without a near-empty page.** As a player, I want blank inventory rows to fill only the last page, at least 3, so that the printout does not end on a page of blank rows. *(play_tracker)*
- At least 3 blank rows print.
- The count is checked at Letter and A4.

**U1029 Card and slip text prints at 8pt or larger.** As a player, I want card and slip text to print at 8pt or larger, so that I can read it at a dim table. *(player_characters)*
- Nine cards still fit a Letter page.
- The card stays 2.5 x 3.5 in.

**U1030 Batch table sheets print for double-sided paper.** As a GM, I want a "Double-sided" tick box that starts each character on a front side, so that sheets for different characters do not share a sheet of paper. *(play_tracker)*
- The box is off by default.
- The last choice is kept in the session.

**U1031 The slip footer never overlaps the pills.** As a player, I want the "Adventurer's pass" to stay readable when the pills wrap to three rows, so that the slip is never garbled. *(player_characters)*
- The common slip stays 1.75 in tall.

**U1032 The session pack's quests read clearly and follow the cards.** As a GM, I want the quests to have a heading, an empty quest list to print nothing, and quests to share the item cards' page when they fit, so that the pack uses fewer pages. *(player_characters)*
- The heading is "Quests ready to turn in".
- "No quests ready to turn in." does not print.

**U1033 The character sheet page prints without screen prompts.** As a player, I want print to hide prompts that ask for a site action and empty sections, but keep an open "Not chosen yet", so that the paper sheet shows only what is useful. *(player_characters)*
- "Not chosen yet" still prints, because the choice is open.
