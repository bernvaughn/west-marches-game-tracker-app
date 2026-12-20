## Round 146: Species portraits (2026-12-20)

**U813 Portraits are named by species and number.** As a player, I want generic portrait names so I can choose a portrait for any class. *(player_characters)*
- The 16 existing silhouettes keep their art and get species-number keys such as `dwarf_1` for `dwarf_fighter`.
- Portrait keys contain only the species and variant number.
- A data migration updates each saved old key using only historical models.
- Every old key resolves to its new key during a rolling deployment so saved portraits still display.

**U814 Every SRD species has five portraits.** As a player, I want five portraits for my species so I can find one that fits my character. *(player_characters)*
- Dragonborn, Dwarf, Elf, Gnome, Goliath, Half-Elf, Half-Orc, Halfling, Human, Orc and Tiefling each have five portraits. Every key has an SVG file. Of the 55 portraits, 39 are new.
- Half-Elf and Half-Orc each have their own art, distinct from the Elf and Orc sets.
- A 2014 subrace such as Hill Dwarf or High Elf uses the portraits of its parent species.
- Variants differ in head shape, hair, build, age, clothing and gear. Each variant suits multiple classes.
- Each SVG uses a `0 0 120 160` viewBox and a single `art` path filled with the current text colour. The path shows the head and shoulders at the bottom edge, with no strokes or text. All eight tints stay readable at dashboard and character selector sizes. The art also stays readable in black on white on print slips.

**U815 Pick only portraits for my character's species.** As a player, I want to see portraits for my character's species so I can choose one that fits. *(player_characters)*
- The picker offers "No portrait" and the current species' portrait set. Class and equipment do not affect these choices.
- The server rejects a portrait from another species even when a player submits a hand-edited form.
- An existing portrait from another species still displays and appears as "Current portrait" in the picker. After the player changes it, they cannot select it again.
- Changing species updates the available set and keeps the saved portrait until the player chooses a new one or selects "No portrait".
- A character of a species with no portrait set shows their initial on a coloured disc when they have no saved portrait.

This story replaces U607 ("Portraits that match my character come first").

**U816 Link a custom species to a portrait set.** As a club admin, I want to link a custom species to a portrait set so its characters can use that art. *(character_options)*
- A club admin can assign an existing portrait set to a custom species or clear the link.
- Characters of a linked custom species can pick from that set. For example, a Wood Elf can use the Elf set.
- The server validates new portrait choices against the linked set.
- A custom species without a link uses the initial disc for characters with no saved portrait.
