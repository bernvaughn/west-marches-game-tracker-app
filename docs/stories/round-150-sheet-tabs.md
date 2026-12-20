## Round 150: Character sheet tabs (2026-12-20)

**U822 Read my sheet one tab at a time on a phone.** As a player, I want to see one group of cards at a time so I can find what I need on a small screen. *(player_characters)*

- Overview, Abilities, Features, Spells, Inventory and Journal group the cards.
- Spells appears when the sheet has a visible Spells section.
- The toolbar and notices remain above the tabs. At 390 px, the page fits the viewport.

**U823 Open a sheet tab from a link, and keep it on reload.** As a player, I want to link directly to a tab and stay on it when I reload. *(player_characters)*

- A valid `?tab=` opens that tab. The bare URL or an unknown or unavailable tab opens Overview.
- Existing links to sheet sections still reach those sections.

**U824 Use the sheet tabs by keyboard and screen reader.** As a player, I want to identify and switch tabs with assistive technology. *(player_characters)*

- Tabs announce their names and selection state. Each panel is labelled by its tab.
- Left and Right arrows move between tabs. Home and End reach the first and last tabs.
