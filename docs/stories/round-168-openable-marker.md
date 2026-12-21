## Round 168: Openable marker on inventory items that can be opened (2026-12-21)

**U863 Show an "Openable" marker on inventory items that can be opened.** As a player, I want an Openable pill on the container items in my inventory, so that I can open a container straight from its sheet row instead of opening the row menu. *(player_characters)*

- An unopened container shows an Openable button in the compact (390 px) and full (1280 px) rows, after the Junk pill. A non-container never shows it.
- Tapping it opens the container with the existing open flow and reveal screen. No open logic changes.
- The marker is gone once the container is opened or used up, and it hides for dead, archived or locked characters and for players who cannot edit the inventory.
- At 390 px and 1280 px, a row with many tags plus Openable and Junk does not overlap or clip.
