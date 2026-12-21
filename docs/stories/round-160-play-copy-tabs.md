## Round 160: The play copy in tabs (2026-12-20)

**U844 A player finds every number in tabs on the play copy.** As a player at the table, I want the play copy to show my AC, initiative, passive Perception, speed and ability scores above tabs for Track, Stats, Spells, Features and Notes, so that I do not go back to the sheet to look things up. *(play_tracker)*

- A strip above the tabs shows AC, initiative, passive Perception, speed (a dash while empty) and the six abilities with modifiers.
- Track opens first and holds HP, death saves, Undo, hit dice, feature and item circles, and rests.
- Stats shows saves, skills, tool proficiencies, and spell attack and save DC.
- Spells shows slot and pact circles and the spell list, and only when the copy has either.
- `?tab=` keeps the tab after a reload. Without JavaScript, a slot spend or a notes save returns to its tab.

**U850 A player reads feature and spell text on the play copy.** As a player at the table, I want the Features tab to list every feature with its full text and the Spells tab to show each spell's casting time, range, components, duration and text, so that I do not go back to the sheet. *(play_tracker)*

- The Features tab groups class, subclass, species, background and feat features, with uses and level numbers, and the text in a details block.
- The Spells tab shows casting time, range, components, duration and the text for each spell.
- The text is read from the current feature and spell, so an edit shows at once.
- A deleted or archived feature or spell shows its stored name and no text.

**U859 A player checks gear and attacks on the play copy.** As a player, I want to look up my inventory and attacks during play. *(play_tracker)*

- Items shows current coins, quantities, item weights, descriptions, weapon properties and carrying weight.
- Stats shows the attack bonus, damage and weapon properties saved when the play copy started.
- An older copy without saved attacks still opens, and its Items tab reads the current inventory.
