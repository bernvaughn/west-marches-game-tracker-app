## Round 160: The play copy in tabs (2026-12-20)

**U844 A player finds every number in tabs on the play copy.** As a player at the table, I want the play copy to show my AC, initiative, passive Perception, speed and ability scores above tabs for Track, Stats, Spells, Features and Notes, so that I do not go back to the sheet to look things up. *(play_tracker)*

- A strip above the tabs shows AC, initiative, passive Perception, speed (a dash while empty) and the six abilities with modifiers.
- Track opens first and holds HP, death saves, Undo, hit dice, feature and item circles, and rests.
- Stats shows saves, skills, tool proficiencies, and spell attack and save DC.
- Spells shows slot and pact circles and the spell list, and only when the copy has either.
- `?tab=` keeps the tab after a reload. Without JavaScript, a slot spend or a notes save returns to its tab.
